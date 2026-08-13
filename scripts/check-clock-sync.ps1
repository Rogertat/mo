# Compare local Windows clock to the audit Redis broker (backend/.env).
# Exit 0 when skew is within tolerance; 1 when skew or probe fails.
param(
    [double]$MaxSkewSeconds = 2.0
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $repoRoot "backend"
$py = Join-Path $backend "venv1\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "py" }

Write-Host "=== Windows Time Service ===" -ForegroundColor Cyan
w32tm /query /status
Write-Host ""
Write-Host "=== NTP offset sample (in.pool.ntp.org) ===" -ForegroundColor Cyan
w32tm /stripchart /computer:in.pool.ntp.org /samples:3 /dataonly
Write-Host ""
Write-Host "=== Local vs Redis broker (audit) ===" -ForegroundColor Cyan
Push-Location $backend
$json = & $py -c "import json; from core.jobs.infra_clock import check_infra_clock_skew; print(json.dumps(check_infra_clock_skew(max_skew_s=$MaxSkewSeconds)))"
Pop-Location
Write-Host $json
$result = $json | ConvertFrom-Json
if (-not $result.ok) {
    Write-Host "CLOCK SKEW DETECTED" -ForegroundColor Red
    foreach ($w in $result.warnings) { Write-Host "  $w" -ForegroundColor Yellow }
    foreach ($h in $result.hints) { Write-Host "  -> $h" }
    exit 1
}
Write-Host "Clock OK (skew $($result.skew_s)s vs Redis)" -ForegroundColor Green
exit 0
