@echo off
rem usage: live_redteam.bat
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
python evals\redteam\live.py %*
pause
