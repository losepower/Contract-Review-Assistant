@echo off
setlocal
title Contract Review Assistant - Offline Reproduction
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\Run-Reproduce.ps1"
set "REPRO_EXIT=%ERRORLEVEL%"
echo.
echo Press any key to close this window.
pause >nul
exit /b %REPRO_EXIT%
