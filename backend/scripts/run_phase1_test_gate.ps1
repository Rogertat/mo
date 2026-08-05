"""Phase 1 test gate — shared scan foundation."""

$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")

Write-Host "Phase 1 test gate: scan types, ledger, gates, router" -ForegroundColor Cyan

python -m pytest tests/test_scan_types.py `
    tests/test_scan_execution_models.py `
    tests/test_scan_execution_queries.py `
    tests/test_coverage_ledger.py `
    tests/test_completeness_gate.py `
    tests/test_ledger_repository.py `
    tests/test_runtime_scan_session.py `
    tests/test_scan_router.py `
    tests/test_scan_router_routes.py `
    tests/test_exact_validation_concurrency.py `
    -q --tb=short -o "addopts="

if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -c "from main import app; print('main import OK')"

Pop-Location
Write-Host "Phase 1 test gate complete." -ForegroundColor Green
