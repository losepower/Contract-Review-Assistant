@echo off
setlocal
title Contract Review Assistant - V1 Pilot
if not exist "%~dp0Run-V1.ps1" goto missing
if not exist "%~dp0V1-Core.ps1" goto missing
if not exist "%~dp0requests.json" goto missing
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-V1.ps1"
set "RUN_EXIT=%ERRORLEVEL%"
goto done
:missing
echo Required companion files are missing.
echo Extract the complete ZIP and run Run-V1.cmd inside that folder.
set "RUN_EXIT=1"
:done
echo.
echo Press any key to close this window.
pause >nul
exit /b %RUN_EXIT%
