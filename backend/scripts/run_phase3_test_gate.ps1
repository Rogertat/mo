"""Phase 3 test gate — Deep Scan discovery."""

$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")

Write-Host "Phase 3 test gate: frontier, CDP BFS, URL policy, inventory reconciler" -ForegroundColor Cyan

python -m pytest tests/test_deep_scan_cdp_discovery.py `
    tests/test_deep_scan_url_policy.py `
    tests/test_inventory_reconciler.py `
    tests/test_deep_scan_frontier.py `
    tests/test_deep_scan_link_extractor.py `
    tests/test_ledger_repository.py `
    tests/test_deep_scan_service.py `
    -q --tb=short -o "addopts="

if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -c "from main import app; print('main import OK')"

Pop-Location
Write-Host "Phase 3 test gate complete." -ForegroundColor Green
