# Phase 7 test gate - Deep Scan UI and enterprise hardening

$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$backend = Join-Path $repoRoot "backend"
$frontend = Join-Path $repoRoot "frontend"

Write-Host "Phase 7 test gate: Deep Scan UI helpers, page ledger retry, benchmark templates" -ForegroundColor Cyan

Push-Location $backend
python -m pytest tests/test_page_ledger_retry.py -q --tb=short -o "addopts="
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }

python -c @"
import json
from pathlib import Path
root = Path(r'$repoRoot') / 'docs' / 'benchmarks'
for name in ('cdp-deep-scan-50.json', 'cdp-deep-scan-200.json', 'cdp-deep-scan-800.json'):
    path = root / name
    assert path.exists(), name
    data = json.loads(path.read_text(encoding='utf-8'))
    assert data.get('schema_version') == '1.0', name
    assert data.get('capture_mode') == 'synthetic_fixture', name
    assert data.get('shape', {}).get('scan_type') == 'deep_scan', name
print('benchmark templates OK')
"@
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Push-Location $frontend
npx jest --watchAll=false `
  tests/lib/deep-scan-results.test.ts `
  tests/components/deep-scan-summary.test.tsx `
  tests/lib/audit-coverage.test.ts `
  tests/services/audit-websocket.test.ts
if ($LASTEXITCODE -ne 0) { Pop-Location; exit $LASTEXITCODE }
Pop-Location

Write-Host "Phase 7 test gate complete." -ForegroundColor Green
