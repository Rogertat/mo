@echo off
REM Start durable Deep Scan Celery workers (Phase 4).
REM Requires Redis (REDIS_URL / AUDIT_CELERY_BROKER_URL) and:
REM   set AUDIT_DEEP_DURABLE_ORCHESTRATION=1
cd /d "%~dp0backend"
if exist "venv1\Scripts\activate.bat" call venv1\Scripts\activate.bat

REM Prefer venv python/celery so PATH quirks on Windows don't break startup.
set "PY_EXE=py"
if exist "venv1\Scripts\python.exe" set "PY_EXE=venv1\Scripts\python.exe"

echo Checking audit worker health...
"%PY_EXE%" -m core.jobs.audit_worker_health
echo.
echo Starting Celery worker for queues: audit-orchestrator,audit-discovery,audit-page,audit-aggregate
"%PY_EXE%" -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-discovery,audit-page,audit-aggregate -l info -c 1 --prefetch-multiplier=1
pause
