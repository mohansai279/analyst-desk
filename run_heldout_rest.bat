@echo off
rem Held-out for the remaining arms (no code changes). Same retrieval as the C2/C0 held-out runs.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
if not exist logs mkdir logs
echo ===== %date% %time% start ===== > logs\run_heldout_rest.log
python evals\run_eval.py evals\configs\c1_single.yaml --split heldout >> logs\run_heldout_rest.log 2>&1
python evals\run_eval.py evals\configs\c2_no_critic.yaml --split heldout >> logs\run_heldout_rest.log 2>&1
echo ===== %date% %time% done ===== >> logs\run_heldout_rest.log
