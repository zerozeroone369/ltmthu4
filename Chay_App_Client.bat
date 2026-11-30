@echo off
title Khoi dong App MXH Sinh Vien (Desktop Client)
cd /d "%~dp0"
echo ========================================================
echo   DANG KET NOI APP DESKTOP VOI CLOUD RENDER
echo   Server URL: https://ltmthu4.onrender.com
echo ========================================================
if exist ".venv\Scripts\python.exe" (
    start "" ".venv\Scripts\python.exe" client_app.py
) else (
    start "" python client_app.py
)
exit
