@echo off
rem usage: check_models.bat
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
python scripts\check_models.py
pause
