"""Phase 2 test gate — CDP runtime foundation."""

$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")

Write-Host "Phase 2 test gate: CDP config, supervisor, waits, collector, shadow compare" -ForegroundColor Cyan

python -m pytest tests/test_cdp_config.py `
    tests/test_cdp_browser_supervisor.py `
    tests/test_cdp_waits.py `
    tests/test_cdp_screenshot.py `
    tests/test_cdp_shadow_compare.py `
    tests/test_cdp_collector_integration.py `
    tests/test_cdp_slice_runner_inventory.py `
    -q --tb=short -o "addopts="

if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -c "from main import app; print('main import OK')"

Pop-Location
Write-Host "Phase 2 test gate complete." -ForegroundColor Green
