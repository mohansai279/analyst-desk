@echo off
rem Proposes lessons from DEV results only (nothing is used until you approve with review_lessons.bat). Output also saved to logs\reflect_team.log
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
if not exist logs mkdir logs
python scripts\reflect.py evals\results\pre_fix_c2_team_dev_25nov.json > logs\reflect_team.log 2>&1
python scripts\review_lessons.py --list >> logs\reflect_team.log 2>&1
echo ===== done ===== >> logs\reflect_team.log
type logs\reflect_team.log
pause
