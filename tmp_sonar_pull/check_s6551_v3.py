"""Verify flagged expressions no longer appear inside String(...)."""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISSUE_FILE = ROOT / "tmp_sonar_pull/fix_typescript_S6551.txt"


def find_string_calls(text: str):
    results = []
    i = 0
    while True:
        j = text.find("String(", i)
        if j < 0:
            break
        before = text[max(0, j - 10) : j]
        if before.endswith("as") or before.endswith("first"):
            i = j + 7
            continue
        if j > 0 and (text[j - 1].isalnum() or text[j - 1] == "_"):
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
                    results.append(text[start_inner:k])
                    i = k + 1
                    break
            k += 1
        else:
            i = j + 7
    return results


def norm(s: str) -> str:
    s = s.replace("\\u0010", " ")
    return re.sub(r"\s+", " ", s).strip()


issues = defaultdict(list)
for raw in ISSUE_FILE.read_text(encoding="utf-8").splitlines():
    raw = raw.strip()
    if not raw or "|" not in raw:
        continue
    loc, msg = raw.split("|", 1)
    f, line = loc.rsplit(":", 1)
    m = re.match(r"'(.+?)' will use", msg)
    expr = m.group(1) if m else ""
    issues[f.replace("\\", "/")].append((int(line), expr, msg[:80]))

# broken imports?
broken = []
for f in issues:
    text = (ROOT / f).read_text(encoding="utf-8")
    if re.search(r"import \{\nimport \{", text):
        broken.append(f)

print(f"Broken imports: {len(broken)}")
for b in broken:
    print(f"  {b}")

remaining = []
for f, items in issues.items():
    text = (ROOT / f).read_text(encoding="utf-8")
    calls = [norm(c) for c in find_string_calls(text)]
    for line, expr, msg in items:
        if not expr:
            # check line content for String(
            lines = text.splitlines()
            # search whole file for residual patterns related to message
            if any("String(" in c and "asString" not in c for c in text.splitlines()[max(0,line-3):line+3]):
                remaining.append((f, line, "line-window", msg))
            continue
        e = norm(expr)
        ecore = re.sub(r"""\s*(\|\||\?\?)\s*['"]{2}\s*$""", "", e).strip()
        hit = False
        for c in calls:
            ccore = re.sub(r"""\s*(\|\||\?\?)\s*['"]{2}\s*$""", "", c).strip()
            if ecore and (ecore in ccore or ccore in ecore or ecore == ccore):
                hit = True
                break
            # also if expr is just 'value' and String(value) exists
            if e in ("value", "raw", "sub", "error", "v", "val", "key", "u", "toolRaw", "status") and re.fullmatch(
                rf"{re.escape(e)}", ccore
            ):
                hit = True
                break
        if hit:
            remaining.append((f, line, "String-call", e[:80]))

print(f"\nRemaining String() matches for flagged exprs: {len(remaining)}")
from collections import Counter
for f, n in Counter(x[0] for x in remaining).most_common():
    print(f"  {n}\t{f}")
print("\nDetails:")
for r in remaining:
    print(f"{r[0]}:{r[1]} [{r[2]}] {r[3]}")

# Also count asString usage vs remaining String in those files
print("\n--- Sample residual String() in top files ---")
for f in ["frontend/lib/audit-heal-records.ts", "frontend/lib/audit-interaction-utils.ts", "frontend/e2e/audit-heal.spec.ts", "frontend/lib/adobe-trigger-types.ts", "frontend/lib/approvals-nav.ts", "frontend/lib/audit-deploy-credentials.ts", "frontend/src/chunk-load-error.ts"]:
    text = (ROOT / f).read_text(encoding="utf-8")
    calls = find_string_calls(text)
    print(f"{f}: {len(calls)} String() calls remain; asString={text.count('asString(')}")
