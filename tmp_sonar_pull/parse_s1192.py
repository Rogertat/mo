"""Parse S1192 CSV into structured JSON."""
from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "tmp_sonar_pull" / "issues_python_S1192.csv"
OUT_PATH = ROOT / "tmp_sonar_pull" / "s1192_parsed.json"

# Message shapes:
#   Define a constant instead of duplicating this literal "foo" 3 times.
#   Define a constant instead of duplicating this literal 'foo' 3 times.
#   Define a constant instead of duplicating this literal r'Section:\s*"([^"]+)"' 3 times.
PATTERNS = [
    re.compile(r'duplicating this literal r"((?:\\.|[^"\\])*)" (\d+) times'),
    re.compile(r"duplicating this literal r'((?:\\.|[^'\\])*)' (\d+) times"),
    re.compile(r'duplicating this literal "((?:\\.|[^"\\])*)" (\d+) times'),
    re.compile(r"duplicating this literal '((?:\\.|[^'\\])*)' (\d+) times"),
]


def unescape_python_string(s: str) -> str:
    """Interpret common Python string escapes from Sonar message."""
    try:
        return bytes(s, "utf-8").decode("unicode_escape")
    except Exception:
        return s.replace("\\n", "\n").replace("\\t", "\t").replace('\\"', '"').replace("\\'", "'")


def main() -> None:
    rows = []
    with CSV_PATH.open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            msg = row["message"]
            lit = None
            count = None
            for pat in PATTERNS:
                m = pat.search(msg)
                if m:
                    lit = unescape_python_string(m.group(1))
                    count = int(m.group(2))
                    break
            rows.append(
                {
                    "file": row["component"],
                    "line": int(row["line"]),
                    "literal": lit,
                    "count": count,
                    "message": msg,
                }
            )

    failed = [r for r in rows if r["literal"] is None]
    print(f"total={len(rows)} failed={len(failed)}")
    for r in failed[:5]:
        print("FAIL:", r["message"][:200])

    by_file = defaultdict(list)
    for r in rows:
        by_file[r["file"]].append(r)

    OUT_PATH.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    print(f"files={len(by_file)}")

    # Preview top file
    top = sorted(by_file.items(), key=lambda x: -len(x[1]))[0]
    print(f"Top: {top[0]} ({len(top[1])})")
    for r in top[1][:5]:
        print(" ", repr(r["literal"])[:100], "x", r["count"])


if __name__ == "__main__":
    main()
