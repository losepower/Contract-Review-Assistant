# Keep the frozen V2.1 validator and policy engine as the shared implementation.
. (Join-Path $PSScriptRoot '..\reserved-evaluation\V21\V2-Core.ps1')
Set-Item Function:Convert-V21ExtractionToFinding -Value ${function:Convert-ExtractionToFinding}

function Test-NonrenewalEvidence {
    param($Extraction, $Request)

    if ($Extraction.duration_unit -ne 'day' -or $null -eq $Extraction.duration_value -or
        $Extraction.duration_value -is [string] -or $Extraction.duration_value -is [bool]) { return $false }

    $notice = '\b(?:notice|notif(?:y|ies|ied|ication)|(?:request|requests)\s+in\s+writing)\b'
    $nonrenewal = '(?i)\b(?:non[\s-]?renewal|not\s+(?:(?:to|be)\s+)*renew(?:ed)?|declin(?:e|es|ing)\s+to\s+renew)\b'
    $automaticRenewal = '(?i)\b(?:automatic(?:ally)?\b.{0,45}\b(?:renew\w*|extend\w*)|renew\w*\b.{0,20}\bautomatically)\b'
    $termEnd = '(?i)\b(?:prior\s+to|before|in\s+advance\s+of)\b.{0,100}\b(?:expir\w*|end\s+of|anniversary)\b'
    $differentEvent = '(?i)\b(?:desired|proposed|effective)\s+(?:date\s+of\s+termination|termination\s+date)\b|\b(?:for\s+(?:any|no)\s+reason|without\s+cause|material\s+breach|cure\s+(?:period|such\s+breach))\b'

    foreach ($citation in $Extraction.evidence) {
        $matching = @($Request.chunks | Where-Object { $_.chunk_id -ceq $citation.chunk_id })
        if ($matching.Count -ne 1) { continue }
        $quote = Normalize-SourceText ([string]$citation.quote)
        if (-not $quote -or -not (Normalize-SourceText ([string]$matching[0].text)).Contains($quote)) { continue }

        $previous = ''
        foreach ($statement in ($quote -split '(?<=[.!?;])\s+')) {
            $candidate = $statement
            if ($statement -match '(?i)^(?:such|this|that)\s+(?:written\s+)?notice\b' -and
                $previous -match $notice -and $previous -match $nonrenewal -and $previous -notmatch $differentEvent) {
                # A direct reference to the immediately preceding notice can bind the duration.
                $candidate = "$previous $statement"
            }
            $previous = $statement
            if ($candidate -notmatch $notice -or $candidate -match $differentEvent) { continue }

            $explicit = $candidate -match $nonrenewal
            $renewalException = $candidate -match $automaticRenewal -and
                $candidate -match "\bunless\b.{0,230}$notice" -and $candidate -match $termEnd
            if (-not ($explicit -or $renewalException)) { continue }

            $days = @(Get-EvidenceDurations $candidate | Where-Object { $_.unit -eq 'day' } |
                ForEach-Object { $_.value } | Sort-Object -Unique)
            if ($days.Count -eq 1 -and [Math]::Abs([double]$days[0] - [double]$Extraction.duration_value) -lt .000001) {
                return $true
            }
        }
    }
    return $false
}

function Convert-ExtractionToFinding {
    param($Extraction, $Request, $Policy)

    if ($Request.category -ne 'Notice Period To Terminate Renewal' -or
        $Extraction.status -ne 'present' -or $Extraction.notice_event -ne 'nonrenewal' -or
        (Test-NonrenewalEvidence $Extraction $Request)) {
        return Convert-V21ExtractionToFinding $Extraction $Request $Policy
    }

    # The frozen schema and literal quote checks still run. An ambiguous
    # finding cannot enter the threshold branch or trigger a policy rule.
    $unresolved = $Extraction.PSObject.Copy()
    $unresolved.status = 'ambiguous'
    $unresolved.notice_event = 'unknown'
    $finding = Convert-V21ExtractionToFinding $unresolved $Request $Policy
    $finding.reason = 'Event evidence gate: the cited wording does not establish that this duration applies to non-renewal. Human review is required before applying the threshold.'
    return $finding
}
