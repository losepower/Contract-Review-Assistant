$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$candidates=@()
$local=Join-Path $root '.venv\Scripts\python.exe';if(Test-Path -LiteralPath $local){$candidates+=@{exe=$local;prefix=@()}}
$py=Get-Command py.exe -ErrorAction SilentlyContinue;if($py){$candidates+=@{exe=$py.Source;prefix=@('-3.12')}}
$python=Get-Command python.exe -ErrorAction SilentlyContinue;if($python){$candidates+=@{exe=$python.Source;prefix=@()}}
try{foreach($p in @(Get-AppxPackage -Name '*CodexPrimaryRuntime*' -ErrorAction SilentlyContinue | Sort-Object Version -Descending)){$candidate=Join-Path $p.InstallLocation 'dependencies\python\python.exe';if(Test-Path -LiteralPath $candidate){$candidates+=@{exe=$candidate;prefix=@()}}}}catch{}
try{foreach($p in @(Get-ChildItem -LiteralPath 'C:\Program Files\WindowsApps' -Directory -Filter 'OpenAI.CodexPrimaryRuntime*' -ErrorAction SilentlyContinue | Sort-Object Name -Descending)){$candidate=Join-Path $p.FullName 'dependencies\python\python.exe';if(Test-Path -LiteralPath $candidate){$candidates+=@{exe=$candidate;prefix=@()}}}}catch{}
$chosen=$null
foreach($item in $candidates){
 try{$probe=& $item.exe @($item.prefix) -I -c 'import sys;print(sys.version_info[:2]==(3,12) and sys.maxsize>2**32)' 2>$null;if($LASTEXITCODE -eq 0 -and $probe -eq 'True'){$chosen=$item;break}}catch{}
}
if(-not $chosen){Write-Host 'Windows 64-bit Python 3.12 is required. Install it, or follow README.md for a normal dependency installation.';exit 1}
Write-Host 'Offline reproduction: no VPN, API token or fresh model requests.'
& $chosen.exe @($chosen.prefix) -IB (Join-Path $root 'scripts\offline_eval.py') reproduce
exit $LASTEXITCODE
