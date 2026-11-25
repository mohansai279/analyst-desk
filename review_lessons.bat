@echo off
rem usage: review_lessons.bat [--list|--freeze]
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
python scripts\review_lessons.py %*
pause
