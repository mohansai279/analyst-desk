@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
set PYTHONPATH=src
echo === Building the risk-change label sheet (evals\risk_labels\risk_sheet.csv) ===
python scripts\make_risk_sheet.py ADBE AMZN GOOGL MA NVDA QCOM MSFT GS MS CB
pause
