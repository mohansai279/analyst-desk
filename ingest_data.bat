@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
pip install -q beautifulsoup4 lxml
set PYTHONPATH=src
echo === Parsing all downloaded 10-Ks into data\passages.jsonl (a few minutes) ===
python scripts\ingest.py
pause
