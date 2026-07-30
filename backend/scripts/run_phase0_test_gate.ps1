# Phase 0 test gate — baseline schema, timing instrumentation, app import.
# Run from repo root: .\backend\scripts\run_phase0_test_gate.ps1

$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")

Write-Host "Phase 0 test gate: benchmarking + timing + app import" -ForegroundColor Cyan

python -m pytest tests/test_audit_benchmarking.py `
    tests/test_audit_workflow_timing.py `
    tests/test_audit_stage_timing.py `
    tests/test_audit_timing_phase6_validation.py `
    -q --tb=short -o "addopts="

if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -c "from main import app; print('main import OK')"

if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python scripts/capture_playwright_baseline.py --status

Pop-Location
Write-Host "Phase 0 test gate complete." -ForegroundColor Green
