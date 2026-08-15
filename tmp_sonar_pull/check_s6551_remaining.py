from pathlib import Path
import re
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
issues = []
for raw in (ROOT / "tmp_sonar_pull/fix_typescript_S6551.txt").read_text(encoding="utf-8").splitlines():
    raw = raw.strip()
    if not raw or "|" not in raw:
        continue
    loc, msg = raw.split("|", 1)
    f, l = loc.rsplit(":", 1)
    issues.append((f.replace("\\", "/"), int(l), msg[:100]))

still = []
ok = []
for f, l, msg in issues:
    p = ROOT / f
    if not p.exists():
        still.append((f, l, "MISSING", msg))
        continue
    lines = p.read_text(encoding="utf-8").splitlines()
    if l - 1 >= len(lines):
        still.append((f, l, "OOB", msg))
        continue
    line = lines[l - 1]
    # Safe helper typeof branch may still contain String(value)
    if re.search(r'typeof\s+\w+\s*===\s*"(?:number|boolean)"', line) and "String(" in line:
        ok.append((f, l, line.strip()[:100]))
        continue
    if "asString(" in line or "firstString(" in line:
        ok.append((f, l, line.strip()[:100]))
        continue
    # Local helper fully rewritten — check surrounding context
    if "String(" in line:
        still.append((f, l, "String(", line.strip()[:140]))
        continue
    # No String() — may still coerce via template / + ; inspect nearby
    # For lines that were multi-line expressions, check window
    window = "\n".join(lines[max(0, l - 3) : min(len(lines), l + 2)])
    if "String(" in window and "asString(" not in window and "firstString(" not in window:
        still.append((f, l, "nearby-String", line.strip()[:140]))
        continue
    # If line has neither String nor asString, likely unfixed template/coercion or line shifted
    still.append((f, l, "no-asString", line.strip()[:140]))

print(f"OK-ish: {len(ok)} / {len(issues)}")
print(f"Still suspicious: {len(still)} / {len(issues)}")
c = Counter(f for f, _, _, _ in still)
for f, n in c.most_common():
    print(f"  {n}\t{f}")
print("\nAll still:")
for item in still:
    print(f"{item[0]}:{item[1]} [{item[2]}] {item[3]}")
