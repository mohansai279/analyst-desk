@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
if not exist logs mkdir logs
python scripts\reflect_debug.py evals\results\pre_fix_c2_team_dev_25nov.json > logs\reflect_debug.log 2>&1
echo ===== done ===== >> logs\reflect_debug.log
type logs\reflect_debug.log
pause
