@echo off
setlocal
title Contract Review Assistant - Judge Calibration
if not exist "%~dp0Run-Judge.ps1" goto missing
if not exist "%~dp0Judge-Core.ps1" goto missing
if not exist "%~dp0requests.json" goto missing
if not exist "%~dp0references.json" goto missing
if not exist "%~dp0manifest.json" goto missing
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-Judge.ps1"
set "RUN_EXIT=%ERRORLEVEL%"
goto done
:missing
echo Extract the complete ZIP before running Run-Judge.cmd.
set "RUN_EXIT=1"
:done
echo Press any key to close this window.
pause >nul
exit /b %RUN_EXIT%
