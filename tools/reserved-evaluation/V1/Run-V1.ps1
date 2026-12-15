param([string]$EnvFile = "", [switch]$SelfTest, [string]$InputFile = "requests.json", [string]$OutputFile = "results\v1-result.json", [switch]$BatchMode)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'V1-Core.ps1')

function Protect-Secret {
    param([string]$Text, [string]$Secret)
    if ($Secret) { return $Text.Replace($Secret, '[REDACTED]') }
    return $Text
}

function Read-Settings {
    param([string]$Path)
    $settings=@{}
    if ($Path -and [IO.File]::Exists($Path)) {
        foreach ($line in [IO.File]::ReadAllLines($Path)) {
            if ($line -match '^\s*([A-Z][A-Z0-9_]*)\s*=(.*)$') { $settings[$matches[1]]=$matches[2].Trim().Trim('"').Trim("'") }
        }
    }
    return $settings
}

if ($SelfTest) {
    $policy=[pscustomobject]@{allowed_jurisdictions=@('Delaware','New York');max_renewal_months=12;max_nonrenewal_notice_days=60}
    $request=[pscustomobject]@{category='Governing Law';chunks=@([pscustomobject]@{chunk_id='synthetic:p1:c0';page=1;section=$null;text='This agreement is governed by the laws of Delaware.'})}
    $extraction='{"status":"present","jurisdictions":["Delaware"],"duration_value":null,"duration_unit":null,"automatic_renewal":null,"renewal_limit":null,"notice_relation":null,"evidence":[{"chunk_id":"synthetic:p1:c0","quote":"laws of Delaware"}],"explanation":"Synthetic fixture."}' | ConvertFrom-Json
    $finding=Convert-ExtractionToFinding $extraction $request $policy
    if ($finding.policy_status -ne 'no_flag') { throw 'Allowlist test failed.' }
    $extraction.evidence[0].quote='invented quotation'
    $rejected=$false
    try { Convert-ExtractionToFinding $extraction $request $policy | Out-Null } catch { $rejected=$true }
    if (-not $rejected) { throw 'Invented quote was accepted.' }
    $request.category='Notice Period To Terminate Renewal'
    $request.chunks[0].text='Renewal can be stopped within forty days before expiry.'
    $extraction.jurisdictions=@()
    $extraction.duration_value=40
    $extraction.duration_unit='day'
    $extraction.notice_relation='within'
    $extraction.evidence[0].quote='within forty days before expiry'
    $finding=Convert-ExtractionToFinding $extraction $request $policy
    if ($finding.policy_status -ne 'unknown') { throw 'A notice window was converted to a minimum advance period.' }
    $extraction.notice_relation='exact'
    $extraction.duration_value=90
    $request.chunks[0].text='Nonrenewal notice must be given ninety days prior to expiry.'
    $extraction.evidence[0].quote='ninety days prior to expiry'
    $finding=Convert-ExtractionToFinding $extraction $request $policy
    if ($finding.policy_status -ne 'flagged') { throw 'Notice threshold test failed.' }
    $extraction.duration_value=-1
    $rejected=$false
    try { Convert-ExtractionToFinding $extraction $request $policy | Out-Null } catch { $rejected=$true }
    if (-not $rejected) { throw 'A negative duration was accepted.' }
    $unknown=New-UnresolvedFinding 'Renewal Term' 'Synthetic parser failure.'
    $decision=Get-ReviewDecision @($finding,$unknown)
    if ($decision.recommendation -ne 'manual_review') { throw 'Unresolved case was allowed through.' }
    if ((Get-ReviewDecision @()).recommendation -ne 'manual_review') { throw 'An empty review was allowed through.' }
    if ((Protect-Secret 'key FAKE_SECRET' 'FAKE_SECRET') -ne 'key [REDACTED]') { throw 'Secret redaction failed.' }
    Write-Output 'V1_SELF_TEST_PASSED (synthetic fixtures; no live model call or evaluation result)'
    exit 0
}

