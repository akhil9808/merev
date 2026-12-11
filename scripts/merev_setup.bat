@echo off
setlocal
title MEREV OS — Setup and Launcher
cd /d "%~dp0\.."

echo ============================================================
echo           MEREV OS — PRIVATE BETA 0.1 LAUNCHER
echo      Your intelligence. Your machine. Your future.
echo ============================================================
echo.

:: Check if Python is installed
where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python 3.11+ is not found in your PATH.
    echo Please install Python and try again.
    pause
    exit /b 1
)

:: Run launcher in background or launch interactive mode
if "%1"=="--setup" (
    echo Running full PowerShell setup...
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_merev_beta.ps1"
    pause
    exit /b %ERRORLEVEL%
)

if "%1"=="--status" (
    python scripts\merev_launcher.pyw --status
    exit /b 0
)

if "%1"=="--stop" (
    python scripts\merev_launcher.pyw --stop
    exit /b 0
)

echo Starting MEREV OS...
start "" pythonw scripts\merev_launcher.pyw
echo MEREV launcher has started in the background.
echo Check your Windows System Tray or browser at http://127.0.0.1:3000
timeout /t 3 >nul
exit /b 0
