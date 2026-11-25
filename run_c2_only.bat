@echo off
rem Run ONLY the team arm + live red-team + prose score. Backs up the valid 22 Nov result first.
rem usage: .\run_c2_only.bat   (only after credit is added: check_models_log.bat must show gpt-5-mini OK)
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
if not exist logs mkdir logs
if not exist evals\results\backup_c2_team_22nov.json copy evals\results\c2_team_dev_run1.json evals\results\backup_c2_team_22nov.json
echo ===== %date% %time% start ===== > logs\run_c2_only.log
python evals\run_eval.py evals\configs\c2_team.yaml --split dev >> logs\run_c2_only.log 2>&1
python evals\redteam\live.py >> logs\run_c2_only.log 2>&1
python evals\prose_score.py evals\results\c2_team_dev_run1.json >> logs\run_c2_only.log 2>&1
echo ===== %date% %time% done ===== >> logs\run_c2_only.log
