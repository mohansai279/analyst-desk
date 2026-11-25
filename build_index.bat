@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
pip install -q numpy scipy fastembed
set PYTHONPATH=src
echo === Embedding passages (10-20 min, resumable - if it stops, just run again) ===
python scripts\build_index.py
echo.
echo === Retrieval eval: BM25 vs hybrid vs hybrid+rerank ===
python scripts\eval_retrieval.py --dense --rerank
pause
