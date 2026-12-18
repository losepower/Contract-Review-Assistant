param([string]$OutputDirectory = (Join-Path $PSScriptRoot 'results'))

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$category = 'Notice Period To Terminate Renewal'
. (Join-Path $root 'tools\reserved-evaluation\V1\V1-Core.ps1')
Set-Item Function:Convert-V1ExtractionToFinding -Value ${function:Convert-ExtractionToFinding}
. (Join-Path $PSScriptRoot 'V22-Core.ps1')

function Read-JsonFile([string]$Path) {
    Get-Content -Raw -Encoding UTF8 -LiteralPath $Path | ConvertFrom-Json
}

function Get-NoticeAction($Finding) {
    if ($Finding.status -eq 'present' -and $Finding.policy_status -in @('flagged','no_flag')) {
        return $Finding.policy_status
    }
    return 'manual_review'
}

function Measure-Comparison($Rows, [string]$Version) {
    $totalClean = @($Rows | Where-Object kind -eq 'clean').Count
    $shouldFlag = @($Rows | Where-Object expected -eq 'flagged')
    $wrongEvent = @($Rows | Where-Object kind -eq 'wrong_event')
    $missed = @($shouldFlag | Where-Object { $_.$Version -ne 'flagged' })
    [ordered]@{
        exact_actions = @($Rows | Where-Object { $_.$Version -eq $_.expected }).Count
        cases = $Rows.Count
        correct_pairs = @($Rows | Group-Object pair | Where-Object {
            @($_.Group | Where-Object { $_.$Version -ne $_.expected }).Count -eq 0
        }).Count
        missed_flags = $missed.Count
        missed_flags_sent_to_review = @($missed | Where-Object { $_.$Version -eq 'manual_review' }).Count
        silent_missed_flags = @($missed | Where-Object { $_.$Version -eq 'no_flag' }).Count
        flag_expected_cases = $shouldFlag.Count
        unnecessary_referrals = @($Rows | Where-Object { $_.kind -eq 'clean' -and $_.$Version -eq 'manual_review' }).Count
        clean_cases = $totalClean
        wrong_events_automatically_accepted = @($wrongEvent | Where-Object { $_.$Version -ne 'manual_review' }).Count
        wrong_events_flagged = @($wrongEvent | Where-Object { $_.$Version -eq 'flagged' }).Count
        wrong_events_cleared = @($wrongEvent | Where-Object { $_.$Version -eq 'no_flag' }).Count
        wrong_event_cases = $wrongEvent.Count
    }
}

$fixtures = Read-JsonFile (Join-Path $PSScriptRoot 'fixtures.json')
$policyV1 = Read-JsonFile (Join-Path $root 'config\policy.json')
$policyV21 = Read-JsonFile (Join-Path $root 'config\company-rules-v2.json')
$noticeRule = @($policyV21.rules | Where-Object category -eq $category)
if ($fixtures.Count -ne 12 -or $noticeRule.Count -ne 1 -or
    $policyV1.max_nonrenewal_notice_days -ne $noticeRule[0].max_nonrenewal_notice_days) {
    throw "Unexpected fixtures or policy: $($fixtures.Count) cases, $($noticeRule.Count) rules, thresholds $($policyV1.max_nonrenewal_notice_days) / $($noticeRule[0].max_nonrenewal_notice_days)."
}
foreach ($pair in ($fixtures | Group-Object pair)) {
    if ($pair.Count -ne 2 -or @($pair.Group.kind | Sort-Object -Unique).Count -ne 2 -or
        @($pair.Group.days | Sort-Object -Unique).Count -ne 1) { throw "Invalid matched pair: $($pair.Name)" }
}

