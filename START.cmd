@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "DJANGO_SETTINGS_MODULE=reserve.settings"
set "RESERVE_DEMO=1"
set "RESERVE_PORT=8765"
set "PYTHON=runtime\python.exe"
if not exist "%PYTHON%" set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
"%PYTHON%" -B -X utf8 run.py --demo
if errorlevel 1 pause
