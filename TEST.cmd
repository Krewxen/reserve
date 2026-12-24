@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "DJANGO_SETTINGS_MODULE=reserve.settings"
set "RESERVE_DEMO=0"
set "PYTHON=runtime\python.exe"
if not exist "%PYTHON%" set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" set "PYTHON=python"
"%PYTHON%" -B -X utf8 manage.py test booking.tests --verbosity 2
pause
