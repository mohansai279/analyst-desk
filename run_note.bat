@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo Using:
where python
python --version
python -m pip install numpy scipy
python -c "import scipy; print('scipy OK', scipy.__version__)"
set PYTHONPATH=src
python scripts\run_note.py "Compare Microsoft and Alphabet operating margins and what new risks each added in Item 1A"
pause
