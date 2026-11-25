@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
echo === Step 1: quick check (5 per sector, facts only) ===
python scripts\pull_edgar.py --limit 5 --no-html
echo.
echo === If the lines above look right, run the FULL pull with:  pull_data_full.bat ===
pause
