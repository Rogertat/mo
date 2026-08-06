@echo off
REM Durable Deep Scan Celery workers (Phase 13 topology).
REM Not required for FastAPI-only audits — see OPERATOR_FASTAPI_ONLY_AUDITS.md
REM and run-backend-fastapi-only.bat (durable off, API loop on, Beat off).
REM Windows: solo pool cannot parallelize inside one process — start N page
REM workers so one hung page does not freeze the whole audit.
REM Loads backend/.env (REDIS_URL, AUDIT_DEEP_DURABLE_ORCHESTRATION, AUDIT_PAGE_WORKERS).
REM Optional file logs: ENABLE_CELERY_LOGS=true -> backend/logs/celery/ (default off).
cd /d "%~dp0backend"
if exist "venv1\Scripts\activate.bat" call venv1\Scripts\activate.bat

set "PY_EXE=py"
if exist "venv1\Scripts\python.exe" set "PY_EXE=venv1\Scripts\python.exe"

if not defined AUDIT_PAGE_WORKERS set AUDIT_PAGE_WORKERS=2

echo Checking audit worker health (broker should match backend\.env REDIS_URL)...
"%PY_EXE%" -m core.jobs.audit_worker_health
echo.

echo Starting control-plane worker (orchestrator + discovery + aggregate)...
start "audit-control" "%PY_EXE%" -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-discovery,audit-aggregate -l info -c 1 --pool=solo --prefetch-multiplier=1 -n audit-control@%%h

echo Starting %AUDIT_PAGE_WORKERS% page worker(s) on queue audit-page...
for /L %%i in (1,1,%AUDIT_PAGE_WORKERS%) do (
  start "audit-page-%%i" "%PY_EXE%" -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-page -l info -c 1 --pool=solo --prefetch-multiplier=1 -n audit-page-%%i@%%h
)

echo.
echo Workers started. Also run run-audit-beat.bat for schedule sweep + durable watchdog.
echo Linux prod example:
echo   celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-page -l info --pool=prefork -c %%AUDIT_PAGE_WORKERS%%
pause
