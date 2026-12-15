# V2: literal evidence validation, bounded semantic checks, structured rule lookup.
$script:RuleToolCalls=@()

function Normalize-SourceText { param([string]$Text) return [regex]::Replace($Text,'\s+',' ').Trim() }

function Convert-EnglishNumber {
    param([string]$Text)
    $textValue=$Text.Trim().ToLowerInvariant()
    $number=0.0
    if ([double]::TryParse($textValue,[Globalization.NumberStyles]::Float,[Globalization.CultureInfo]::InvariantCulture,[ref]$number)) { return $number }
    $small=@{one=1;two=2;three=3;four=4;five=5;six=6;seven=7;eight=8;nine=9;ten=10;eleven=11;twelve=12;thirteen=13;fourteen=14;fifteen=15;sixteen=16;seventeen=17;eighteen=18;nineteen=19;twenty=20;thirty=30;forty=40;fifty=50;sixty=60;seventy=70;eighty=80;ninety=90}
    $total=0; $part=0; $seen=$false
    foreach ($word in ($textValue -split '[\s-]+')) {
        if (-not $word -or $word -eq 'and') { continue }
        if ($small.ContainsKey($word)) { $part += $small[$word]; $seen=$true }
        elseif ($word -eq 'hundred') { if ($part -eq 0) { $part=1 }; $part*=100; $seen=$true }
        elseif ($word -eq 'thousand') { if ($part -eq 0) { $part=1 }; $total+=$part*1000; $part=0; $seen=$true }
        else { return $null }
    }
    if ($seen) { return [double]($total+$part) }
    return $null
}

function Get-EvidenceDurations {
    param([string]$Text)
    $words='one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|and'
    $pattern='(?i)\b(?<value>\d+(?:\.\d+)?|(?:(?:'+$words+')[\s-]*)+)(?:\s*\(\s*(?<digits>\d+)\s*\))?[\s-]*(?:(?:calendar|business|consecutive)\s+)?(?<unit>days?|months?|years?)\b'
    $items=@()
    foreach ($m in [regex]::Matches($Text,$pattern)) {
        $value=Convert-EnglishNumber $m.Groups['value'].Value
        if ($m.Groups['digits'].Success) {
            $digits=[double]$m.Groups['digits'].Value
            if ($null -ne $value -and $value -ne $digits) { throw 'SEMANTIC: written and parenthesized duration numbers disagree; mark ambiguous.' }
            $value=$digits
        }
        if ($null -ne $value -and $value -gt 0) { $items += @{value=$value;unit=$m.Groups['unit'].Value.ToLowerInvariant().TrimEnd('s')} }
    }
    if ($Text -match '(?i)\byearly\b|\bannually\b|\bannual\b') { $items += @{value=1.0;unit='year'} }
    if ($Text -match '(?i)\bmonthly\b') { $items += @{value=1.0;unit='month'} }
    return $items
}

function Get-ExplicitRenewalCount {
    param([string]$Text)
    if ($Text -match '(?i)\bone(?:\s*\(\s*1\s*\))?\s+additional\b') { return 1 }
    $m=[regex]::Match($Text,'(?i)\b(?:up to|maximum of|not more than)\s+(?<value>[a-z\s-]+?|\d+)(?:\s*\(\s*(?<digits>\d+)\s*\))?\s+(?:additional|successive|renewal|further)\s+(?:periods?|terms?)\b')
    if ($m.Success) {
        if ($m.Groups['digits'].Success) { return [int]$m.Groups['digits'].Value }
        $n=Convert-EnglishNumber $m.Groups['value'].Value
        if ($null -ne $n) { return [int]$n }
    }
    return $null
}

function Get-ExplicitNoticeRelation {
    param([string]$Text,[string]$Qualifier)
    $relations=@()
    if ($Text -match '(?i)\bwithin\b.{0,100}\b(?:days?|months?|years?)\b.{0,65}\b(?:prior|before|expir|expiry)') { $relations += 'within' }
    if ($Text -match '(?i)\b(?:not less than|at least|no later than|not later than)\b.{0,100}\b(?:days?|months?|years?)\b.{0,65}\b(?:prior|before|expir|expiry)') { $relations += 'at_least' }
    $relations=@($relations | Select-Object -Unique)
    if ($relations.Count -gt 1) { return 'conflicting' }
    if ($relations.Count -eq 1) { return $relations[0] }
    if ($Qualifier -match '(?i)\bwithin\b') { return 'within' }
    if ($Qualifier -match '(?i)not less than|at least|no later than|not later than') { return 'at_least' }
    if ($Qualifier -match '(?i)\bprior\b|\bbefore\b') { return 'exact' }
    return $null
}

