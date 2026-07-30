# Phase 6 test gate - Deep Scan aggregation and verification

$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")

Write-Host "Phase 6 test gate: aggregator, ExactValidation adapter, completeness gate, finish spine" -ForegroundColor Cyan

python -m pytest tests/test_audit_aggregator.py `
    tests/test_exact_validation_adapter.py `
    tests/test_completeness_gate.py `
    tests/test_runtime_finish.py `
    -q --tb=short -o "addopts="

if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -c "from main import app; print('main import OK')"

Pop-Location
Write-Host "Phase 6 test gate complete." -ForegroundColor Green
