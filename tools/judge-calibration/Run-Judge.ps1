param([switch]$SelfTest)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$manifestPath=Join-Path $root 'manifest.json'
$manifest=[IO.File]::ReadAllText($manifestPath,[Text.Encoding]::UTF8) | ConvertFrom-Json
foreach ($name in @('requests.json','references.json','Run-Judge.ps1','Judge-Core.ps1')) {
 if ((Get-FileHash -LiteralPath (Join-Path $root $name) -Algorithm SHA256).Hash -ne $manifest.hashes.$name) {throw ('File checksum mismatch: '+$name)}
}
. (Join-Path $root 'Judge-Core.ps1')
$requests=[IO.File]::ReadAllText((Join-Path $root 'requests.json'),[Text.Encoding]::UTF8) | ConvertFrom-Json
$references=[IO.File]::ReadAllText((Join-Path $root 'references.json'),[Text.Encoding]::UTF8) | ConvertFrom-Json
if ($manifest.version -ne 'synthetic-judge-v1' -or $requests.Count -ne 30 -or $references.Count -ne 30) {throw 'Unexpected judge calibration inputs.'}
if ($SelfTest) {
 if ((Convert-JudgeReply '{"verdict":"PASS","reason":"Supported synthetic fixture."}').verdict -ne 'PASS') {throw 'Reply parser failed.'}
 foreach ($bad in @('{"verdict":"MAYBE","reason":"x"}','{"verdict":"PASS","reason":""}','[{"verdict":"PASS","reason":"x"}]','{"verdict":"PASS","reason":"x","score":1}')) {
  $rejected=$false;try{Convert-JudgeReply $bad | Out-Null}catch{$rejected=$true};if(-not $rejected){throw 'Invalid reply accepted.'}
 }
 $r=@([pscustomobject]@{case_id='a';expected_verdict='PASS'},[pscustomobject]@{case_id='b';expected_verdict='FAIL'})
 $good=@([pscustomobject]@{case_id='a';verdict='PASS';error=''},[pscustomobject]@{case_id='b';verdict='FAIL';error=''})
 $m=Get-JudgeMetrics $r $good;if($m.accuracy_all_cases -ne 1 -or $m.kappa_all_cases_invalid_as_third_label -ne 1){throw 'Metrics failed.'}
 $m=Get-JudgeMetrics $r @();if($m.correct -ne 0 -or $m.invalid_or_missing -ne 2){throw 'Failures left the denominator.'}
 $constant=@([pscustomobject]@{case_id='a';expected_verdict='PASS'},[pscustomobject]@{case_id='b';expected_verdict='PASS'})
 $constantPred=@([pscustomobject]@{case_id='a';verdict='PASS';error=''},[pscustomobject]@{case_id='b';verdict='PASS';error=''})
 $m=Get-JudgeMetrics $constant $constantPred;if($null -ne $m.kappa_all_cases_invalid_as_third_label){throw 'Constant-label kappa should be undefined.'}
 Write-Output 'JUDGE_SELF_TEST_PASSED: manifest, thirty cases, schema rejections, metrics and missing-verdict denominator. No model calls.'
 exit 0
}
function Safe-Text {param([string]$Text) if($script:token){return $Text.Replace($script:token,'[REDACTED]')};return $Text}
$resultPath=Join-Path $root 'results\judge-result.json'
$manifestHash=(Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLower()
$records=@();$previousInvocations=@()
if ([IO.File]::Exists($resultPath)) {
 $old=[IO.File]::ReadAllText($resultPath,[Text.Encoding]::UTF8) | ConvertFrom-Json
 if ($old.manifest_sha256 -ne $manifestHash -or $old.model -ne $manifest.model) {throw 'Existing results belong to different inputs/model. Use a separate extracted folder.'}
 $records=@($old.records);$previousInvocations=@($old.invocations)
}
$script:token='';$fatal='';$client=$null;$handler=$null;$newCalls=0;$reused=0
$clock=New-Object Diagnostics.Stopwatch
$invocationStarted=[DateTime]::UtcNow.ToString('o')
function Save-Result {
 $run=[ordered]@{run_type='synthetic_judge_calibration';model=$manifest.model;prompt_version=$manifest.prompt_version;manifest_sha256=$manifestHash;
  labels_origin='controlled_synthetic_fixture_not_human';records=@($records);metrics=(Get-JudgeMetrics $references @($records));
  model_call_fee_usd=0.0;cost_basis='Course API provided free; hardware and human time excluded.';
  invocations=@($previousInvocations)+@([ordered]@{started_at_utc=$invocationStarted;new_calls=$newCalls;reused=$reused;wall_time_excluding_token_s=[Math]::Round($clock.Elapsed.TotalSeconds,3);error=$fatal});
  independent_human_labels=$false;limitations=@('Synthetic faithfulness calibration only; not real-contract legal accuracy.','The judge is the same Qwen model family used by the system; self-preference and shared-error risks remain. A different judge model is recommended by the teacher.','No agreement between two human reviewers is claimed.','Input labels are kept outside model prompts.');error=$fatal}
 [IO.Directory]::CreateDirectory((Split-Path $resultPath -Parent)) | Out-Null
 [IO.File]::WriteAllText($resultPath,(Safe-Text ($run | ConvertTo-Json -Depth 30)),(New-Object Text.UTF8Encoding($false)))
}
try {
 Write-Host 'Contract Review Assistant - Synthetic Judge Calibration'
 Write-Host 'Thirty automatic checks. Keep the university VPN connected.'
 $baseUrl='http://10.32.2.11:35000/v1'
 $settings=@{}
 foreach($path in @((Join-Path $root '.env'),(Join-Path $root '..\..\work\contract-review-assistant\.env'))){
  if([IO.File]::Exists($path)){
   foreach($line in [IO.File]::ReadAllLines($path)){if($line -match '^\s*([A-Z][A-Z0-9_]*)\s*=(.*)$'){$settings[$matches[1]]=$matches[2].Trim().Trim('"').Trim("'")}}
   if($settings.COURSE_LLM_API_KEY){break}
  }
 }
 if($settings.COURSE_LLM_BASE_URL -and $settings.COURSE_LLM_BASE_URL.TrimEnd('/') -ne $baseUrl){throw 'Configuration points to a different endpoint; credentials were not sent.'}
 $script:token=[Environment]::GetEnvironmentVariable('COURSE_LLM_API_KEY','Process')
 if(-not $script:token){$script:token=$settings.COURSE_LLM_API_KEY}
 if([string]::IsNullOrWhiteSpace($script:token)){
  $secure=Read-Host 'Paste the MODEL API token (input hidden)' -AsSecureString
  $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  try{$script:token=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)}finally{[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)}
 }
 $script:token=$script:token.Trim();if(-not $script:token){throw 'No model API token supplied.'}
 Add-Type -AssemblyName System.Net.Http
 $handler=New-Object System.Net.Http.HttpClientHandler;$handler.UseProxy=$false;$handler.AllowAutoRedirect=$false
 $client=New-Object System.Net.Http.HttpClient($handler);$client.Timeout=[TimeSpan]::FromSeconds(120)
 $client.DefaultRequestHeaders.Authorization=New-Object System.Net.Http.Headers.AuthenticationHeaderValue('Bearer',$script:token)
 $clock.Start();$position=0
 foreach($request in $requests){
  $position++;$existing=@($records | Where-Object {$_.case_id -ceq $request.case_id -and -not $_.error -and @('PASS','FAIL') -ccontains $_.verdict})
  if($existing.Count -eq 1){$reused++;Write-Host ('['+$position+'/30] Reusing '+$request.case_id);continue}
  Write-Host ('['+$position+'/30] Judging '+$request.case_id)
  $records=@($records | Where-Object {$_.case_id -cne $request.case_id})
  $messages=@($request.messages);$calls=@();$verdict=$null;$reason='';$lastError='No valid verdict.'
  for($attempt=1;$attempt -le 2;$attempt++){
   $payload=[ordered]@{model=$manifest.model;messages=@($messages);temperature=0.0;max_tokens=512;chat_template_kwargs=@{enable_thinking=$false}}
   $trace=[ordered]@{case_id=$request.case_id;attempt=$attempt;request=$payload;http_status=$null;response_body='';validation_error='';transport_error='';latency_s=$null}
   $timer=[Diagnostics.Stopwatch]::StartNew();$response=$null
   try{
    $content=New-Object System.Net.Http.StringContent(($payload | ConvertTo-Json -Depth 20 -Compress),[Text.Encoding]::UTF8,'application/json')
    try{$response=$client.PostAsync($baseUrl+'/chat/completions',$content).GetAwaiter().GetResult()}finally{$content.Dispose()}
    $trace.http_status=[int]$response.StatusCode;$raw=$response.Content.ReadAsStringAsync().GetAwaiter().GetResult();$trace.response_body=Safe-Text $raw
    if(-not $response.IsSuccessStatusCode){throw ('HTTP '+[int]$response.StatusCode+': '+$raw.Substring(0,[Math]::Min(600,$raw.Length)))}
    $envelope=$raw | ConvertFrom-Json;$answer=[string]$envelope.choices[0].message.content
    try{$parsed=Convert-JudgeReply $answer;$verdict=$parsed.verdict;$reason=$parsed.reason;$lastError=''}
    catch{
     $lastError=Safe-Text $_.Exception.Message;$trace.validation_error=$lastError
     if($attempt -eq 1){$messages += [pscustomobject]@{role='assistant';content=$answer};$messages += [pscustomobject]@{role='user';content=('Invalid output schema: '+$lastError+' Return only verdict and reason in a JSON object. Reassess the same evidence; no additional reference answer is supplied.')}}
    }
   }catch{$lastError=Safe-Text $_.Exception.Message;$trace.transport_error=$lastError;$fatal=$lastError}
   finally{if($response){$response.Dispose()};$timer.Stop();$trace.latency_s=[Math]::Round($timer.Elapsed.TotalSeconds,3);$calls += $trace;$newCalls++}
   if($verdict -or $fatal){break}
  }
  $records += [ordered]@{case_id=$request.case_id;verdict=$verdict;reason=$reason;error=$lastError;calls=@($calls)}
  Save-Result
  if($fatal){break}
 }
}catch{$fatal=Safe-Text $_.Exception.Message}
finally{
 if($client){$client.Dispose()};if($handler){$handler.Dispose()};$clock.Stop();Save-Result
 $metrics=Get-JudgeMetrics $references @($records)
 Write-Host ('Valid judge verdicts: '+$metrics.valid_verdicts+'/30')
 if($fatal){Write-Host ('Stopped: '+$fatal)}
 Write-Host ('Saved: '+$resultPath)
 Write-Host 'Disconnect the university VPN and attach results\judge-result.json in Codex.'
 $script:token=''
}
if($fatal){exit 1};exit 0