function Get-StructuredCompanyRule {
    param($Dataset,[string]$Category,[string]$Version)
    $watch=[Diagnostics.Stopwatch]::StartNew()
    $records=@($Dataset.rules | Where-Object { $_.category -ceq $Category })
    $errorCode=$null; $rule=$null
    if ($Dataset.version -cne $Version) { $errorCode='POLICY_VERSION_MISMATCH' }
    elseif ($records.Count -ne 1) { $errorCode='RULE_NOT_FOUND_OR_AMBIGUOUS' }
    else { $rule=$records[0] }
    $watch.Stop()
    $script:RuleToolCalls += [ordered]@{tool='lookup_company_rule';tool_version='2.0';stage='runtime_policy';input=@{category=$Category;policy_version=$Version};output=@{ok=($null -eq $errorCode);rule=$rule;dataset_version=$Dataset.dataset_version};error=$errorCode;latency_s=$watch.Elapsed.TotalSeconds}
    return @{ok=($null -eq $errorCode);rule=$rule;error=$errorCode}
}

function Convert-ExtractionToFinding {
    param($Extraction,$Request,$Policy)
    $required=@('status','agreement_scope','jurisdictions','continuation_kind','duration_value','duration_unit','automatic_renewal','renewal_limit','max_renewals','notice_event','notice_relation','temporal_qualifier','evidence','explanation')
    $names=@($Extraction.PSObject.Properties.Name)
    foreach ($name in $required) { if ($names -notcontains $name) { throw ('SCHEMA: missing field '+$name) } }
    foreach ($name in $names) { if ($required -notcontains $name) { throw ('SCHEMA: unexpected field '+$name) } }
    if (@('present','not_found','ambiguous') -notcontains $Extraction.status) { throw 'SCHEMA: invalid status.' }
    if (@('target_agreement','attached_addendum','separate_agreement','unclear') -notcontains $Extraction.agreement_scope) { throw 'SCHEMA: invalid agreement_scope.' }
    if (-not ($Extraction.jurisdictions -is [Array]) -or -not ($Extraction.evidence -is [Array])) { throw 'SCHEMA: jurisdictions and evidence must be arrays.' }
    if (@($Extraction.jurisdictions | Where-Object {-not ($_ -is [string])}).Count) { throw 'SCHEMA: jurisdictions must contain strings.' }
    if (-not ($Extraction.explanation -is [string])) { throw 'SCHEMA: explanation must be a string.' }
    if ([string]::IsNullOrWhiteSpace([string]$Extraction.explanation)) { throw 'SCHEMA: explanation is required.' }
    if ($null -ne $Extraction.duration_value) {
        $v=$Extraction.duration_value
        if ($v -is [string] -or $v -is [bool] -or [double]::IsNaN([double]$v) -or [double]::IsInfinity([double]$v) -or [double]$v -le 0) { throw 'SCHEMA: duration_value must be a positive finite JSON number.' }
    }
    if ($null -ne $Extraction.duration_unit -and @('day','month','year') -notcontains $Extraction.duration_unit) { throw 'SCHEMA: invalid duration_unit.' }
    if ($null -ne $Extraction.automatic_renewal -and -not ($Extraction.automatic_renewal -is [bool])) { throw 'SCHEMA: automatic_renewal must be boolean or null.' }
    if ($null -ne $Extraction.continuation_kind -and @('fixed_periodic','indefinite','unknown') -notcontains $Extraction.continuation_kind) { throw 'SCHEMA: invalid continuation_kind.' }
    if ($null -ne $Extraction.renewal_limit -and @('one_additional','limited_count','unlimited','unspecified') -notcontains $Extraction.renewal_limit) { throw 'SCHEMA: invalid renewal_limit.' }
    if ($null -ne $Extraction.max_renewals) {
        $n=$Extraction.max_renewals
        if ($n -is [string] -or $n -is [bool] -or [double]::IsNaN([double]$n) -or [double]::IsInfinity([double]$n) -or [double]$n -le 0 -or [double]$n -ne [Math]::Floor([double]$n)) { throw 'SCHEMA: max_renewals must be a positive integer or null.' }
    }
    if ($null -ne $Extraction.notice_event -and @('nonrenewal','renewal_option','end_indefinite_continuation','general_termination','unknown') -notcontains $Extraction.notice_event) { throw 'SCHEMA: invalid notice_event.' }
    if ($null -ne $Extraction.notice_relation -and @('at_least','exact','within','other','unknown') -notcontains $Extraction.notice_relation) { throw 'SCHEMA: invalid notice_relation.' }
    if ($null -ne $Extraction.temporal_qualifier -and -not ($Extraction.temporal_qualifier -is [string])) { throw 'SCHEMA: temporal_qualifier must be a string or null.' }

    $evidence=@()
    foreach ($item in $Extraction.evidence) {
        $hits=@($Request.chunks | Where-Object { $_.chunk_id -ceq $item.chunk_id })
        if ($hits.Count -ne 1) { throw 'CITATION: chunk ID is outside the supplied contract context.' }
        $chunk=$hits[0]; $quote=Normalize-SourceText ([string]$item.quote)
        if (-not $quote -or -not (Normalize-SourceText $chunk.text).Contains($quote)) { throw 'CITATION: quote is not a literal substring of its chunk.' }
        $offset=[int]$chunk.start+([string]$chunk.text).IndexOf($quote,[StringComparison]::Ordinal)
        $prior=@($chunk.section_markers | Where-Object { $_.start -le $offset })
        $cross=@($chunk.section_markers | Where-Object { $_.start -gt $offset -and $_.start -lt ($offset+$quote.Length) })
        $section=$null
        if ($prior.Count -and -not $cross.Count) { $section=$prior[-1].label }
        $evidence += [ordered]@{chunk_id=$chunk.chunk_id;page=[int]$chunk.page;section=$section;quote=$quote;citation_verified=$true}
    }
    if ($Extraction.status -eq 'present' -and -not $evidence.Count) { throw 'CITATION: present finding needs evidence.' }
    if ($Extraction.status -eq 'not_found' -and $evidence.Count) { throw 'CITATION: not_found must not include asserted evidence.' }
    if ($Extraction.status -eq 'not_found') {
        foreach ($field in @('continuation_kind','duration_value','duration_unit','automatic_renewal','renewal_limit','max_renewals','notice_event','notice_relation','temporal_qualifier')) {
            if ($null -ne $Extraction.$field) { throw 'SCHEMA: not_found must not assert attribute values; use null and explain excluded evidence.' }
        }
        if ($Extraction.jurisdictions.Count) { throw 'SCHEMA: not_found must not assert jurisdictions.' }
    }
    $source=(@($evidence | ForEach-Object {$_.quote}) -join ' ')
    $present=$Extraction.status -eq 'present'
    if ($Request.category -eq 'Governing Law') {
        $irrelevant=@('continuation_kind','duration_value','duration_unit','automatic_renewal','renewal_limit','max_renewals','notice_event','notice_relation','temporal_qualifier')
    } elseif ($Request.category -eq 'Renewal Term') {
        $irrelevant=@('notice_event','notice_relation','temporal_qualifier')
    } else {
        $irrelevant=@('continuation_kind','automatic_renewal','renewal_limit','max_renewals')
    }
    foreach ($field in $irrelevant) { if ($null -ne $Extraction.$field) { throw ('SCHEMA: inapplicable field must be null: '+$field) } }
    if ($Request.category -ne 'Governing Law' -and $Extraction.jurisdictions.Count) { throw 'SCHEMA: jurisdictions must be empty outside governing law.' }
    if ($present -and @('target_agreement','attached_addendum') -notcontains $Extraction.agreement_scope) { throw 'SCOPE: evidence about a separate or unclear agreement must not be asserted as a present target-agreement finding.' }

    if ($present -and $Request.category -eq 'Renewal Term') {
        if ($null -eq $Extraction.continuation_kind) { throw 'SEMANTIC: present renewal needs a continuation_kind.' }
        if ($Extraction.continuation_kind -eq 'indefinite' -and ($null -ne $Extraction.duration_value -or $null -ne $Extraction.duration_unit -or $null -ne $Extraction.max_renewals)) { throw 'SEMANTIC: indefinite continuation has no invented fixed renewal period or count.' }
        if ($Extraction.continuation_kind -eq 'fixed_periodic' -and $source -match '(?i)continue in full force and effect thereafter until terminated') { throw 'SEMANTIC: the term evidence describes indefinite continuation; do not substitute the Contract Year definition as a renewal period.' }
        if ($Extraction.renewal_limit -eq 'one_additional' -and $Extraction.max_renewals -ne 1) { throw 'SEMANTIC: one_additional requires max_renewals=1.' }
        if ($Extraction.renewal_limit -eq 'limited_count' -and $null -eq $Extraction.max_renewals) { throw 'SEMANTIC: limited_count requires the explicit finite bound.' }
        if ($Extraction.renewal_limit -eq 'unlimited' -and $null -ne $Extraction.max_renewals) { throw 'SEMANTIC: unlimited renewal cannot have a finite max_renewals.' }
        $declared=Get-ExplicitRenewalCount $source
        if ($null -ne $declared -and ($Extraction.max_renewals -ne $declared -or @('one_additional','limited_count') -notcontains $Extraction.renewal_limit)) { throw ('SEMANTIC: quoted evidence states a finite renewal bound of '+$declared+'; preserve it.') }
    }
    if ($present -and $Request.category -eq 'Notice Period To Terminate Renewal') {
        $noticeDurations=@(Get-EvidenceDurations $source)
        if ($noticeDurations.Count -gt 0 -and ($null -eq $Extraction.duration_value -or $null -eq $Extraction.duration_unit)) {
            throw 'SEMANTIC: preserve the quoted notice quantity in duration_value and duration_unit. These fields describe notice time even for indefinite continuation; they are not renewal attributes. If the notice quantity is unresolved use ambiguous.'
        }
        if ($null -eq $Extraction.notice_event -or $Extraction.notice_event -eq 'general_termination') { throw 'SCOPE: generic termination alone is not the target renewal-notice event; identify the relevant event or return not_found/ambiguous.' }
        if (@('at_least','exact','within') -contains $Extraction.notice_relation -and [string]::IsNullOrWhiteSpace([string]$Extraction.temporal_qualifier)) { throw 'SEMANTIC: include the literal temporal qualifier supporting the notice relation, or mark the relation unknown.' }
        if ($Extraction.temporal_qualifier -and -not $source.ToLowerInvariant().Contains(([string]$Extraction.temporal_qualifier).ToLowerInvariant())) { throw 'CITATION: temporal_qualifier is not in the quoted source.' }
        $relation=Get-ExplicitNoticeRelation $source ([string]$Extraction.temporal_qualifier)
        if ($relation -eq 'conflicting') { throw 'SEMANTIC: conflicting notice operators; quote the specific event or mark ambiguous.' }
        if ($relation -and $Extraction.notice_relation -ne $relation) { throw ('SEMANTIC: quoted notice wording requires relation '+$relation+'; preserve the source operator.') }
    }
    if ($present -and $Request.category -ne 'Governing Law' -and $null -ne $Extraction.duration_value) {
        $durations=@(Get-EvidenceDurations $source)
        if ($durations.Count) {
            $found=$false
            foreach ($duration in $durations) {
                if ($duration.unit -eq $Extraction.duration_unit -and [Math]::Abs($duration.value-[double]$Extraction.duration_value) -lt .000001) { $found=$true }
                if ($Request.category -eq 'Renewal Term' -and @('month','year') -contains $duration.unit -and @('month','year') -contains $Extraction.duration_unit) {
                    $a=$duration.value; $b=[double]$Extraction.duration_value
                    if ($duration.unit -eq 'year') { $a*=12 }; if ($Extraction.duration_unit -eq 'year') { $b*=12 }
                    if ([Math]::Abs($a-$b) -lt .000001) { $found=$true }
                }
            }
            if (-not $found) { throw 'SEMANTIC: duration value/unit is not supported by a recognized source duration. Preserve source units or mark ambiguous.' }
        }
    }

    $lookup=Get-StructuredCompanyRule $Policy $Request.category 'synthetic-company-v0.1'
    $rule=$lookup.rule; $policyStatus='unknown'; $rules=@(); $attributes=[ordered]@{agreement_scope=$Extraction.agreement_scope}
    $reason=[string]$Extraction.explanation
    if ($Request.category -eq 'Governing Law') {
        $jurisdictions=@($Extraction.jurisdictions | ForEach-Object {([string]$_).Trim()})
        if ($present -and (-not $jurisdictions.Count -or @($jurisdictions | Where-Object {-not $_}).Count)) { throw 'SCHEMA: present governing law requires nonempty jurisdictions.' }
        $attributes.jurisdiction=$jurisdictions -join '; '
        if ($present -and $lookup.ok) {
            $outside=@()
            foreach ($name in $jurisdictions) {
                $canonical=$name
                if ($name -match '^(?:The )?(?:State of )?New York(?:,? (?:United States(?: of America)?|USA))?$') {$canonical='New York'}
                if ($name -match '^(?:The )?(?:State of )?Delaware(?:,? (?:United States(?: of America)?|USA))?$') {$canonical='Delaware'}
                if ($rule.allowed_jurisdictions -notcontains $canonical) {$outside+=$name}
            }
            if ($outside.Count) {$policyStatus='flagged';$rules=@($rule.rule_id)} else {$policyStatus='no_flag'}
        }
    }
    else {
        $attributes.duration_value=$Extraction.duration_value; $attributes.duration_unit=$Extraction.duration_unit
        if ($Request.category -eq 'Renewal Term') {
            $attributes.continuation_kind=$Extraction.continuation_kind; $attributes.automatic_renewal=$Extraction.automatic_renewal
            $attributes.renewal_limit=$Extraction.renewal_limit; $attributes.max_renewals=$Extraction.max_renewals
            if ($present -and $lookup.ok -and $Extraction.continuation_kind -eq 'fixed_periodic' -and $null -ne $Extraction.duration_value -and @('month','year') -contains $Extraction.duration_unit) {
                $months=[double]$Extraction.duration_value; if ($Extraction.duration_unit -eq 'year') {$months*=12}
                if ($months -gt $rule.max_renewal_months) {$policyStatus='flagged';$rules=@($rule.rule_id)} else {$policyStatus='no_flag'}
            }
        }
        else {
            $attributes.notice_event=$Extraction.notice_event; $attributes.notice_relation=$Extraction.notice_relation; $attributes.temporal_qualifier=$Extraction.temporal_qualifier
            if ($present -and $lookup.ok -and $rule.eligible_notice_events -contains $Extraction.notice_event -and $rule.eligible_notice_relations -contains $Extraction.notice_relation -and $Extraction.duration_unit -eq 'day' -and $null -ne $Extraction.duration_value) {
                if ([double]$Extraction.duration_value -gt $rule.max_nonrenewal_notice_days) {$policyStatus='flagged';$rules=@($rule.rule_id)} else {$policyStatus='no_flag'}
            }
        }
    }
    if (-not $lookup.ok) {$reason+=' Rule lookup failed: '+$lookup.error}
    if ($policyStatus -eq 'unknown') {$reason+=' Company-rule applicability or value remains unresolved; human review is required.'}
    return [ordered]@{category=$Request.category;status=$Extraction.status;attributes=$attributes;evidence=@($evidence);triggered_rules=@($rules);policy_status=$policyStatus;reason=$reason}
}

function New-UnresolvedFinding {
    param([string]$Category,[string]$Reason)
    return [ordered]@{category=$Category;status='parse_error';attributes=@{};evidence=@();triggered_rules=@();policy_status='unknown';reason=$Reason}
}

function Get-ReviewDecision {
    param([Array]$Findings)
    $expected=@('Governing Law','Renewal Term','Notice Period To Terminate Renewal')
    if ($Findings.Count -ne 3 -or (@($Findings | ForEach-Object {$_.category}) -join '|') -ne ($expected -join '|')) { return @{review_status='incomplete';recommendation='manual_review'} }
    if (@($Findings | Where-Object {$_.status -ne 'present' -or $_.policy_status -eq 'unknown'}).Count) { return @{review_status='incomplete';recommendation='manual_review'} }
    if (@($Findings | Where-Object {@($_.triggered_rules).Count -gt 0}).Count) { return @{review_status='complete_within_scope';recommendation='negotiate'} }
    return @{review_status='complete_within_scope';recommendation='no_flag_within_scope'}
}
