@echo off
rem FINAL held-out runs. C2 team x3 (spread), C0 fixed workflow x1. No lessons frozen -> C2 reported without E3. Do not change code afterwards.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
if not exist logs mkdir logs
echo ===== %date% %time% start ===== > logs\run_heldout.log
python evals\run_eval.py evals\configs\c2_team.yaml --split heldout --repeat 3 >> logs\run_heldout.log 2>&1
python evals\run_eval.py evals\configs\c0_fixed.yaml --split heldout >> logs\run_heldout.log 2>&1
echo ===== %date% %time% done ===== >> logs\run_heldout.log
