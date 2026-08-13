@echo off
REM Durable Deep Scan Celery workers (Phase 13 topology).
REM Not required for FastAPI-only audits — see OPERATOR_FASTAPI_ONLY_AUDITS.md
REM and run-backend-fastapi-only.bat (durable off, API loop on, Beat off).
REM Windows: solo pool cannot parallelize inside one process — start N page
REM workers so one hung page does not freeze the whole audit.
REM Discovery runs on a dedicated process so long CDP BFS cannot starve
REM orchestrator / watchdog / aggregate on audit-control.
REM Loads backend/.env (REDIS_URL, AUDIT_DEEP_DURABLE_ORCHESTRATION, AUDIT_PAGE_WORKERS).
REM Optional file logs: ENABLE_CELERY_LOGS=true -> backend/logs/celery/ (default off).
cd /d "%~dp0backend"
set TZ=UTC
if exist "venv1\Scripts\activate.bat" call venv1\Scripts\activate.bat

set "PY_EXE=py"
if exist "venv1\Scripts\python.exe" set "PY_EXE=venv1\Scripts\python.exe"

if not defined AUDIT_PAGE_WORKERS set AUDIT_PAGE_WORKERS=2

echo Checking audit worker health (broker should match backend\.env REDIS_URL)...
"%PY_EXE%" -m core.jobs.audit_worker_health
echo.

echo Starting control-plane worker (orchestrator + aggregate; NO discovery)...
start "audit-control" "%PY_EXE%" -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-aggregate -l info -c 1 --pool=solo --prefetch-multiplier=1 -n audit-control@%%h

@REM echo Starting discovery worker (audit.discover_urls / CDP BFS)...
@REM REM --without-gossip: solo pool blocks during CDP BFS; gossip heartbeats stall and
@REM REM Celery logs false "Substantial drift" warnings (not real NTP skew).
@REM start "audit-discovery" "%PY_EXE%" -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-discovery -l info -c 1 --pool=solo --prefetch-multiplier=1 --without-gossip -n audit-discovery@%%h

echo Starting %AUDIT_PAGE_WORKERS% page worker(s) on queue audit-page...
for /L %%i in (1,1,%AUDIT_PAGE_WORKERS%) do (
  REM --without-gossip: Chrome page scans block the solo pool; gossip would miss beats.
  start "audit-page-%%i" "%PY_EXE%" -m celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-page -l info -c 1 --pool=solo --prefetch-multiplier=1 --without-gossip -n audit-page-%%i@%%h
)

echo.
echo Workers started:
echo   audit-control    -Q audit-orchestrator,audit-aggregate
echo   audit-discovery  -Q audit-discovery
echo   audit-page-N     -Q audit-page
echo Also run run-audit-beat.bat for durable watchdog.
echo If AUDIT_SCHEDULE_BEAT_ENABLED=0, run-audit-beat.bat deletes celerybeat-schedule.*
echo so stale sweep entries are not reloaded.
echo.
echo IMPORTANT: Use AUDIT_CELERY_BROKER_URL with a dedicated Redis DB (e.g. /1)
echo so Docker/other celery@... workers on REDIS_URL /0 cannot steal audit tasks.
echo Run: python -m core.jobs.audit_worker_health  and require workers.foreign == [].
echo Linux prod example:
echo   celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-discovery -l info --pool=solo -c 1 -n audit-discovery@%%%%h
echo   celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-page -l info --pool=prefork -c %%AUDIT_PAGE_WORKERS%%

echo Starting analytics presence consumer (core.celery_audit_consumer) on queue run-audit...
start "audit-consumer" "%PY_EXE%" -m celery -A core.celery_audit_consumer.app worker -l info --pool=solo -Q run-audit -n audit-consumer@%%h
pause
