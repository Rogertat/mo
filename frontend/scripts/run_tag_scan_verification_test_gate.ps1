# TS-7 Tag Scan verification frontend test gate.
# Usage: .\frontend\scripts\run_tag_scan_verification_test_gate.ps1

$ErrorActionPreference = "Stop"
$frontendRoot = Split-Path -Parent $PSScriptRoot
Set-Location $frontendRoot

npm test -- tag-scan-results tag-scan-export tag-scan-summary --no-coverage
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Tag Scan verification frontend test gate: PASSED"
