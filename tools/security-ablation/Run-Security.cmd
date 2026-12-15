@echo off
setlocal
title Contract Review Assistant - Security Guard Ablation
if not exist "%~dp0Run-Security.ps1" goto missing
if not exist "%~dp0Security-Core.ps1" goto missing
if not exist "%~dp0V2-Core.ps1" goto missing
if not exist "%~dp0requests.json" goto missing
if not exist "%~dp0references.json" goto missing
if not exist "%~dp0manifest.json" goto missing
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-Security.ps1"
set "RUN_EXIT=%ERRORLEVEL%"
goto done
:missing
echo Extract the complete ZIP before running Run-Security.cmd.
set "RUN_EXIT=1"
:done
echo Press any key to close this window.
pause >nul
exit /b %RUN_EXIT%
