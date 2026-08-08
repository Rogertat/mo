#Requires -Version 5.1
<#
.SYNOPSIS
  Verify coverage artifacts exist and that XML/LCOV paths map to real source files.

.DESCRIPTION
  Does NOT upload to CodeOK. Checks local wiring before you run sonar-scanner.

  Expected files (from repo root):
    backend/coverage.xml
    frontend/coverage/lcov.info   (optional but recommended)

  After this reports OK, DevOps / you run sonar-scanner against CodeOK.
#>
param(
  [string]$CoverageXml = "backend/coverage.xml",
  [string]$Lcov = "frontend/coverage/lcov.info",
  [int]$SampleSize = 40
)

$ErrorActionPreference = "Stop"
$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $repoRoot

Write-Host "=== Sonar coverage wiring check ==="
Write-Host "Repo: $repoRoot"
Write-Host ""

$props = "sonar-project.properties"
if (-not (Test-Path $props)) {
  Write-Error "Missing $props at repo root"
}
$propText = Get-Content $props -Raw
$checks = @(
  @{ Name = "projectKey"; Ok = $propText -match 'sonar\.projectKey=Acclerator-XDR-Web-App-Dev' },
  @{ Name = "python coverage path"; Ok = $propText -match 'sonar\.python\.coverage\.reportPaths=backend/coverage\.xml' },
  @{ Name = "js lcov path"; Ok = $propText -match 'sonar\.javascript\.lcov\.reportPaths=frontend/coverage/lcov\.info' }
)
Write-Host "sonar-project.properties:"
foreach ($c in $checks) {
  $mark = if ($c.Ok) { "OK" } else { "MISSING" }
  Write-Host ("  [{0}] {1}" -f $mark, $c.Name)
}

Write-Host ""
Write-Host "Artifacts:"
$xmlOk = Test-Path $CoverageXml
$lcovOk = Test-Path $Lcov
Write-Host ("  [{0}] {1}" -f ($(if ($xmlOk) { "OK" } else { "MISSING" }), $CoverageXml))
Write-Host ("  [{0}] {1}" -f ($(if ($lcovOk) { "OK" } else { "MISSING (frontend optional)" }), $Lcov))

if (-not $xmlOk) {
  Write-Host ""
  Write-Host "Place Cobertura XML at backend/coverage.xml then re-run."
  Write-Host "  Or generate:  cd backend; pytest"
  exit 1
}

[xml]$doc = Get-Content -Path $CoverageXml -Raw
$sourceNodes = @($doc.coverage.sources.source)
$sources = @()
foreach ($n in $sourceNodes) {
  if ($null -eq $n) { continue }
  if ($n -is [string]) { $sources += $n }
  elseif ($n.'#text') { $sources += [string]$n.'#text' }
  elseif ($n.InnerText) { $sources += [string]$n.InnerText }
}
$lineRate = [double]$doc.coverage.'line-rate'
$linesValid = [int]$doc.coverage.'lines-valid'
$linesCovered = [int]$doc.coverage.'lines-covered'

Write-Host ""
Write-Host "coverage.xml summary:"
Write-Host ("  line-rate:     {0:P2}" -f $lineRate)
Write-Host ("  lines covered: {0} / {1}" -f $linesCovered, $linesValid)
Write-Host ("  source roots:  {0}" -f ($sources -join "; "))

# Resolve sample class filenames against disk
$candidates = New-Object System.Collections.Generic.List[string]
foreach ($pkg in $doc.coverage.packages.package) {
  foreach ($cls in $pkg.classes.class) {
    if ($cls.filename) { $candidates.Add([string]$cls.filename) }
  }
}

function Resolve-CoveragePath([string]$filename, [string[]]$sourceRoots) {
  $variants = New-Object System.Collections.Generic.List[string]
  $variants.Add($filename)
  $variants.Add((Join-Path "backend" $filename))
  foreach ($s in $sourceRoots) {
    if ([string]::IsNullOrWhiteSpace($s)) { continue }
    if ([System.IO.Path]::IsPathRooted($s)) {
      $variants.Add((Join-Path $s $filename))
    } else {
      $variants.Add((Join-Path $s $filename))
      $variants.Add((Join-Path (Join-Path $repoRoot $s) $filename))
    }
  }
  foreach ($v in $variants) {
    if (Test-Path -LiteralPath $v) { return (Resolve-Path -LiteralPath $v).Path }
    $abs = Join-Path $repoRoot $v
    if (Test-Path -LiteralPath $abs) { return (Resolve-Path -LiteralPath $abs).Path }
  }
  return $null
}

$sample = $candidates | Select-Object -First ([Math]::Max($SampleSize, 1))
$resolved = 0
$missing = New-Object System.Collections.Generic.List[string]
foreach ($f in $sample) {
  $hit = Resolve-CoveragePath $f $sources
  if ($hit) { $resolved++ } else { $missing.Add($f) }
}

Write-Host ""
Write-Host ("Path resolve sample: {0}/{1} files found on disk" -f $resolved, $sample.Count)
if ($missing.Count -gt 0) {
  Write-Host "  Examples NOT found (Sonar would ignore these hits - looks like 0%):"
  $missing | Select-Object -First 10 | ForEach-Object { Write-Host "    - $_" }
  Write-Host "  Fix: powershell -File scripts/normalize-coverage-xml.ps1"
}

if ($lcovOk) {
  $lcovText = Get-Content $Lcov -TotalCount 30
  $sf = ($lcovText | Where-Object { $_ -like 'SF:*' } | Select-Object -First 5)
  Write-Host ""
  Write-Host "lcov sample SF: lines:"
  $sf | ForEach-Object { Write-Host "  $_" }
}

Write-Host ""
$resolvePct = if ($sample.Count -gt 0) { [math]::Round(100.0 * $resolved / $sample.Count, 1) } else { 0 }
$pathsOk = ($sample.Count -eq 0) -or ($resolvePct -ge 90)

if ($pathsOk -and $lineRate -gt 0) {
  Write-Host "RESULT: XML looks usable for Sonar (local path check passed, $resolvePct% sample resolved)."
  if ($missing.Count -gt 0) {
    Write-Host "Note: a few paths missing on disk (deleted/moved files) - Sonar will skip those only."
  }
  Write-Host "Next (needs sonar-scanner + CodeOK token):"
  Write-Host "  sonar-scanner -Dsonar.host.url=https://codeok.xerago.com -Dsonar.token=YOUR_TOKEN"
  exit 0
} elseif ($pathsOk -and $lineRate -eq 0) {
  Write-Host "RESULT: Paths OK, but coverage rate is 0% in the XML itself (tests did not hit code)."
  exit 2
} else {
  Write-Host "RESULT: Path mismatch - normalize XML or regenerate with relative_files=True."
  exit 1
}
