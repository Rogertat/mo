"""Final verification: each flagged expression should not appear inside String(...)."""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISSUE_FILE = ROOT / "tmp_sonar_pull/fix_typescript_S6551.txt"


def find_bare_string_calls(text: str) -> list[str]:
    results = []
    i = 0
    while True:
        j = text.find("String(", i)
        if j < 0:
            break
        if j > 0 and (text[j - 1].isalnum() or text[j - 1] in "_$"):
            i = j + 7
            continue
        start_inner = j + len("String(")
        depth = 1
        k = start_inner
        while k < len(text) and depth:
            ch = text[k]
            if ch in ("'", '"', "`"):
                quote = ch
                k += 1
                while k < len(text):
                    if text[k] == "\\":
                        k += 2
                        continue
                    if text[k] == quote:
                        k += 1
                        break
                    k += 1
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    results.append(re.sub(r"\s+", " ", text[start_inner:k]).strip())
                    i = k + 1
                    break
            k += 1
        else:
            i = j + 7
    return results


def strip_empty(expr: str) -> str:
    return re.sub(r"""\s*(\|\||\?\?)\s*['"]{2}\s*$""", "", expr).strip()


issues = []
for raw in ISSUE_FILE.read_text(encoding="utf-8").splitlines():
    raw = raw.strip()
    if not raw or "|" not in raw:
        continue
    loc, msg = raw.split("|", 1)
    f, line = loc.rsplit(":", 1)
    m = re.match(r"'(.+?)' will use", msg)
    issues.append((f.replace("\\", "/"), int(line), m.group(1) if m else "", msg))

unfixed = []
files = sorted({f for f, _, _, _ in issues})
for f in files:
    text = (ROOT / f).read_text(encoding="utf-8")
    calls = find_bare_string_calls(text)
    file_issues = [x for x in issues if x[0] == f]
    for _, line, expr, msg in file_issues:
        if not expr:
            continue
        e = strip_empty(re.sub(r"\s+", " ", expr.replace("\\u0010", " ")))
        for c in calls:
            cc = strip_empty(c)
            if e and (e == cc or e in cc or cc in e):
                unfixed.append((f, line, e[:100], c[:100]))
                break

print(f"Issues: {len(issues)}")
print(f"Files: {len(files)}")
print(f"Still inside String(): {len(unfixed)}")
for u in unfixed:
    print(f"  {u[0]}:{u[1]} expr={u[2]!r} in String({u[3]!r})")

# Count asString adoption
total_as = 0
for f in files:
    text = (ROOT / f).read_text(encoding="utf-8")
    total_as += text.count("asString(") + text.count("firstString(")
print(f"asString/firstString call sites in issue files: {total_as}")

# Broken imports
broken = [f for f in files if re.search(r"import \{\nimport \{", (ROOT / f).read_text(encoding="utf-8"))]
print(f"Broken imports: {broken}")
