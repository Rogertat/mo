from collections import defaultdict
import re

issues = defaultdict(set)
with open("tmp_sonar_pull/fix_typescript_S6606.txt", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        path, rest = line.split(":", 1)
        lineno, msg = rest.split("|", 1)
        issues[path].add(int(lineno))

stats = defaultdict(int)
examples = defaultdict(list)
multi_or = []
no_or = []

for path, lns in issues.items():
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError as e:
        print("missing", path, e)
        continue
    for ln in sorted(lns):
        if ln - 1 >= len(lines):
            print("OOB", path, ln)
            continue
        s = lines[ln - 1]
        ors = len(re.findall(r"(?<!\?)\|\|(?!\?)", s))
        if ors == 0:
            no_or.append((path, ln, s.strip()[:140]))
        if ors > 1:
            multi_or.append((path, ln, ors, s.strip()[:120]))

        if re.search(r"\|\|\s*([\"'].*?[\"']|\"\")", s):
            key = "or_string"
        elif re.search(r"\|\|\s*\[\]", s):
            key = "or_empty_arr"
        elif re.search(r"\|\|\s*\{\}", s):
            key = "or_empty_obj"
        elif re.search(r"\|\|\s*0\b", s):
            key = "or_zero"
        elif re.search(r"\|\|\s*false\b", s):
            key = "or_false"
        elif "||" in s:
            key = "or_expr"
        else:
            key = "no_or"
        stats[key] += 1
        if len(examples[key]) < 12:
            examples[key].append(f"{path}:{ln}: {s.strip()[:120]}")

print("STATS", dict(stats))
print("multi_or count", len(multi_or))
for e in multi_or[:25]:
    print("MULTI", e)
print("--- no_or ---")
for e in no_or:
    print(e)
print("--- or_expr ---")
for e in examples["or_expr"]:
    print(e)
