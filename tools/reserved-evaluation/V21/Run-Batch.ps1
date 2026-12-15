param([switch]$SelfTest)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$manifestPath=Join-Path $root 'batch-manifest.json'
$manifest=[IO.File]::ReadAllText($manifestPath,[Text.Encoding]::UTF8) | ConvertFrom-Json

function Test-CompletedRun {
    param($Run,$Entry)
    if (-not $Run -or $Run.report.version -ne 'V2' -or $Run.error -or $Run.model -ne $manifest.model) { return $false }
    if ($Run.prompt_version -ne $manifest.prompt_version -or $Run.input_sha256 -ne $Entry.input_sha256) { return $false }
    if ($Run.report.contract_id -ne $Entry.contract_id -or $Run.report.document_sha256 -ne $Entry.document_sha256) { return $false }
    if (@($Run.report.findings).Count -ne 3 -or @($Run.calls).Count -lt 3) { return $false }
    if ((@($Run.report.findings | ForEach-Object { $_.category }) -join '|') -ne (@($manifest.categories) -join '|')) { return $false }
    if (@($Run.report.findings | Where-Object { $_.status -notin @('present','not_found','ambiguous','parse_error') }).Count) { return $false }
    return $true
}

function Read-Run {
    param([string]$Path)
    if (-not [IO.File]::Exists($Path)) { return $null }
    try { return ([IO.File]::ReadAllText($Path,[Text.Encoding]::UTF8) | ConvertFrom-Json) }
    catch { return $null }
}

function Test-BatchFiles {
    if (@($manifest.contracts).Count -ne 20 -or $manifest.case_count -ne 60) { throw 'Unexpected batch size.' }
    foreach ($entry in $manifest.contracts) {
        if ($entry.contract_id -notmatch '^[a-f0-9]{12}$') { throw 'Invalid contract ID.' }
        $path=Join-Path $root $entry.input_file
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $entry.input_sha256) { throw ('Input checksum mismatch: '+$entry.contract_id) }
    }
    foreach ($name in @('Run-V2.ps1','V2-Core.ps1','Test-V2.ps1','company-rules.json')) {
        if ((Get-FileHash -LiteralPath (Join-Path $root $name) -Algorithm SHA256).Hash -ne $manifest.code_sha256.$name) { throw ('Runner version mismatch: '+$name) }
    }
}

if ($manifest.version -ne 'V2' -or $manifest.prompt_version -ne 'v2.1') { throw 'Wrong V2.1 manifest.' }
Test-BatchFiles
if ($SelfTest) {
    & (Join-Path $root 'Test-V2.ps1')
    $entry=$manifest.contracts[0]
    $mock=[pscustomobject]@{error='';model=$manifest.model;prompt_version=$manifest.prompt_version;input_sha256=$entry.input_sha256;report=[pscustomobject]@{version=$manifest.version;contract_id=$entry.contract_id;document_sha256=$entry.document_sha256;findings=@($manifest.categories | ForEach-Object {[pscustomobject]@{category=$_;status='parse_error'}})};calls=@(1,2,3)}
    if(-not (Test-CompletedRun $mock $entry)){throw 'A completed bounded failure would be rerun and cherry-picked.'}
    $mock.error='HTTP failure';if(Test-CompletedRun $mock $entry){throw 'A transport-incomplete review was cached as final.'}
    Write-Output 'RESERVED_STAGE_FILES_VERIFIED: twenty inputs, frozen core, first completed bounded reviews and transport-only resume; no model calls.'
    exit 0
}

$results=Join-Path $root 'results'
$contractsFolder=Join-Path $results 'contracts'
[IO.Directory]::CreateDirectory($contractsFolder) | Out-Null

