# Phase 4 test gate - durable Deep Scan orchestration

$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")

Write-Host "Phase 4 test gate: state machine, page ledger, Celery tasks, progress bridge" -ForegroundColor Cyan

python -m pytest tests/test_deep_scan_state_machine.py `
    tests/test_deep_scan_page_ledger.py `
    tests/test_deep_scan_durable_orchestrator.py `
    tests/test_audit_tasks_eager.py `
    tests/test_audit_task_config.py `
    tests/test_audit_progress_bridge.py `
    tests/test_domain_concurrency.py `
    tests/test_audit_worker_health.py `
    -q --tb=short -o "addopts="

if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -c "from main import app; print('main import OK')"

Pop-Location
Write-Host "Phase 4 test gate complete." -ForegroundColor Green
