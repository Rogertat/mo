import json
from collections import Counter
from pathlib import Path

issues = []
for p in sorted(Path("tmp_sonar_pull").glob("issues_p*.json")):
    data = json.loads(p.read_text(encoding="utf-8"))
    issues.extend(data.get("issues") or [])

rules = [
    "typescript:S6606",
    "typescript:S6551",
    "typescript:S3735",
    "typescript:S4325",
]

for rule in rules:
    subset = [i for i in issues if i.get("rule") == rule]
    print("===", rule, len(subset), "===")
    by_file: Counter[str] = Counter()
    lines: list[str] = []
    for i in subset:
        comp = i.get("component", "").split(":")[-1]
        by_file[comp] += 1
        msg = (i.get("message") or "")[:120]
        lines.append(f"{comp}:{i.get('line')}|{msg}")
    out = Path("tmp_sonar_pull") / f"fix_{rule.replace(':', '_')}.txt"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("files", len(by_file), "written", out)
    for f, c in by_file.most_common(20):
        print(f"  {c:4d}  {f}")
    print()
