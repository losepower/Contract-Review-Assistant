@echo off
setlocal
title Contract Review Assistant - Final Reserved Evaluation
if not exist "%~dp0Run-Reserved.ps1" goto missing
if not exist "%~dp0evaluation-manifest.json" goto missing
if not exist "%~dp0V1\Run-Batch.ps1" goto missing
if not exist "%~dp0V21\Run-Batch.ps1" goto missing
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-Reserved.ps1"
set "RUN_EXIT=%ERRORLEVEL%"
goto done
:missing
echo Extract the whole ZIP before starting Run-Reserved.cmd.
set "RUN_EXIT=1"
:done
echo Press any key to close this window.
pause >nul
exit /b %RUN_EXIT%
