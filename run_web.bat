@echo off
rem Starts the backend AND the web page together. Then open http://localhost:8000 in your browser.
rem Without OPENROUTER_API_KEY in .env the agents are placeholders (notes come back empty), but the growth charts still work.
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
python -m uvicorn analyst_desk.api.main:app --host 127.0.0.1 --port 8000
pause
