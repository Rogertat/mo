@echo off
REM Revoke active/reserved/scheduled tasks on audit-page-1..N, set cancel flags, purge audit-page queue.
cd /d "%~dp0backend"
if exist "venv1\Scripts\activate.bat" call venv1\Scripts\activate.bat

set "PY_EXE=py"
if exist "venv1\Scripts\python.exe" set "PY_EXE=venv1\Scripts\python.exe"

echo Cancelling all tasks on audit-page workers...
"%PY_EXE%" -m scripts.cancel_all_page_worker_tasks
pause
