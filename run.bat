@echo off
chcp 65001 >nul
cd /d "%~dp0backend"
call .venv\Scripts\activate.bat
start "" http://127.0.0.1:8000
uvicorn app.main:app --reload --no-access-log
pause
