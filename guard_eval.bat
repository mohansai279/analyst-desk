@echo off
rem usage: guard_eval.bat
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
python scripts\run_guard_eval.py %*
pause
