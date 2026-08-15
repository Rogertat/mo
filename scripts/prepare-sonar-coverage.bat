@echo off
REM Generate backend coverage.xml (if pytest available), normalize paths, verify wiring.
setlocal
cd /d "%~dp0.."

echo.
echo === 1) Backend coverage.xml ===
if exist "backend\coverage.xml" (
  echo Found existing backend\coverage.xml
) else (
  echo No backend\coverage.xml — attempting pytest...
  pushd backend
  python -m pytest --cov=. --cov-report=xml --cov-report=term-missing -q
  popd
)

echo.
echo === 2) Normalize XML paths for Sonar ===
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\normalize-coverage-xml.ps1" -Backup

echo.
echo === 3) Verify ===
powershell -NoProfile -ExecutionPolicy Bypass -File "scripts\verify-sonar-coverage.ps1"

echo.
echo Frontend optional: cd frontend ^&^& npm run test:coverage
echo Then re-run: powershell -File scripts\verify-sonar-coverage.ps1
endlocal
