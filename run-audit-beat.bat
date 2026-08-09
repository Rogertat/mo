@echo off
REM Start Celery Beat for audit schedule sweeps (audit.sweep_due_schedules).
REM Not required for FastAPI-only audits — see OPERATOR_FASTAPI_ONLY_AUDITS.md
REM and run-backend-fastapi-only.bat (AUDIT_SCHEDULE_API_LOOP_ENABLED=1,
REM AUDIT_SCHEDULE_BEAT_ENABLED=0).
REM Loads backend/.env automatically (REDIS_URL, AUDIT_SCHEDULE_BEAT_*, ...).
REM Requires Redis + a worker listening on audit-orchestrator.
REM FastAPI does NOT need to be running for due schedules to fire.
cd /d "%~dp0backend"
if exist "venv1\Scripts\activate.bat" call venv1\Scripts\activate.bat

set "PY_EXE=py"
if exist "venv1\Scripts\python.exe" set "PY_EXE=venv1\Scripts\python.exe"

echo Broker check (should match backend\.env REDIS_URL)...
"%PY_EXE%" -m core.jobs.audit_worker_health
echo.
echo Starting Celery Beat for audit.sweep_due_schedules ...
echo (Keep the audit worker running in another window.)
"%PY_EXE%" -m celery -A core.jobs.audit_celery_app.audit_celery_app beat -l info
pause
