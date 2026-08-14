# Phase 8 test gate - Page Scan CDP product

$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$backend = Join-Path $repoRoot "backend"
$frontend = Join-Path $repoRoot "frontend"

Write-Host "Phase 8 test gate: Page Scan CDP pipeline + UI helpers" -ForegroundColor Cyan

Push-Location $backend
python -m pytest `
  tests/test_page_scan_service.py `
  tests/test_scan_types.py `
  -q --tb=short -o "addopts="
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Push-Location $frontend
npx jest --watchAll=false `
  tests/lib/page-scan-results.test.ts `
  tests/components/page-scan-summary.test.tsx `
  tests/lib/scan-types.test.ts
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Write-Host "Phase 8 test gate complete." -ForegroundColor Green
Write-Host "Optional E2E: cd frontend; npx playwright test e2e/page-scan-results.spec.ts" -ForegroundColor DarkGray
