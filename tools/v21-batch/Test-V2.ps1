$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'V2-Core.ps1')
$policy=[IO.File]::ReadAllText((Join-Path $PSScriptRoot 'company-rules.json'),[Text.Encoding]::UTF8) | ConvertFrom-Json
$script:Checks=0
function Assert-True { param([bool]$Condition,[string]$Message) if (-not $Condition) {throw $Message}; $script:Checks++ }
function Assert-Rejected { param([scriptblock]$Action,[string]$Prefix) $rejected=$false; try { & $Action | Out-Null } catch {if ($_.Exception.Message.StartsWith($Prefix)) {$rejected=$true} else {throw}}; Assert-True $rejected ('Expected rejection: '+$Prefix) }
function New-Extraction {
    return ('{"status":"present","agreement_scope":"target_agreement","jurisdictions":[],"continuation_kind":null,"duration_value":null,"duration_unit":null,"automatic_renewal":null,"renewal_limit":null,"max_renewals":null,"notice_event":null,"notice_relation":null,"temporal_qualifier":null,"evidence":[],"explanation":"Synthetic offline test fixture."}' | ConvertFrom-Json)
}
function New-Request {
    param([string]$Category,[string]$Text)
    return [pscustomobject]@{category=$Category;chunks=@([pscustomobject]@{chunk_id='synthetic:v2:p1:c0';page=1;start=0;text=$Text;section_markers=@()})}
}
function Set-Evidence { param($Extraction,$Request) $Extraction.evidence=@([pscustomobject]@{chunk_id=$Request.chunks[0].chunk_id;quote=$Request.chunks[0].text}) }

$r=New-Request 'Governing Law' 'This Agreement is governed by the laws of New York.'
$x=New-Extraction; $x.jurisdictions=@('State of New York'); Set-Evidence $x $r
$f=Convert-ExtractionToFinding $x $r $policy
Assert-True ($f.policy_status -eq 'no_flag') 'Allowed governing law was flagged.'
$x.evidence[0].quote='An invented source quote.'
Assert-Rejected {Convert-ExtractionToFinding $x $r $policy} 'CITATION:'

$r=New-Request 'Renewal Term' 'A separate lease renews for eighteen months.'
$x=New-Extraction; $x.agreement_scope='separate_agreement'; $x.continuation_kind='fixed_periodic'; $x.duration_value=18; $x.duration_unit='month'; $x.renewal_limit='unlimited'; Set-Evidence $x $r
Assert-Rejected {Convert-ExtractionToFinding $x $r $policy} 'SCOPE:'

$r=New-Request 'Notice Period To Terminate Renewal' 'Nonrenewal notice may be given within forty-five (45) days prior to expiry.'
$x=New-Extraction; $x.duration_value=45; $x.duration_unit='day'; $x.notice_event='nonrenewal'; $x.notice_relation='exact'; $x.temporal_qualifier='within'; Set-Evidence $x $r
Assert-Rejected {Convert-ExtractionToFinding $x $r $policy} 'SEMANTIC:'
$x.notice_relation='within'; $f=Convert-ExtractionToFinding $x $r $policy
Assert-True ($f.policy_status -eq 'unknown') 'A window was used as an advance-notice threshold.'

$r=New-Request 'Notice Period To Terminate Renewal' 'Nonrenewal notice is due no later than forty-five (45) days prior to expiry.'
Set-Evidence $x $r; $x.temporal_qualifier='no later than'; $x.notice_relation='within'
Assert-Rejected {Convert-ExtractionToFinding $x $r $policy} 'SEMANTIC:'
$x.notice_relation='at_least'; $f=Convert-ExtractionToFinding $x $r $policy
Assert-True ($f.policy_status -eq 'no_flag') 'A supported minimum notice below the threshold was mishandled.'
$x.duration_value=90
Assert-Rejected {Convert-ExtractionToFinding $x $r $policy} 'SEMANTIC:'

$r=New-Request 'Renewal Term' 'This agreement shall continue in full force and effect thereafter until terminated.'
$x=New-Extraction; $x.continuation_kind='fixed_periodic'; $x.duration_value=12; $x.duration_unit='month'; $x.renewal_limit='unlimited'; Set-Evidence $x $r
Assert-Rejected {Convert-ExtractionToFinding $x $r $policy} 'SEMANTIC:'
$x.continuation_kind='indefinite'; $x.duration_value=$null; $x.duration_unit=$null; $x.renewal_limit='unspecified'
$f=Convert-ExtractionToFinding $x $r $policy
Assert-True ($f.attributes.continuation_kind -eq 'indefinite' -and $f.policy_status -eq 'unknown') 'Indefinite continuation was forced into a finite period.'

