"""Replace asString(...)/firstString(...) ?? with || (helpers never return nullish)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISSUE_FILE = ROOT / "tmp_sonar_pull/fix_typescript_S6551.txt"

files = sorted(
    {
        raw.split("|", 1)[0].rsplit(":", 1)[0].replace("\\", "/")
        for raw in ISSUE_FILE.read_text(encoding="utf-8").splitlines()
        if raw.strip() and "|" in raw
    }
)
# Also include shared helper consumers we know we touched
files.append("frontend/lib/as-string.ts")

# Match asString(...)/firstString(...) ??  — balanced-ish via non-greedy nested
pattern = re.compile(
    r"\b(asString|firstString)\(([^()]*(?:\([^()]*\)[^()]*)*)\)\s*\?\?"
)

fixed_files = 0
total = 0
for rel in files:
    path = ROOT / rel
    if not path.exists():
        continue
    text = path.read_text(encoding="utf-8")
    new_text, n = pattern.subn(r"\1(\2) ||", text)
    # Also fix botched string-literal.trim chains: "staging".trim().toLowerCase()
    new_text2, n2 = re.subn(
        r'''\|\|\s*("(?:staging|PASS|<Label>|<URL>)")\.trim\(\)(?:\.toLowerCase\(\)|\.toUpperCase\(\))?''',
        r"|| \1",
        new_text,
    )
    # "PASS".toUpperCase() alone after ||
    new_text3, n3 = re.subn(
        r'''\|\|\s*"PASS"\.toUpperCase\(\)''',
        '|| "PASS"',
        new_text2,
    )
    if n or n2 or n3:
        path.write_text(new_text3, encoding="utf-8", newline="")
        fixed_files += 1
        total += n + n2 + n3
        print(f"{rel}: {n} nullish->or, {n2+n3} literal cleanup")

print(f"\nUpdated {fixed_files} files, {total} edits")