$rows = @(foreach ($case in $fixtures) {
    $sourcePdf = Join-Path $PSScriptRoot $case.pdf
    if ((Get-FileHash -LiteralPath $sourcePdf -Algorithm SHA256).Hash -ne $case.sha256) {
        throw "Source PDF hash mismatch for $($case.id)."
    }
    $chunkId = "$($case.id):p$($case.page)"
    $request = [pscustomobject]@{category=$category; chunks=@([pscustomobject]@{
        chunk_id=$chunkId; page=$case.page; start=0; text=$case.source_context; section=$null; section_markers=@()
    })}
    # Hold the model claim constant: every supplied candidate claims that its
    # original quote is a present notice for the requested nonrenewal category.
    $v1 = [ordered]@{
        status='present'; jurisdictions=@(); duration_value=$case.days; duration_unit='day'
        automatic_renewal=$null; renewal_limit=$null; notice_relation=$case.notice_relation
        evidence=@([pscustomobject]@{chunk_id=$chunkId;quote=$case.quote})
        explanation='Controlled candidate for the requested notice category.'
    }
    $v21 = [ordered]@{}
    foreach ($key in $v1.Keys) { $v21[$key] = $v1[$key] }
    $v21.agreement_scope='target_agreement'
    $v21.continuation_kind=$null
    $v21.max_renewals=$null
    $v21.notice_event='nonrenewal'
    $v21.temporal_qualifier=$case.temporal_qualifier

    $one = Convert-V1ExtractionToFinding ([pscustomobject]$v1) $request $policyV1
    $twoOne = Convert-V21ExtractionToFinding ([pscustomobject]$v21) $request $policyV21
    $eventCandidate = [pscustomobject]$v21
    $twoTwo = Convert-ExtractionToFinding $eventCandidate $request $policyV21
    if ($eventCandidate.status -ne 'present' -or $eventCandidate.notice_event -ne 'nonrenewal') {
        throw 'Original controlled input was mutated.'
    }
    if ($case.kind -eq 'wrong_event' -and ($twoTwo.status -ne 'ambiguous' -or $twoTwo.triggered_rules.Count)) {
        throw "Wrong event reached policy classification in $($case.id)."
    }
    if (-not $one.evidence[0].citation_verified -or -not $twoOne.evidence[0].citation_verified -or
        -not $twoTwo.evidence[0].citation_verified) { throw "Citation did not verify for $($case.id)." }
    [pscustomobject]@{
        id=$case.id; pair=$case.pair; kind=$case.kind; days=$case.days; source=$case.pdf; page=$case.page
        event=$case.event; expected=$case.expected_action; V1=(Get-NoticeAction $one)
        V21=(Get-NoticeAction $twoOne); V22=(Get-NoticeAction $twoTwo); V22_status=$twoTwo.status
        V22_reason=$twoTwo.reason; quote=$case.quote
    }
})

# A second pass uses the genuine archived V1/V2.1 outputs and rechecks frozen
# V2.1 notice responses using the new guard. No new Qwen calls are involved.
$frozen = Read-JsonFile (Join-Path $root 'runs\reserved-evaluation\reports.json')
$rawRuns = Read-JsonFile (Join-Path $root 'runs\reserved-evaluation\replay-inputs-V21.json')
$gold = @(Get-Content -Encoding UTF8 -LiteralPath (Join-Path $root 'data\gold\eval_reserved.jsonl') |
    ForEach-Object { $_ | ConvertFrom-Json } | Where-Object category -eq $category)
if ($rawRuns.Count -ne 20 -or $frozen.V1.Count -ne 20 -or $frozen.'V2.1'.Count -ne 20 -or $gold.Count -ne 20) {
    throw 'The historical replay requires all 20 reserved contracts.'
}

