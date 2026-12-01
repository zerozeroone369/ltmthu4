@echo off
title Khoi dong App MXH Sinh Vien (Desktop Client)
cd /d "%~dp0"
echo ========================================================
echo   DANG KET NOI APP DESKTOP VOI CLOUD RENDER
echo   Server URL: https://ltmthu4.onrender.com
echo ========================================================
set "PY_BIN=python"
if exist ".venv\Scripts\python.exe" set "PY_BIN=.venv\Scripts\python.exe"

"%PY_BIN%" -c "import customtkinter" >nul 2>&1
if errorlevel 1 (
    echo Dang cai dat thu vien giao dien moi (requirements.txt)...
    "%PY_BIN%" -m pip install -r requirements.txt
)

start "" "%PY_BIN%" client_app.py
exit
