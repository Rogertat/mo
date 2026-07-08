@echo off
cd /d "%~dp0backend"
call venv1\Scripts\activate.bat
py main.py
pause