$r=New-Request 'Renewal Term' 'The contract may be extended for up to four (4) additional periods of six (6) months.'
$x=New-Extraction; $x.continuation_kind='fixed_periodic'; $x.duration_value=6; $x.duration_unit='month'; $x.automatic_renewal=$false; $x.renewal_limit='unlimited'; Set-Evidence $x $r
Assert-Rejected {Convert-ExtractionToFinding $x $r $policy} 'SEMANTIC:'
$x.renewal_limit='limited_count'; $x.max_renewals=4; $f=Convert-ExtractionToFinding $x $r $policy
Assert-True ($f.attributes.max_renewals -eq 4 -and $f.policy_status -eq 'no_flag') 'The finite count was not preserved.'

$r=New-Request 'Notice Period To Terminate Renewal' 'Either party may terminate this agreement on six months notice.'
$x=New-Extraction; $x.duration_value=6; $x.duration_unit='month'; $x.notice_event='general_termination'; $x.notice_relation='exact'; $x.temporal_qualifier='notice'; Set-Evidence $x $r
Assert-Rejected {Convert-ExtractionToFinding $x $r $policy} 'SCOPE:'
$x=New-Extraction; $x.status='not_found'; $f=Convert-ExtractionToFinding $x $r $policy
Assert-True ($f.policy_status -eq 'unknown' -and $f.evidence.Count -eq 0) 'Missing evidence was converted into a policy success.'

$lookup=Get-StructuredCompanyRule $policy 'Governing Law' 'wrong-version'
Assert-True (-not $lookup.ok -and $lookup.error -eq 'POLICY_VERSION_MISMATCH') 'Version mismatch was accepted.'
Assert-True (@($script:RuleToolCalls | Where-Object {$_.tool -eq 'lookup_company_rule'}).Count -gt 0) 'Structured rule queries were not traced.'
Assert-True ((Get-ReviewDecision @()).recommendation -eq 'manual_review') 'An empty review was approved.'
Assert-True ((Convert-EnglishNumber 'one hundred and twenty') -eq 120) 'English number parsing failed.'
$durations=@(Get-EvidenceDurations 'one hundred and twenty (120) calendar days')
Assert-True ($durations.Count -eq 1 -and $durations[0].value -eq 120) 'Calendar-day duration parsing failed.'
Assert-Rejected {Get-EvidenceDurations 'sixty (90) days'} 'SEMANTIC:'

$r=New-Request 'Notice Period To Terminate Renewal' 'After the initial term this agreement continues until terminated on thirty (30) calendar days prior written notice.'
$x=New-Extraction; $x.notice_event='end_indefinite_continuation'; $x.notice_relation='exact'; $x.temporal_qualifier='prior'; Set-Evidence $x $r
Assert-Rejected {Convert-ExtractionToFinding $x $r $policy} 'SEMANTIC:'
$x.duration_value=30; $x.duration_unit='day'; $f=Convert-ExtractionToFinding $x $r $policy
Assert-True ($f.attributes.duration_value -eq 30 -and $f.policy_status -eq 'unknown') 'Notice time was lost because continuation was indefinite.'
$r=New-Request 'Notice Period To Terminate Renewal' 'Nonrenewal notice must be given ninety (90) days prior to expiry.'
$x.notice_event='nonrenewal'; $x.duration_value=90; $x.temporal_qualifier='prior to'; Set-Evidence $x $r
$f=Convert-ExtractionToFinding $x $r $policy
Assert-True ($f.policy_status -eq 'flagged' -and $f.triggered_rules -contains 'NOTICE-01') 'Supported ninety-day nonrenewal notice was not flagged.'
$r=New-Request 'Notice Period To Terminate Renewal' 'A renewal option must be exercised no later than twelve (12) months prior to expiry.'
$x.notice_event='renewal_option'; $x.notice_relation='at_least'; $x.duration_value=12; $x.duration_unit='month'; $x.temporal_qualifier='no later than'; Set-Evidence $x $r
$f=Convert-ExtractionToFinding $x $r $policy
Assert-True ($f.attributes.duration_value -eq 12 -and $f.attributes.duration_unit -eq 'month' -and $f.policy_status -eq 'unknown') 'Calendar-month option notice was lost or approximated as days.'

Write-Output ('V21_SELF_TEST_PASSED: '+$script:Checks+' checks; synthetic fixtures only; no live model requests.')
