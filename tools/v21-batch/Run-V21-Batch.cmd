@echo off
setlocal
title Contract Review Assistant - V2.1 Batch
if not exist "%~dp0Run-Batch.ps1" goto missing
if not exist "%~dp0Run-V2.ps1" goto missing
if not exist "%~dp0V2-Core.ps1" goto missing
if not exist "%~dp0batch-manifest.json" goto missing
if not exist "%~dp0inputs" goto missing
if not exist "%~dp0Test-V2.ps1" goto missing
if not exist "%~dp0company-rules.json" goto missing
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-Batch.ps1"
set "BATCH_EXIT=%ERRORLEVEL%"
goto done
:missing
echo Required files are missing. Extract the complete ZIP into one folder.
echo Run Run-V21-Batch.cmd inside that extracted folder.
set "BATCH_EXIT=1"
:done
echo.
echo Press any key to close this window.
pause >nul
exit /b %BATCH_EXIT%
