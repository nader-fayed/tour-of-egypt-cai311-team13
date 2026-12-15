@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Tour of Egypt (C-AI 311 Project 07 - Team 13)

set "NO_PAUSE=0"
if /I "%~1"=="--no-pause" set "NO_PAUSE=1"

echo ============================================================
echo   Tour of Egypt - C-AI 311 Project 07 (Team 13, EUI)
echo ============================================================
echo.

if not exist "%~dp0backend\.venv\Scripts\uvicorn.exe" (
    echo [Setup] Creating backend virtual environment and installing Python packages...
    where python >nul 2>nul
    if errorlevel 1 (
        echo [Error] Python 3.11+ was not found on PATH. Install Python and try again.
        set "EXIT_CODE=1"
        goto :done
    )
    python -m venv "%~dp0backend\.venv"
    if errorlevel 1 (
        echo [Error] Failed to create backend\.venv.
        set "EXIT_CODE=%ERRORLEVEL%"
        goto :done
    )
    "%~dp0backend\.venv\Scripts\python.exe" -m pip install -r "%~dp0backend\requirements.txt"
    if errorlevel 1 (
        echo [Error] Failed to install backend Python dependencies.
        set "EXIT_CODE=%ERRORLEVEL%"
        goto :done
    )
)

if not exist "%~dp0frontend\node_modules\vite\bin\vite.js" (
    echo [Setup] Installing frontend Node dependencies...
    where npm >nul 2>nul
    if errorlevel 1 (
        echo [Error] Node.js / npm was not found on PATH. Install Node.js 20+ and try again.
        set "EXIT_CODE=1"
        goto :done
    )
    call npm --prefix "%~dp0frontend" install
    if errorlevel 1 (
        echo [Error] Failed to install frontend dependencies.
        set "EXIT_CODE=%ERRORLEVEL%"
        goto :done
    )
)

where powershell >nul 2>nul
if errorlevel 1 (
    echo [Error] Windows PowerShell was not found on PATH.
    set "EXIT_CODE=1"
    goto :done
)

echo [Launch] Starting FastAPI backend (port 8000) and Vite frontend (port 5173)...
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-project.ps1"
set "EXIT_CODE=%ERRORLEVEL%"

:done
if not "%EXIT_CODE%"=="0" (
    echo.
    echo [Stopped] Tour of Egypt exited with code %EXIT_CODE%.
    if "%NO_PAUSE%"=="0" pause
)
endlocal & exit /b %EXIT_CODE%
