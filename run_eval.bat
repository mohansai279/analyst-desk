@echo off
rem usage: run_eval.bat [config] [split] [repeat]     e.g.  run_eval.bat c2_team dev 1
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
set CFG=%1
if "%CFG%"=="" set CFG=c2_team
set SPLIT=%2
if "%SPLIT%"=="" set SPLIT=dev
set REP=%3
if "%REP%"=="" set REP=1
python evals\run_eval.py evals\configs\%CFG%.yaml --split %SPLIT% --repeat %REP% --workers 2
pause
