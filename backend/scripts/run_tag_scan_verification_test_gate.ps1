# TS-7 Tag Scan verification backend test gate.
# Usage: .\backend\scripts\run_tag_scan_verification_test_gate.ps1

$ErrorActionPreference = "Stop"
$backendRoot = Split-Path -Parent $PSScriptRoot
Set-Location $backendRoot

$tests = @(
    "tests/test_tag_scan_verification_contract.py",
    "tests/test_coverage_ledger_tag_scan.py",
    "tests/test_completeness_gate_tag_scan.py",
    "tests/test_exact_validation_concurrency.py",
    "tests/test_tag_scan_exact_validation_adapter.py",
    "tests/test_tag_scan_service.py",
    "tests/test_tag_scan_verification_exit_gate.py",
    "tests/test_xdr_mapper.py"
)

python -m pytest @tests -o "addopts=" -q --tb=short
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Tag Scan verification backend test gate: PASSED"
