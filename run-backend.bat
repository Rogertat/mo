@echo off
REM Start FastAPI backend (DB + browser required for Page/Deep scans).
REM
REM FastAPI-only audits (no Celery/Beat/Redis queue) — preferred local recipe:
REM   See OPERATOR_FASTAPI_ONLY_AUDITS.md
REM   Or double-click run-backend-fastapi-only.bat which sets:
REM     AUDIT_DEEP_DURABLE_ORCHESTRATION=0
REM     AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=1
REM     AUDIT_SCHEDULE_API_LOOP_ENABLED=1
REM     AUDIT_SCHEDULE_BEAT_ENABLED=0
REM
REM Durable Celery path (separate): run-audit-worker.bat + run-audit-beat.bat
REM   See docs\v2\AUDIT_SCHEDULER_CELERY_REDIS.md and backend\core\jobs\README.md
REM
cd /d "%~dp0backend"
if exist "venv1\Scripts\activate.bat" call venv1\Scripts\activate.bat

set "PY_EXE=py"
if exist "venv1\Scripts\python.exe" set "PY_EXE=venv1\Scripts\python.exe"

"%PY_EXE%" main.py
pause
