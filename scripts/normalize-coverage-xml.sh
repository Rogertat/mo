#!/usr/bin/env bash
# Normalize Cobertura coverage.xml so Sonar resolves paths from repo root.
# Usage (from repo root): ./scripts/normalize-coverage-xml.sh [backend/coverage.xml]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
XML="${1:-$ROOT/backend/coverage.xml}"
REL_SOURCE="${REL_SOURCE:-backend}"

if [[ ! -f "$XML" ]]; then
  echo "Missing $XML" >&2
  exit 1
fi

python3 - "$XML" "$REL_SOURCE" <<'PY'
import re, sys
from pathlib import Path
path = Path(sys.argv[1])
rel = sys.argv[2]
text = path.read_text(encoding="utf-8", errors="replace")
replacement = f"\t<sources>\n\t\t<source>{rel}</source>\n\t</sources>"
text2, n = re.subn(r"<sources>.*?</sources>", replacement, text, count=1, flags=re.S)
if n != 1:
    raise SystemExit(f"Failed to rewrite <sources> in {path} (matches={n})")
path.write_text(text2, encoding="utf-8")
print(f"Normalized {path}: <source>{rel}</source>")
PY
