# Pure validation and company-rule functions. No network calls or credentials.
function Normalize-SourceText {
    param([string]$Text)
    return [regex]::Replace($Text, '\s+', ' ').Trim()
}

function Convert-ExtractionToFinding {
    param($Extraction, $Request, $Policy)
    $required = @('status','jurisdictions','duration_value','duration_unit','automatic_renewal','renewal_limit','notice_relation','evidence','explanation')
    $names = @($Extraction.PSObject.Properties.Name)
    foreach ($name in $required) { if ($names -notcontains $name) { throw "Missing JSON field: $name" } }
    foreach ($name in $names) { if ($required -notcontains $name) { throw "Unexpected JSON field: $name" } }
    if (@('present','not_found','ambiguous') -notcontains $Extraction.status) { throw "Invalid status." }
    if (-not ($Extraction.jurisdictions -is [Array])) { throw "jurisdictions must be an array." }
    if (-not ($Extraction.evidence -is [Array])) { throw "evidence must be an array." }
    if ([string]::IsNullOrWhiteSpace([string]$Extraction.explanation)) { throw "An explanation is required." }
    $evidence = @()
    foreach ($item in $Extraction.evidence) {
        $matches = @($Request.chunks | Where-Object { $_.chunk_id -ceq $item.chunk_id })
        if ($matches.Count -ne 1) { throw "Evidence chunk_id is not in the supplied context." }
        $chunk = $matches[0]
        $quote = Normalize-SourceText ([string]$item.quote)
        if (-not $quote -or -not (Normalize-SourceText $chunk.text).Contains($quote)) { throw "Evidence quote is not a literal substring of its chunk." }
        $evidence += [ordered]@{ chunk_id=$chunk.chunk_id; page=[int]$chunk.page; section=$chunk.section; quote=$quote; citation_verified=$true }
    }
    if ($Extraction.status -eq 'present' -and $evidence.Count -eq 0) { throw "Present findings require evidence." }
    if ($Extraction.status -eq 'not_found' -and $evidence.Count -gt 0) { throw "not_found must not include asserted evidence." }
    $attributes = [ordered]@{}
    $policyStatus = 'unknown'
    $rules = @()
    $reason = [string]$Extraction.explanation
    if ($Request.category -eq 'Governing Law') {
        $jurisdictions = @($Extraction.jurisdictions | ForEach-Object { ([string]$_).Trim() })
        if ($jurisdictions | Where-Object { [string]::IsNullOrWhiteSpace($_) }) { throw "Empty jurisdiction." }
        $attributes.jurisdiction = $jurisdictions -join '; '
        if ($Extraction.status -eq 'present') {
            if ($jurisdictions.Count -eq 0) { throw "Present governing law needs a jurisdiction." }
            $outside = @()
            foreach ($value in $jurisdictions) {
                $canonical = $value
                if ($value -match '^(?:State of )?New York(?:,? (?:United States(?: of America)?|USA))?$') { $canonical='New York' }
                if ($value -match '^(?:State of )?Delaware(?:,? (?:United States(?: of America)?|USA))?$') { $canonical='Delaware' }
                if ($Policy.allowed_jurisdictions -notcontains $canonical) { $outside += $value }
            }
            if ($outside.Count) { $policyStatus='flagged'; $rules=@('GOV-01'); $reason+=' Outside the fictional company allowlist.' }
            else { $policyStatus='no_flag'; $reason+=' Within the fictional company allowlist.' }
        }
    }
    else {
        $value = $Extraction.duration_value
        $unit = $Extraction.duration_unit
        if ($null -ne $value) {
            if ($value -is [string] -or $value -is [bool]) { throw "duration_value must be a JSON number or null." }
            $number = [double]$value
            if ([double]::IsNaN($number) -or [double]::IsInfinity($number) -or $number -le 0) { throw "duration_value must be positive and finite." }
        }
        if ($null -ne $unit -and @('day','month','year') -notcontains $unit) { throw "Invalid duration unit." }
        $attributes.duration_value = $value
        $attributes.duration_unit = $unit
        if ($Request.category -eq 'Renewal Term') {
            if ($null -ne $Extraction.automatic_renewal -and -not ($Extraction.automatic_renewal -is [bool])) { throw "automatic_renewal must be boolean or null." }
            if ($null -ne $Extraction.renewal_limit -and @('one_additional','repeating','unspecified') -notcontains $Extraction.renewal_limit) { throw "Invalid renewal_limit." }
            $attributes.automatic_renewal = $Extraction.automatic_renewal
            $attributes.renewal_limit = $Extraction.renewal_limit
            if ($Extraction.status -eq 'present' -and $null -ne $value -and @('month','year') -contains $unit) {
                $months = [double]$value
                if ($unit -eq 'year') { $months *= 12 }
                if ($months -gt $Policy.max_renewal_months) { $policyStatus='flagged'; $rules=@('RENEW-01') }
                else { $policyStatus='no_flag' }
            }
        }
        else {
            if ($null -ne $Extraction.notice_relation -and @('at_least','exact','within','other','unknown') -notcontains $Extraction.notice_relation) { throw "Invalid notice_relation." }
            $attributes.notice_relation = $Extraction.notice_relation
            if ($Extraction.status -eq 'present' -and $null -ne $value -and $unit -eq 'day' -and @('at_least','exact') -contains $Extraction.notice_relation) {
                if ([double]$value -gt $Policy.max_nonrenewal_notice_days) { $policyStatus='flagged'; $rules=@('NOTICE-01') }
                else { $policyStatus='no_flag' }
            }
        }
    }
    if ($Extraction.status -ne 'present') { $policyStatus='unknown'; $rules=@() }
    return [ordered]@{ category=$Request.category; status=$Extraction.status; attributes=$attributes; evidence=@($evidence); triggered_rules=@($rules); policy_status=$policyStatus; reason=$reason }
}

function New-UnresolvedFinding {
    param([string]$Category, [string]$Reason)
    return [ordered]@{ category=$Category; status='parse_error'; attributes=@{}; evidence=@(); triggered_rules=@(); policy_status='unknown'; reason=$Reason }
}

function Get-ReviewDecision {
    param([Array]$Findings)
    $expected=@('Governing Law','Renewal Term','Notice Period To Terminate Renewal')
    if ($Findings.Count -ne 3 -or (@($Findings | ForEach-Object { $_.category }) -join '|') -ne ($expected -join '|')) {
        return @{ review_status='incomplete'; recommendation='manual_review' }
    }
    $unresolved = @($Findings | Where-Object { $_.status -ne 'present' -or $_.policy_status -eq 'unknown' })
    if ($unresolved.Count) { return @{ review_status='incomplete'; recommendation='manual_review' } }
    $flagged = @($Findings | Where-Object { @($_.triggered_rules).Count -gt 0 })
    if ($flagged.Count) { return @{ review_status='complete_within_scope'; recommendation='negotiate' } }
    return @{ review_status='complete_within_scope'; recommendation='no_flag_within_scope' }
}
