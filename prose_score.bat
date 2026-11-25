@echo off
REM usage: prose_score.bat evals\results\c0_fixed_dev_run1.json evals\results\c2_team_dev_run1.json ...
cd /d "%~dp0"
call .venv\Scripts\activate.bat 2>nul
python evals\prose_score.py %*
pause