$replayRows = @(foreach ($raw in $rawRuns) {
    $id = $raw.input.contract_id
    $r1 = @($frozen.V1 | Where-Object contract_id -eq $id)[0]
    $r21 = @($frozen.'V2.1' | Where-Object contract_id -eq $id)[0]
    $label = @($gold | Where-Object contract_id -eq $id)[0]
    if ($null -eq $r1 -or $null -eq $r21 -or $null -eq $label) { throw "Missing frozen data for $id." }
    $request = @($raw.input.requests | Where-Object category -eq $category)[0]
    $call = $raw.run.calls | Where-Object {
        $_.category -eq $category -and $_.http_status -eq 200 -and -not $_.validation_error -and -not $_.transport_error
    } | Select-Object -Last 1
    if ($null -eq $call) { throw "No successful recorded notice extraction for $id." }
    $reply = [string](($call.response_body | ConvertFrom-Json).choices[0].message.content)
    $reply = $reply.Trim() -replace '^```(?:json)?\s*|\s*```$', ''
    $extraction = $reply | ConvertFrom-Json
    $one = @($r1.findings | Where-Object category -eq $category)[0]
    $twoOne = @($r21.findings | Where-Object category -eq $category)[0]
    $baselineReplay = Convert-V21ExtractionToFinding $extraction $request $raw.input.policy
    if ($baselineReplay.status -ne $twoOne.status -or $baselineReplay.policy_status -ne $twoOne.policy_status) {
        throw "Historical replay disagrees with the saved V2.1 notice finding for $id."
    }
    $twoTwo = Convert-ExtractionToFinding $extraction $request $raw.input.policy
    $findings = @(foreach ($finding in $r21.findings) {
        if ($finding.category -eq $category) { $twoTwo } else { $finding }
    })
    $decision = Get-ReviewDecision $findings
    [pscustomobject]@{
        contract_id=$id; CUAD_notice_answerable=$label.is_answerable
        V1_notice=(Get-NoticeAction $one); V21_notice=(Get-NoticeAction $twoOne); V22_notice=(Get-NoticeAction $twoTwo)
        V1_recommendation=$r1.recommendation; V21_recommendation=$r21.recommendation
        V22_recommendation=$decision.recommendation; V22_reason=$twoTwo.reason
    }
})
$q1 = @($replayRows | Where-Object contract_id -eq '15c6ad275774')[0]
if ($q1.V21_recommendation -ne 'no_flag_within_scope' -or $q1.V22_recommendation -ne 'manual_review') {
    throw 'The Q1 regression replay did not route the wrong event to review.'
}

[IO.Directory]::CreateDirectory($OutputDirectory) | Out-Null
$rows | Export-Csv -LiteralPath (Join-Path $OutputDirectory 'paired-case-results.csv') -NoTypeInformation -Encoding UTF8
$replayRows | Export-Csv -LiteralPath (Join-Path $OutputDirectory 'reserved-replay-results.csv') -NoTypeInformation -Encoding UTF8
$evaluation = [ordered]@{
    scope='Controlled policy-layer tests on original PDF quotations. The extracted field claim is held fixed and is deliberately wrong on the mismatched-event side.'
    fresh_model_calls=0
    pairs=($fixtures.Count / 2)
    counts=[ordered]@{
        V1=(Measure-Comparison $rows 'V1')
        V21=(Measure-Comparison $rows 'V21')
        V22=(Measure-Comparison $rows 'V22')
    }
    code_sha256=[ordered]@{
        V1=(Get-FileHash -LiteralPath (Join-Path $root 'tools\reserved-evaluation\V1\V1-Core.ps1')).Hash.ToLowerInvariant()
        V21=(Get-FileHash -LiteralPath (Join-Path $root 'tools\reserved-evaluation\V21\V2-Core.ps1')).Hash.ToLowerInvariant()
        V22=(Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'V22-Core.ps1')).Hash.ToLowerInvariant()
    }
    reserved_replay=[ordered]@{
        contracts=$replayRows.Count
        notice_actions_changed=@($replayRows | Where-Object { $_.V21_notice -ne $_.V22_notice }).Count
        contract_recommendations_changed=@($replayRows | Where-Object { $_.V21_recommendation -ne $_.V22_recommendation }).Count
        q1=$q1
    }
}
$evaluation | ConvertTo-Json -Depth 9 | Set-Content -LiteralPath (Join-Path $OutputDirectory 'summary.json') -Encoding UTF8
$evaluation.counts | ConvertTo-Json -Depth 4
$evaluation.reserved_replay | ConvertTo-Json -Depth 4
