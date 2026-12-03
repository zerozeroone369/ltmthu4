@echo off
title Khoi dong StudentLife Desktop Client (Standalone TCP)
cd /d "%~dp0"
echo ========================================================
echo   STUDENTLIFE DESKTOP CLIENT (STANDALONE TCP SOCKET)
echo   Mac dinh ket noi toi TCP Server: 127.0.0.1:9000
echo ========================================================
set "PY_BIN=python"
if exist ".venv\Scripts\python.exe" set "PY_BIN=.venv\Scripts\python.exe"

"%PY_BIN%" -c "import customtkinter" >nul 2>&1
if errorlevel 1 (
    echo Dang cai dat thu vien (requirements.txt)...
    "%PY_BIN%" -m pip install -r requirements.txt
)

start "" "%PY_BIN%" client_app.py
exit
