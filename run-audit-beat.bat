@echo off
REM Start Celery Beat for durable audit watchdog (and optional schedule sweeps).
REM With AUDIT_SCHEDULE_BEAT_ENABLED=0 (FastAPI API loop owns schedules), Beat is
REM still required for audit.watchdog when durable orchestration is on.
REM See OPERATOR_FASTAPI_ONLY_AUDITS.md / run-backend-fastapi-only.bat.
REM Loads backend/.env automatically (REDIS_URL, AUDIT_SCHEDULE_BEAT_*, ...).
REM Requires Redis + a worker listening on audit-orchestrator.
cd /d "%~dp0backend"
set TZ=UTC
if exist "venv1\Scripts\activate.bat" call venv1\Scripts\activate.bat

set "PY_EXE=py"
if exist "venv1\Scripts\python.exe" set "PY_EXE=venv1\Scripts\python.exe"

REM When schedule Beat is disabled, drop PersistentScheduler state so a stale
REM audit-sweep-due-schedules entry cannot keep flooding audit-control.
findstr /I /C:"AUDIT_SCHEDULE_BEAT_ENABLED=0" ".env" >nul 2>&1
if %ERRORLEVEL%==0 (
  echo AUDIT_SCHEDULE_BEAT_ENABLED=0 — removing backend\celerybeat-schedule.* to purge stale sweep entries.
  del /F /Q celerybeat-schedule.bak celerybeat-schedule.dat celerybeat-schedule.dir 2>nul
)

echo Broker check (should match AUDIT_CELERY_BROKER_URL or REDIS_URL in backend\.env)...
"%PY_EXE%" -m core.jobs.audit_worker_health
echo.
echo Starting Celery Beat (watchdog always when durable; sweep only if BEAT_ENABLED=1)...
echo Keep audit workers running on the SAME broker URL. Prefer a single Beat process.
"%PY_EXE%" -m celery -A core.jobs.audit_celery_app.audit_celery_app beat -l info
pause
