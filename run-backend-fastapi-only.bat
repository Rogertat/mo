@echo off

REM FastAPI-only audits: no Celery worker, Beat, or Redis queue required.

REM Docs: OPERATOR_FASTAPI_ONLY_AUDITS.md (next to this bat).

REM Overrides backend\.env for this process (dotenv does not override shell).

REM

REM tag_scan / page_scan / deep_scan (durable off) run in-process to COMPLETED.

REM Do NOT start run-audit-worker.bat or run-audit-beat.bat for this recipe.



set "AUDIT_DEEP_DURABLE_ORCHESTRATION=0"

set "AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=1"

set "AUDIT_SCHEDULE_API_LOOP_ENABLED=1"

set "AUDIT_SCHEDULE_BEAT_ENABLED=0"



echo FastAPI-only audit env:

echo   AUDIT_DEEP_DURABLE_ORCHESTRATION=%AUDIT_DEEP_DURABLE_ORCHESTRATION%

echo   AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=%AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR%

echo   AUDIT_SCHEDULE_API_LOOP_ENABLED=%AUDIT_SCHEDULE_API_LOOP_ENABLED%

echo   AUDIT_SCHEDULE_BEAT_ENABLED=%AUDIT_SCHEDULE_BEAT_ENABLED%

echo.



call "%~dp0run-backend.bat"