$token=''
$client=$null
$handler=$null
$inputData=$null
$findings=@()
$traces=@()
$fatal=''
$clock=New-Object Diagnostics.Stopwatch
$baseUrl='http://10.32.2.11:35000/v1'
$model='qwen3.8-27b'
$inputPath=if ([IO.Path]::IsPathRooted($InputFile)) { $InputFile } else { Join-Path $PSScriptRoot $InputFile }
$resultPath=if ([IO.Path]::IsPathRooted($OutputFile)) { $OutputFile } else { Join-Path $PSScriptRoot $OutputFile }
try {
    Write-Host 'Contract Review Assistant - V1 Reserved Evaluation'
    Write-Host 'Keep the university VPN connected. Codex does not need to stay online.'
    Write-Host 'This run extracts three categories from one development contract.'
    Write-Host ''
    $inputData=[IO.File]::ReadAllText($inputPath,[Text.Encoding]::UTF8) | ConvertFrom-Json
    if ($inputData.split -ne 'evaluation_reserved' -or @($inputData.requests).Count -ne 3) { throw 'Unexpected pilot input.' }
    $settings=@{}
    $candidates=@()
    if ($EnvFile) { $candidates += $EnvFile }
    $candidates += (Join-Path $PSScriptRoot '.env')
    $candidates += (Join-Path $PSScriptRoot '..\..\work\contract-review-assistant\.env')
    foreach ($path in $candidates) {
        if ([IO.File]::Exists($path)) {
            $settings=Read-Settings $path
            if ($settings.ContainsKey('COURSE_LLM_API_KEY') -and $settings.COURSE_LLM_API_KEY) { break }
        }
    }
    if ($settings.ContainsKey('COURSE_LLM_BASE_URL') -and $settings.COURSE_LLM_BASE_URL.TrimEnd('/') -ne $baseUrl) { throw 'Configuration points to a different endpoint; credentials were not sent.' }
    $processModel=[Environment]::GetEnvironmentVariable('COURSE_LLM_MODEL','Process')
    if ($processModel) { $model=$processModel }
    elseif ($settings.ContainsKey('COURSE_LLM_MODEL') -and $settings.COURSE_LLM_MODEL) { $model=$settings.COURSE_LLM_MODEL }
    $token=[Environment]::GetEnvironmentVariable('COURSE_LLM_API_KEY','Process')
    if (-not $token -and $settings.ContainsKey('COURSE_LLM_API_KEY')) { $token=$settings.COURSE_LLM_API_KEY }
    if ([string]::IsNullOrWhiteSpace($token)) {
        Write-Host 'Paste your personal MODEL API token. Input is hidden.'
        $secure=Read-Host 'Model API token' -AsSecureString
        $pointer=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try { $token=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
    }
    $token=$token.Trim()
    if (-not $token) { throw 'No model API token supplied.' }
    Add-Type -AssemblyName System.Net.Http
    $handler=New-Object System.Net.Http.HttpClientHandler
    $handler.UseProxy=$false
    $handler.AllowAutoRedirect=$false
    $client=New-Object System.Net.Http.HttpClient($handler)
    $client.Timeout=[TimeSpan]::FromSeconds(120)
    $client.DefaultRequestHeaders.Authorization=New-Object System.Net.Http.Headers.AuthenticationHeaderValue('Bearer',$token)
    $clock.Start()

    foreach ($request in $inputData.requests) {
        if ($fatal) { $findings += (New-UnresolvedFinding $request.category ('Skipped after request failure: '+$fatal)); continue }
        Write-Host ('Reviewing: '+$request.category)
        $messages=@($request.messages)
        $finding=$null
        $lastError='No valid extraction.'
        for ($attempt=1; $attempt -le 2; $attempt++) {
            $payload=[ordered]@{model=$model;messages=@($messages);temperature=0.0;max_tokens=2048;chat_template_kwargs=@{enable_thinking=$false}}
            $trace=[ordered]@{timestamp_utc=[DateTime]::UtcNow.ToString('o');category=$request.category;attempt=$attempt;request=$payload;http_status=$null;response_body='';latency_s=$null;validation_error='';transport_error=''}
            $callClock=[Diagnostics.Stopwatch]::StartNew()
            $response=$null
            $rawText=''
            try {
                $body=$payload | ConvertTo-Json -Depth 20 -Compress
                $content=New-Object System.Net.Http.StringContent($body,[Text.Encoding]::UTF8,'application/json')
                try { $response=$client.PostAsync($baseUrl+'/chat/completions',$content).GetAwaiter().GetResult() }
                finally { $content.Dispose() }
                $trace.http_status=[int]$response.StatusCode
                $raw=$response.Content.ReadAsStringAsync().GetAwaiter().GetResult()
                $trace.response_body=Protect-Secret $raw $token
                if (-not $response.IsSuccessStatusCode) { throw ('HTTP '+[int]$response.StatusCode+': '+$raw.Substring(0,[Math]::Min(1000,$raw.Length))) }
                $envelope=$raw | ConvertFrom-Json
                $rawText=[string]$envelope.choices[0].message.content
                if (-not $rawText.Trim()) { throw 'The model returned empty content.' }
                $jsonText=$rawText.Trim()
                if ($jsonText.StartsWith('```')) { $jsonText=[regex]::Replace($jsonText,'^```(?:json)?\s*|\s*```$','') }
                try {
                    $extraction=$jsonText | ConvertFrom-Json
                    $finding=Convert-ExtractionToFinding $extraction $request $inputData.policy
                }
                catch {
                    $lastError=Protect-Secret $_.Exception.Message $token
                    $trace.validation_error=$lastError
                    if ($attempt -eq 1) {
                        $messages += [pscustomobject]@{role='assistant';content=$rawText}
                        $messages += [pscustomobject]@{role='user';content=('The response failed validation: '+$lastError+'. Return a corrected JSON object with every required field, using only the same supplied chunks. Do not invent evidence.')}
                    }
                }
            }
            catch {
                $lastError=Protect-Secret $_.Exception.Message $token
                if ($_.Exception.InnerException) { $lastError += ' | '+(Protect-Secret $_.Exception.InnerException.Message $token) }
                $trace.transport_error=$lastError
                $fatal=$lastError
            }
            finally {
                if ($response) { $response.Dispose() }
                $callClock.Stop()
                $trace.latency_s=[Math]::Round($callClock.Elapsed.TotalSeconds,3)
                $traces += $trace
            }
            if ($finding -or $fatal) { break }
            Write-Host ('  Validation repair: '+$lastError)
        }
        if ($null -eq $finding) { $finding=New-UnresolvedFinding $request.category $lastError }
        $findings += $finding
        Write-Host ('  status='+$finding.status+'; company rule='+$finding.policy_status)
    }
}
catch { $fatal=Protect-Secret $_.Exception.Message $token }
finally {
    if ($client) { $client.Dispose() }
    if ($handler) { $handler.Dispose() }
    $clock.Stop()
    if ($inputData) {
        foreach ($request in $inputData.requests) {
            if (@($findings | Where-Object { $_.category -eq $request.category }).Count -eq 0) {
                $findings += (New-UnresolvedFinding $request.category ('Not completed: '+$fatal))
            }
        }
    }
    $decision=Get-ReviewDecision @($findings)
    $report=[ordered]@{schema_version='0.1';version='V1';contract_id=$inputData.contract_id;source_pdf=$inputData.source_pdf;document_sha256=$inputData.document_sha256;policy_version=$inputData.policy.version;findings=@($findings);review_status=$decision.review_status;recommendation=$decision.recommendation;latency_s=[Math]::Round($clock.Elapsed.TotalSeconds,3);model_calls=$traces.Count;model_cost_usd=0.0;limitations=@('Reserved contract; inference configuration was frozen before evaluation.','Literal citation checks do not establish semantic correctness.','Company rules are fictional preferences.','Missing or unresolved evidence requires human review.')}
    $run=[ordered]@{run_type='live_V1_reserved_evaluation';timestamp_utc=[DateTime]::UtcNow.ToString('o');model=$model;prompt_version=$inputData.prompt_version;input_sha256=(Get-FileHash -LiteralPath $inputPath -Algorithm SHA256).Hash.ToLower();timing_scope='Model requests and validation only. Manual token entry is excluded; parsing and retrieval were precomputed. Not directly comparable to end-to-end B0 latency.';report=$report;calls=@($traces);error=$fatal;quality_evaluated=$false}
    [IO.Directory]::CreateDirectory((Split-Path $resultPath -Parent)) | Out-Null
    $safeJson=Protect-Secret ($run | ConvertTo-Json -Depth 30) $token
    [IO.File]::WriteAllText($resultPath,$safeJson,(New-Object Text.UTF8Encoding($false)))
    Write-Host ''
    Write-Host ('Recommendation: '+$decision.recommendation)
    Write-Host ('Model requests logged: '+$traces.Count)
    if ($fatal) { Write-Host ('Request error: '+$fatal) }
    Write-Host ('Saved: '+$resultPath)
    if (-not $BatchMode) { Write-Host 'Disconnect the university VPN and attach results/v1-result.json in Codex.' }
    $token=''
}
if ($fatal) { exit 1 }
exit 0
