param([switch]$SelfTest)
$ErrorActionPreference='Stop';$root=$PSScriptRoot
$manifestPath=Join-Path $root 'evaluation-manifest.json'
$manifest=[IO.File]::ReadAllText($manifestPath,[Text.Encoding]::UTF8) | ConvertFrom-Json
if($manifest.version -ne 'reserved-evaluation-v1'){throw 'Wrong reserved evaluation package.'}
if((Get-FileHash -LiteralPath (Join-Path $root 'evaluation-freeze.json') -Algorithm SHA256).Hash -ne $manifest.freeze_sha256){throw 'Evaluation freeze checksum mismatch.'}
foreach($stage in @('V1','V21')){
 if((Get-FileHash -LiteralPath (Join-Path $root ($stage+'\batch-manifest.json')) -Algorithm SHA256).Hash -ne $manifest.stage_manifest_sha256.$stage){throw 'Stage manifest mismatch.'}
}
foreach($entry in $manifest.wrapper_sha256.PSObject.Properties){
 if((Get-FileHash -LiteralPath (Join-Path $root $entry.Name) -Algorithm SHA256).Hash -ne $entry.Value){throw ('Wrapper checksum mismatch: '+$entry.Name)}
}
$powershell=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
if($SelfTest){
 foreach($stage in @('V1','V21')){& $powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root ($stage+'\Run-Batch.ps1')) -SelfTest;if($LASTEXITCODE -ne 0){throw 'A reserved-stage self test failed.'}}
 Write-Output 'RESERVED_KIT_SELF_TEST_PASSED: frozen configuration, forty input checksums, original cores and wrappers. No model calls.'
 exit 0
}
$token='';$oldToken=[Environment]::GetEnvironmentVariable('COURSE_LLM_API_KEY','Process');$oldModel=[Environment]::GetEnvironmentVariable('COURSE_LLM_MODEL','Process');$fatal='';$stages=@()
$results=Join-Path $root 'results';[IO.Directory]::CreateDirectory($results) | Out-Null
try{
 Write-Host 'Contract Review Assistant - Final Reserved Evaluation'
 Write-Host 'V1 and V2.1, twenty reserved contracts each. This can take several minutes. Keep the university VPN connected.'
 $settings=@{}
 foreach($path in @((Join-Path $root '.env'),(Join-Path $root '..\..\work\contract-review-assistant\.env'))){
  if([IO.File]::Exists($path)){
   foreach($line in [IO.File]::ReadAllLines($path)){if($line -match '^\s*([A-Z][A-Z0-9_]*)\s*=(.*)$'){$settings[$matches[1]]=$matches[2].Trim().Trim('"').Trim("'")}}
   if($settings.COURSE_LLM_API_KEY){break}
  }
 }
 if($settings.COURSE_LLM_BASE_URL -and $settings.COURSE_LLM_BASE_URL.TrimEnd('/') -ne 'http://10.32.2.11:35000/v1'){throw 'Configuration points to another endpoint; credentials were not sent.'}
 $token=$oldToken;if(-not $token){$token=$settings.COURSE_LLM_API_KEY}
 if([string]::IsNullOrWhiteSpace($token)){
  $secure=Read-Host 'Paste the MODEL API token once (hidden)' -AsSecureString;$ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  try{$token=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)}finally{[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)}
 }
 $token=$token.Trim();if(-not $token){throw 'No model token supplied.'}
 [Environment]::SetEnvironmentVariable('COURSE_LLM_API_KEY',$token,'Process');[Environment]::SetEnvironmentVariable('COURSE_LLM_MODEL',$manifest.model,'Process')
 foreach($stage in @('V1','V21')){
  Write-Host ('Starting reserved stage: '+$stage)
  & $powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root ($stage+'\Run-Batch.ps1'))
  $exit=$LASTEXITCODE;$stages += [ordered]@{stage=$stage;exit_code=$exit}
  if($exit -ne 0){$fatal='A stage stopped. Partial results are saved; rerun the same folder to resume.';break}
 }
}catch{$fatal=$_.Exception.Message}
finally{
 [Environment]::SetEnvironmentVariable('COURSE_LLM_API_KEY',$oldToken,'Process');[Environment]::SetEnvironmentVariable('COURSE_LLM_MODEL',$oldModel,'Process')
 if($token){$fatal=$fatal.Replace($token,'[REDACTED]')}
 foreach($item in @(@{stage='V1';file='reserved-v1-results.zip'},@{stage='V21';file='reserved-v21-results.zip'})){
  $source=Join-Path $root ($item.stage+'\'+$item.file)
  if([IO.File]::Exists($source)){[IO.File]::Copy($source,(Join-Path $results $item.file),$true)}
 }
 $summary=[ordered]@{run_type='reserved_evaluation';timestamp_utc=[DateTime]::UtcNow.ToString('o');manifest_sha256=(Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLower();freeze_sha256=$manifest.freeze_sha256;stages=@($stages);error=$fatal;quality_evaluated=$false}
 $text=$summary | ConvertTo-Json -Depth 10;if($token){$text=$text.Replace($token,'[REDACTED]')}
 [IO.File]::WriteAllText((Join-Path $results 'reserved-summary.json'),$text,(New-Object Text.UTF8Encoding($false)))
 Add-Type -AssemblyName System.IO.Compression.FileSystem
 $archive=[IO.Path]::GetFullPath((Join-Path $root 'reserved-results.zip'))
 if(-not $archive.StartsWith([IO.Path]::GetFullPath($root)+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)){throw 'Unexpected archive location.'}
 if([IO.File]::Exists($archive)){[IO.File]::Delete($archive)}
 [IO.Compression.ZipFile]::CreateFromDirectory($results,$archive)
 if($fatal){Write-Host ('Stopped: '+$fatal)}
 Write-Host ('Saved: '+$archive)
 Write-Host 'Disconnect the university VPN and attach reserved-results.zip in Codex.'
 $token=''
}
if($fatal){exit 1};exit 0
