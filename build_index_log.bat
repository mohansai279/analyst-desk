@echo off
rem Embeds passages then runs the retrieval eval; output to logs\build_index.log (resumable: run again if it stops)
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
set OPENBLAS_NUM_THREADS=1
if not exist logs mkdir logs
echo ===== %date% %time% start ===== > logs\build_index.log
pip install -q numpy scipy fastembed >> logs\build_index.log 2>&1
python scripts\build_index.py >> logs\build_index.log 2>&1
python scripts\eval_retrieval.py --dense --rerank >> logs\build_index.log 2>&1
echo ===== %date% %time% done ===== >> logs\build_index.log
