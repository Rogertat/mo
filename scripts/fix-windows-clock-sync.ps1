# Force Windows to resync with its configured NTP source.
# Requires an elevated (Administrator) PowerShell session.
$ErrorActionPreference = "Stop"

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
if (-not $isAdmin) {
    Write-Host "Re-run this script in an Administrator PowerShell window." -ForegroundColor Red
    Write-Host "Right-click PowerShell -> Run as administrator, then:"
    Write-Host "  cd '$PSScriptRoot\..'"
    Write-Host "  .\scripts\fix-windows-clock-sync.ps1"
    exit 1
}

Write-Host "Resyncing Windows clock..." -ForegroundColor Cyan
w32tm /resync /force
Write-Host ""
Write-Host "Status after resync:" -ForegroundColor Cyan
w32tm /query /status
Write-Host ""
Write-Host "NTP offset check:" -ForegroundColor Cyan
w32tm /stripchart /computer:in.pool.ntp.org /samples:3 /dataonly
Write-Host ""
Write-Host "Run scripts\check-clock-sync.ps1 to verify broker skew, then restart Celery workers." -ForegroundColor Green
