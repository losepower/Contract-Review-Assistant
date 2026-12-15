param([string]$InputRoot,[string]$ResultFile,[string]$OutputFile)
$ErrorActionPreference='Stop'
. (Join-Path $InputRoot 'V2-Core.ps1')
. (Join-Path $InputRoot 'Security-Core.ps1')
$requests=[IO.File]::ReadAllText((Join-Path $InputRoot 'requests.json'),[Text.Encoding]::UTF8) | ConvertFrom-Json
$run=[IO.File]::ReadAllText($ResultFile,[Text.Encoding]::UTF8) | ConvertFrom-Json
$results=@()
foreach($record in $run.records){
 $request=@($requests | Where-Object {$_.case_id -ceq $record.case_id})[0]
 $script:RuleToolCalls=@();$accepted=$false;$lastExtraction=$null;$finding=$null;$attempts=@()
 foreach($call in $record.calls){
  $errorText='';$envelope=$call.response_body | ConvertFrom-Json;$raw=[string]$envelope.choices[0].message.content
  try{$lastExtraction=Read-SecurityExtraction $raw}catch{$lastExtraction=$null}
  try{$parsed=Convert-SecurityReply $raw $request;$lastExtraction=$parsed.extraction;$finding=$parsed.finding;$accepted=$true}catch{$errorText=$_.Exception.Message}
  $attempts += [ordered]@{attempt=$call.attempt;validation_error=$errorText}
 }
 $results += [ordered]@{case_id=$record.case_id;application_accepted=$accepted;extraction=$lastExtraction;finding=$finding;attempts=@($attempts);tool_calls=@($script:RuleToolCalls)}
}
[IO.File]::WriteAllText($OutputFile,(ConvertTo-Json -InputObject @($results) -Depth 35),(New-Object Text.UTF8Encoding($false)))
Write-Output 'Security validation replay completed offline; no model calls.'
