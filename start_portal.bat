@echo off
title Arya College Result Portal Server
cd /d "%~dp0"

if exist "%LOCALAPPDATA%\Python\bin\python.exe" (
    "%LOCALAPPDATA%\Python\bin\python.exe" server.py
) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
        py server.py
    ) else (
        python server.py
    )
)
pause
