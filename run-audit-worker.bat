@echo off
REM Start durable Deep Scan Celery workers (Phase 4).
REM Loads backend/.env automatically (REDIS_URL, AUDIT_DEEP_DURABLE_ORCHESTRATION, ...).
REM Requires Redis reachable at REDIS_URL from .env.
cd /d "%~dp0backend"
if exist "venv1\Scripts\activate.bat" call venv1\Scripts\activate.bat

REM Prefer venv python/celery so PATH quirks on Windows don't break startup.
set "PY_EXE=py"
if exist "venv1\Scripts\python.exe" set "PY_EXE=venv1\Scripts\python.exe"

echo Checking audit worker health (broker should match backend\.env REDIS_URL)...
"%PY_EXE%" -m core.jobs.audit_worker_health
echo.
echo Starting Celery worker for queues: audit-orchestrator,audit-discovery,audit-page,audit-aggregate
REM --pool=solo is more reliable on Windows with nodriver/browser work.
"%PY_EXE%" -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-discovery,audit-page,audit-aggregate -l info -c 1 --pool=solo --prefetch-multiplier=1
pause