$token=''
$oldToken=[Environment]::GetEnvironmentVariable('COURSE_LLM_API_KEY','Process')
$oldModel=[Environment]::GetEnvironmentVariable('COURSE_LLM_MODEL','Process')
$token=$oldToken
$fatal=''
$reused=0
$newRuns=0
$newCalls=0
$clock=New-Object Diagnostics.Stopwatch
try {
    Write-Host 'Contract Review Assistant - V2.1 Reserved Evaluation Batch'
    Write-Host 'Twenty contracts, sixty category checks. Keep the university VPN connected.'
    Write-Host 'Twenty fresh reserved-contract reviews; only matching reserved results can resume.'
    $pending=@($manifest.contracts | Where-Object { -not (Test-CompletedRun (Read-Run (Join-Path $contractsFolder ($_.contract_id+'.json'))) $_) })
    Write-Host ('Contracts requiring a new run: '+$pending.Count)
    if ($pending.Count -gt 0) {
        foreach ($candidate in @((Join-Path $root '.env'),(Join-Path $root '..\..\work\contract-review-assistant\.env'))) {
            if ([IO.File]::Exists($candidate)) {
                $settings=@{}
                foreach ($line in [IO.File]::ReadAllLines($candidate)) {
                    if ($line -match '^\s*([A-Z][A-Z0-9_]*)\s*=(.*)$') { $settings[$matches[1]]=$matches[2].Trim().Trim('"').Trim("'") }
                }
                if ($settings.COURSE_LLM_BASE_URL -and $settings.COURSE_LLM_BASE_URL.TrimEnd('/') -ne 'http://10.32.2.11:35000/v1') { throw 'Configuration points to a different server; credentials were not sent.' }
                if ($settings.COURSE_LLM_API_KEY) { $token=$settings.COURSE_LLM_API_KEY; break }
            }
        }
        if (-not $token) {
            Write-Host 'Paste the MODEL API token once. Input is hidden.'
            $secure=Read-Host 'Model API token' -AsSecureString
            $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
            try { $token=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
            finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
        }
        $token=$token.Trim()
        if (-not $token) { throw 'No model API token supplied.' }
        # Process-local environment only. No credential argument or temporary credential file.
        [Environment]::SetEnvironmentVariable('COURSE_LLM_API_KEY',$token,'Process')
        [Environment]::SetEnvironmentVariable('COURSE_LLM_MODEL',$manifest.model,'Process')
    }
    $clock.Start()
    $position=0
    foreach ($entry in $manifest.contracts) {
        $position++
        $target=Join-Path $contractsFolder ($entry.contract_id+'.json')
        $existing=Read-Run $target
        if (Test-CompletedRun $existing $entry) {
            $reused++
            Write-Host ('['+$position+'/20] Reusing '+$entry.contract_id)
            continue
        }
        if($existing){
            $prior=Join-Path $results 'prior-attempts';[IO.Directory]::CreateDirectory($prior) | Out-Null
            [IO.File]::Copy($target,(Join-Path $prior ($entry.contract_id+'-'+[DateTime]::UtcNow.Ticks+'.json')),$false)
        }
        Write-Host ('['+$position+'/20] Running '+$entry.contract_id)
        $inputFile=Join-Path $root $entry.input_file
        $powershell=Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
        & $powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Run-V2.ps1') -InputFile $inputFile -OutputFile $target -BatchMode
        $newRuns++
        $produced=Read-Run $target
        if ($produced) { $newCalls += @($produced.calls).Count }
        if (-not $produced -or $produced.error) {
            $fatal=if ($produced) { [string]$produced.error } else { 'The child run did not save a readable result.' }
            break
        }
    }
}
catch { $fatal=$_.Exception.Message }
finally {
    $clock.Stop()
    [Environment]::SetEnvironmentVariable('COURSE_LLM_API_KEY',$oldToken,'Process')
    [Environment]::SetEnvironmentVariable('COURSE_LLM_MODEL',$oldModel,'Process')
    if ($token) { $fatal=$fatal.Replace($token,'[REDACTED]') }
    $completed=@()
    $failed=@()
    $missing=@()
    foreach ($entry in $manifest.contracts) {
        $r=Read-Run (Join-Path $contractsFolder ($entry.contract_id+'.json'))
        if (Test-CompletedRun $r $entry) { $completed += $entry.contract_id }
        elseif ($r) { $failed += $entry.contract_id }
        else { $missing += $entry.contract_id }
    }
    $summary=[ordered]@{run_type='V21_reserved_batch';timestamp_utc=[DateTime]::UtcNow.ToString('o');model=$manifest.model;prompt_version=$manifest.prompt_version;manifest_sha256=(Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLower();contracts_requested=20;category_cases_requested=60;contracts_with_completed_reviews=$completed;failed_contracts=$failed;not_yet_run=$missing;reused_contracts_this_invocation=$reused;new_contract_runs_this_invocation=$newRuns;new_model_calls_this_invocation=$newCalls;wall_time_excluding_token_entry_s=[Math]::Round($clock.Elapsed.TotalSeconds,3);error=$fatal;quality_evaluated=$false;notes=@('Reserved evaluation after configuration freeze; quality awaits source/response audit.','Literal citations and protocol validation do not establish semantic correctness.','Parsing and retrieval were precomputed. Timing is not directly comparable to B0 end-to-end latency.','Rerunning resumes completed matching bounded reviews, including parse_error failures; only transport-incomplete reviews are retried. Earlier partial attempts are retained.')}
    $json=$summary | ConvertTo-Json -Depth 12
    if ($token) { $json=$json.Replace($token,'[REDACTED]') }
    [IO.File]::WriteAllText((Join-Path $results 'batch-summary.json'),$json,(New-Object Text.UTF8Encoding($false)))
    $archive=[IO.Path]::GetFullPath((Join-Path $root 'reserved-v21-results.zip'))
    if (-not $archive.StartsWith([IO.Path]::GetFullPath($root)+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase)) { throw 'Unexpected archive destination.' }
    if ([IO.File]::Exists($archive)) { [IO.File]::Delete($archive) }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::CreateFromDirectory($results,$archive)
    Write-Host ''
    Write-Host ('Contracts with completed bounded reviews: '+$completed.Count+'/20')
    Write-Host ('Failed contracts: '+$failed.Count+'; not yet run: '+$missing.Count)
    if ($fatal) { Write-Host ('Stopped: '+$fatal) }
    Write-Host ('Saved: '+$archive)

    $token=''
}
if ($fatal) { exit 1 }
exit 0
