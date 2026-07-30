# Phase 5 test gate - CDP interaction and journey execution

$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")

Write-Host "Phase 5 test gate: inventory, safety, action engine, evidence, journeys, parity" -ForegroundColor Cyan

python -m pytest tests/test_cdp_interaction_inventory.py `
    tests/test_cdp_safety_policy.py `
    tests/test_cdp_action_engine.py `
    tests/test_cdp_evidence_window.py `
    tests/test_journey_runner.py `
    tests/test_journey_executor.py `
    tests/test_interaction_recorder.py `
    tests/test_cdp_interaction_parity.py `
    -q --tb=short -o "addopts="

if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -c "from main import app; print('main import OK')"

Pop-Location
Write-Host "Phase 5 test gate complete." -ForegroundColor Green
