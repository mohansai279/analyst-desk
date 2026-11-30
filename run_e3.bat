@echo off
rem E3: lessons arm on dev, freeze the approved lessons, then held-out once (compare with the 3 team runs). Log: logs\run_e3.log
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
echo ===== %date% %time% start ===== > logs\run_e3.log
python -u evals\run_eval.py evals\configs\c3_lessons.yaml --split dev >> logs\run_e3.log 2>&1
python -u scripts\review_lessons.py --freeze >> logs\run_e3.log 2>&1
python -u evals\run_eval.py evals\configs\c3_lessons.yaml --split heldout >> logs\run_e3.log 2>&1
echo ===== %date% %time% done ===== >> logs\run_e3.log
