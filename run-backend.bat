@echo off
REM Start FastAPI backend only.
cd /d "%~dp0backend"
set TZ=UTC
if exist "venv1\Scripts\activate.bat" call venv1\Scripts\activate.bat

set "PY_EXE=py"
if exist "venv1\Scripts\python.exe" set "PY_EXE=venv1\Scripts\python.exe"

"%PY_EXE%" main.py
pause
