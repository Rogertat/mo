#Requires -Version 5.1
<#
.SYNOPSIS
  Normalize Cobertura coverage.xml so Sonar can resolve source paths.

.DESCRIPTION
  Rewrites Cobertura source roots to a relative path (default: backend) and
  optionally prefixes class filenames with that folder when needed.

  Place/copy your report at: backend/coverage.xml
  Then run:
    powershell -File scripts/normalize-coverage-xml.ps1
    powershell -File scripts/verify-sonar-coverage.ps1
#>
param(
  [string]$CoverageXml = "backend/coverage.xml",
  [string]$RelativeSource = "backend",
  [switch]$Backup
)

$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $repoRoot

if (-not (Test-Path $CoverageXml)) {
  Write-Error "Missing $CoverageXml - run pytest in backend/ or copy your Cobertura XML there."
}

$full = Resolve-Path $CoverageXml
Write-Host "Normalizing: $full"

if ($Backup) {
  $bak = "$full.bak"
  Copy-Item $full $bak -Force
  Write-Host "Backup: $bak"
}

[xml]$doc = Get-Content -Path $full -Raw

$sources = $doc.coverage.sources
if (-not $sources) {
  Write-Error "Invalid Cobertura XML: missing sources element"
}

# Replace all source entries with a single relative root
$sources.RemoveAll()
$srcNode = $doc.CreateElement("source")
$srcNode.InnerText = $RelativeSource
[void]$sources.AppendChild($srcNode)

# If filenames already include "backend/", leave them; else keep as-is
# (coverage.py with relative_files=True emits paths relative to backend/)
$classCount = 0
$hitLines = 0
$validLines = 0
foreach ($pkg in $doc.coverage.packages.package) {
  foreach ($cls in $pkg.classes.class) {
    $classCount++
    foreach ($line in $cls.lines.line) {
      $validLines++
      if ([int]$line.hits -gt 0) { $hitLines++ }
    }
  }
}

$utf8 = New-Object System.Text.UTF8Encoding $false
$settings = New-Object System.Xml.XmlWriterSettings
$settings.Indent = $true
$settings.Encoding = $utf8
$writer = [System.Xml.XmlWriter]::Create($full, $settings)
$doc.Save($writer)
$writer.Close()

$rate = if ($validLines -gt 0) { [math]::Round(100.0 * $hitLines / $validLines, 2) } else { 0 }
Write-Host "Done. classes=$classCount hit_lines=$hitLines / $validLines (~$rate%)"
Write-Host "Sonar property: sonar.python.coverage.reportPaths=backend/coverage.xml"
Write-Host "Next: powershell -File scripts/verify-sonar-coverage.ps1"
