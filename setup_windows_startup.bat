@echo off
title Setup 24x7 Windows Auto-Startup
echo =================================================================
echo   Configuring Quantum Algo Bot for 24x7 Windows Background Auto-Start...
echo =================================================================

set APP_DIR=%~dp0
set VBS_SCRIPT=%APP_DIR%run_background.vbs

:: 1. Create silent background launcher VBScript
echo Set WshShell = CreateObject("WScript.Shell") > "%VBS_SCRIPT%"
echo WshShell.CurrentDirectory = "%APP_DIR%" >> "%VBS_SCRIPT%"
echo WshShell.Run "python main.py", 0, False >> "%VBS_SCRIPT%"

:: 2. Register in Windows Task Scheduler for 24x7 Auto-Start on System Boot
schtasks /create /tn "QuantumCryptoBot24x7" /tr "wscript.exe \"%VBS_SCRIPT%\"" /sc onstart /ru "%USERNAME%" /f >nul 2>&1
if %errorlevel% neq 0 (
    schtasks /create /tn "QuantumCryptoBot24x7" /tr "wscript.exe \"%VBS_SCRIPT%\"" /sc onlogon /f >nul 2>&1
)

:: 3. Launch background service right now
start "" wscript.exe "%VBS_SCRIPT%"

echo.
echo =================================================================
echo   [SUCCESS] Bot is now configured for 24x7 Auto-Start on Windows!
echo   Dashboard URL: http://localhost:5000
echo =================================================================
pause
