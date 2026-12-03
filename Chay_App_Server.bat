@echo off
title Khoi dong StudentLife Standalone TCP Server (Chap 04 - TCP)
cd /d "%~dp0"
echo ========================================================
echo   STUDENTLIFE STANDALONE TCP SERVER (SOCKET + THREAD)
echo   Dia chi mac dinh: 127.0.0.1:9000
echo ========================================================
set "PY_BIN=python"
if exist ".venv\Scripts\python.exe" set "PY_BIN=.venv\Scripts\python.exe"

"%PY_BIN%" -c "import customtkinter" >nul 2>&1
if errorlevel 1 (
    echo Dang cai dat thu vien (requirements.txt)...
    "%PY_BIN%" -m pip install -r requirements.txt
)

start "" "%PY_BIN%" server_app.py --autostart
exit
