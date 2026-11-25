@echo off
rem usage: reflect.bat evals\results\c2_team_dev_run1.json
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
python scripts\reflect.py %*
pause
