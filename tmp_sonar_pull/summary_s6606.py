from pathlib import Path
import subprocess

issue_files = set()
for line in open("tmp_sonar_pull/fix_typescript_S6606.txt", encoding="utf-8"):
    line = line.strip()
    if line:
        issue_files.add(line.split(":")[0].replace("\\", "/"))

diff = subprocess.check_output(
    ["git", "diff", "--name-only", "--", "frontend"], text=True, errors="replace"
)
changed = [p.replace("\\", "/") for p in diff.splitlines() if p.strip()]
in_issue = [p for p in changed if p in issue_files]
extra = [p for p in changed if p not in issue_files]

print("issue list files:", len(issue_files))
print("changed frontend files:", len(changed))
print("changed that were in issue list:", len(in_issue))
print("changed outside issue list:", len(extra))
for p in extra[:30]:
    print("  EXTRA", p)

# top files by ||->?? approx from issue list
from collections import Counter
c = Counter()
for p in in_issue:
    try:
        # can't easily count; use git diff numstat
        pass
    except Exception:
        pass

num = subprocess.check_output(
    ["git", "diff", "--numstat", "--"] + sorted(in_issue),
    text=True,
    errors="replace",
)
rows = []
for line in num.splitlines():
    parts = line.split("\t")
    if len(parts) < 3:
        continue
    try:
        a, b = int(parts[0]), int(parts[1])
    except ValueError:
        continue
    rows.append((a + b, parts[2].replace("\\", "/"), a, b))
rows.sort(reverse=True)
print("top churn among issue files:")
for total, path, a, b in rows[:15]:
    print(f"  {a:4d}+/{b:4d}-  {path}")
