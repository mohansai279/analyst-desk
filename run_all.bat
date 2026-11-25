@echo off
rem ONE command for everything that needs your key and runs unattended. Output goes to logs\run_all.log AND the screen.
rem usage (PowerShell, in this folder):  .\run_all.bat
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
set OMP_NUM_THREADS=1
if not exist logs mkdir logs
echo ===== %date% %time% start ===== > logs\run_all.log
call :step "check_models" python scripts\check_models.py
call :step "guard_eval" python scripts\run_guard_eval.py
call :step "live_redteam" python evals\redteam\live.py
call :step "c0_fixed dev" python evals\run_eval.py evals\configs\c0_fixed.yaml --split dev --repeat 1 --workers 2
call :step "c1_single dev" python evals\run_eval.py evals\configs\c1_single.yaml --split dev --repeat 1 --workers 2
call :step "c2_no_critic dev" python evals\run_eval.py evals\configs\c2_no_critic.yaml --split dev --repeat 1 --workers 2
call :step "c2_team dev" python evals\run_eval.py evals\configs\c2_team.yaml --split dev --repeat 1 --workers 2
call :step "prose_score" python evals\prose_score.py evals\results\c0_fixed_dev_run1.json evals\results\c1_single_dev_run1.json evals\results\c2_no_critic_dev_run1.json evals\results\c2_team_dev_run1.json
echo ===== %date% %time% done ===== >> logs\run_all.log
echo ALL DONE. You can close this window.
exit /b 0
:step
echo. & echo ##### %~1 ##### & echo ##### %~1 ##### >> logs\run_all.log
%~2 %~3 %~4 %~5 %~6 %~7 %~8 %~9 >> logs\run_all.log 2>&1
echo      finished %~1 (exit %errorlevel%)
echo finished %~1 (exit %errorlevel%) >> logs\run_all.log
exit /b 0
