@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
echo === Full pull: 60 companies, facts + last 3 10-K HTML each. Takes 10-20 min. Safe to re-run. ===
python scripts\pull_edgar.py
pause
