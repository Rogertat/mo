from collections import defaultdict
from pathlib import Path
import re

issues = defaultdict(set)
for line in open("tmp_sonar_pull/fix_typescript_S6606.txt", encoding="utf-8"):
    line = line.strip()
    if not line:
        continue
    path, rest = line.split(":", 1)
    ln, _msg = rest.split("|", 1)
    issues[path].add(int(ln))

still_or = 0
already_qq = 0
no_or = 0
booleanish = 0
samples_still = []
for path, lns in issues.items():
    p = Path(path)
    if not p.exists():
        continue
    lines = p.read_text(encoding="utf-8").splitlines()
    for ln in lns:
        if ln - 1 >= len(lines):
            no_or += 1
            continue
        s = lines[ln - 1]
        if "||" in s:
            bool_like = bool(
                re.search(
                    r"(===|!==|==|!=|!\s*\w|\.includes\(|\.startsWith\(|\.test\()",
                    s,
                )
            )
            has_default = bool(
                re.search(
                    r"""\|\|\s*(['\"`]|\[\]|\{\}|0\b|false\b|null\b|undefined\b)""",
                    s,
                )
            )
            if bool_like and not has_default:
                booleanish += 1
            else:
                still_or += 1
                if len(samples_still) < 40:
                    samples_still.append(f"{path}:{ln}: {s.strip()[:120]}")
        elif "??" in s:
            already_qq += 1
        else:
            no_or += 1

print("flagged still with || (likely defaults/chains):", still_or)
print("flagged boolean-looking || kept:", booleanish)
print("flagged now has ?? :", already_qq)
print("flagged no ||/?? (drift/other):", no_or)
print("--- still samples ---")
for s in samples_still:
    print(s)
