@echo off
rem Final runs, in order: held-out C2-no-critic, dev C2 team (fixed scorer), prose score, then propose lessons (E3 needs YOUR approval afterwards).
rem Log: logs\run_remaining.log
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
if not exist logs mkdir logs
echo ===== %date% %time% start ===== > logs\run_remaining.log
python -u evals\run_eval.py evals\configs\c2_no_critic.yaml --split heldout >> logs\run_remaining.log 2>&1
echo ===== %date% %time% no-critic heldout done ===== >> logs\run_remaining.log
python -u evals\run_eval.py evals\configs\c2_team.yaml --split dev >> logs\run_remaining.log 2>&1
echo ===== %date% %time% team dev done ===== >> logs\run_remaining.log
python -u evals\prose_score.py evals\results\c2_team_dev_run1.json >> logs\run_remaining.log 2>&1
python -u scripts\reflect.py evals\results\pre_fix_c2_team_dev_25nov.json >> logs\run_remaining.log 2>&1
python -u scripts\review_lessons.py --list >> logs\run_remaining.log 2>&1
echo ===== %date% %time% done ===== >> logs\run_remaining.log
