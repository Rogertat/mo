import subprocess

issue = set()
for line in open("tmp_sonar_pull/fix_typescript_S6606.txt", encoding="utf-8"):
    line = line.strip()
    if line:
        issue.add(line.split(":")[0].replace("\\", "/"))

changed = subprocess.check_output(
    ["git", "diff", "--name-only", "--", "frontend"], text=True, errors="replace"
).splitlines()
extras = [p.replace("\\", "/") for p in changed if p.replace("\\", "/") not in issue]

or_only = []
has_other = []
no_or = []
for p in extras:
    diff = subprocess.check_output(["git", "diff", "--", p], text=True, errors="replace")
    only_or = True
    has_or_change = False
    for line in diff.splitlines():
        if line.startswith(("+++", "---", "diff", "index", "@@")):
            continue
        if line.startswith(("+", "-")):
            body = line[1:]
            if not body.strip():
                continue
            if "||" in body or "??" in body:
                has_or_change = True
                continue
            only_or = False
    if only_or and has_or_change:
        or_only.append(p)
        print("OR-ONLY", p)
    elif not only_or:
        has_other.append(p)
        print("HAS-OTHER", p)
    else:
        no_or.append(p)
        print("NO-OR", p)

print("or_only", len(or_only), "has_other", len(has_other), "no_or", len(no_or))
