param([string]$EnvFile = "", [switch]$SelfTest, [string]$InputFile = "requests.json", [string]$OutputFile = "results\v22-live-result.json", [switch]$BatchMode)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'V22-Core.ps1')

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
    & (Join-Path $PSScriptRoot 'Measure-NoticeReview.ps1')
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
    Write-Host 'Contract Review Assistant - V2.2 Event Evidence Review'
    Write-Host 'Keep the university VPN connected. Codex does not need to stay online.'
    Write-Host 'This run reviews three categories from one prepared contract.'
    Write-Host ''
    $inputData=[IO.File]::ReadAllText($inputPath,[Text.Encoding]::UTF8) | ConvertFrom-Json
    if ($inputData.split -notin @('evaluation_reserved','development_pilot','optional_event_review') -or @($inputData.requests).Count -ne 3) { throw 'Expected a prepared three-category V2.1-compatible input.' }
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
    $report=[ordered]@{schema_version='0.2';version='V2';contract_id=$inputData.contract_id;source_pdf=$inputData.source_pdf;document_sha256=$inputData.document_sha256;policy_version=$inputData.policy.version;findings=@($findings);review_status=$decision.review_status;recommendation=$decision.recommendation;latency_s=[Math]::Round($clock.Elapsed.TotalSeconds,3);model_calls=$traces.Count;model_cost_usd=0.0;limitations=@('V2.2 event-evidence review.','Literal citations and bounded consistency guards do not establish complete semantic correctness.','Company rules are fictional preferences.','Missing or unresolved evidence requires human review.')}
    $run=[ordered]@{run_type='live_V22_event_evidence_review';timestamp_utc=[DateTime]::UtcNow.ToString('o');model=$model;prompt_version=$inputData.prompt_version;input_sha256=(Get-FileHash -LiteralPath $inputPath -Algorithm SHA256).Hash.ToLower();timing_scope='Model requests and validation only. Manual token entry is excluded; parsing and retrieval were precomputed. Not directly comparable to end-to-end B0 latency.';report=$report;calls=@($traces);tools=@($inputData.preparation_tool_calls)+@($script:RuleToolCalls);policy_engine_version='2.2';error=$fatal;quality_evaluated=$false}
    [IO.Directory]::CreateDirectory((Split-Path $resultPath -Parent)) | Out-Null
    $safeJson=Protect-Secret ($run | ConvertTo-Json -Depth 30) $token
    [IO.File]::WriteAllText($resultPath,$safeJson,(New-Object Text.UTF8Encoding($false)))
    Write-Host ''
    Write-Host ('Recommendation: '+$decision.recommendation)
    Write-Host ('Model requests logged: '+$traces.Count)
    if ($fatal) { Write-Host ('Request error: '+$fatal) }
    Write-Host ('Saved: '+$resultPath)
    if (-not $BatchMode) { Write-Host 'Keep V2.2 results separate from the frozen benchmark.' }
    $token=''
}
if ($fatal) { exit 1 }
exit 0
