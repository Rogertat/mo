#!/usr/bin/env bash
# Prepare Sonar coverage artifacts (Linux/Jenkins).
# Usage from repo root: ./scripts/prepare-sonar-coverage.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "=== Sonar coverage prep ==="

if [[ -f backend/coverage.xml ]]; then
  echo "Normalizing backend/coverage.xml"
  bash "$ROOT/scripts/normalize-coverage-xml.sh" backend/coverage.xml
else
  echo "WARN: backend/coverage.xml missing (run backend pytest with --cov first)" >&2
fi

if [[ -f frontend/coverage/lcov.info ]]; then
  size="$(wc -c < frontend/coverage/lcov.info | tr -d ' ')"
  if [[ "$size" -eq 0 ]]; then
    echo "ERROR: frontend/coverage/lcov.info is empty" >&2
    exit 1
  fi
  echo "OK: frontend/coverage/lcov.info ($size bytes)"
else
  echo "WARN: frontend/coverage/lcov.info missing (run: cd frontend && npm run test:coverage)" >&2
fi

if [[ -f backend/coverage.xml ]]; then
  python3 - <<'PY'
import re, sys
from pathlib import Path
path = Path("backend/coverage.xml")
text = path.read_text(encoding="utf-8", errors="replace")
if not re.search(r"<source>backend</source>", text):
    sys.exit("backend/coverage.xml sources not normalized to <source>backend</source>")
print("OK: backend coverage sources normalized for Sonar")
PY
fi

echo "Done."
