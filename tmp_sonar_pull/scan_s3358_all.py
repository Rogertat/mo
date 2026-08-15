"""Scan all S3358 CSV components for remaining nested ternaries (heuristic)."""
from __future__ import annotations

import csv
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
root = pathlib.Path(__file__).resolve().parents[1]

# Strip string/template literals and comments to reduce false positives
STR_RE = re.compile(
    r'("([^"\\]|\\.)*"|\'([^\'\\]|\\.)*\'|`([^`\\]|\\.)*`|//[^\n]*|/\*.*?\*/)',
    re.DOTALL,
)
NULLISH = re.compile(r"\?\?")
OPT_CHAIN = re.compile(r"\?\.")


def strip_noise(src: str) -> str:
    s = NULLISH.sub("  ", src)
    s = OPT_CHAIN.sub("  ", s)
    s = STR_RE.sub('""', s)
    return s


def find_nested_ternaries(src: str) -> list[tuple[int, str]]:
    """Find lines that look like nested ternary: ? ... : ... ? ... :"""
    cleaned = strip_noise(src)
    lines = cleaned.splitlines()
    hits: list[tuple[int, str]] = []

    # Join with newlines but also scan sliding multi-line windows
    # Pattern: question, then colon, then another question before statement end
    # Avoid matching `cond ? a : b` alone.

    # Multi-line scan with a simple state machine on cleaned text
    i = 0
    n = len(cleaned)
    depth_paren = 0
    depth_brace = 0
    depth_bracket = 0
    tern_stack: list[dict] = []  # each: {phase: 'cond'|'true'|'false', start, q_line, colon_line}

    def line_of(pos: int) -> int:
        return cleaned.count("\n", 0, pos) + 1

    while i < n:
        ch = cleaned[i]
        # skip already-stripped "" strings (tool left empty quotes)
        if ch in "\"'":
            # advance past ""
            quote = ch
            i += 1
            while i < n and cleaned[i] != quote:
                if cleaned[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                i += 1
            i += 1
            continue

        if ch == "(":
            depth_paren += 1
        elif ch == ")":
            depth_paren = max(0, depth_paren - 1)
        elif ch == "{":
            depth_brace += 1
        elif ch == "}":
            depth_brace = max(0, depth_brace - 1)
        elif ch == "[":
            depth_bracket += 1
        elif ch == "]":
            depth_bracket = max(0, depth_bracket - 1)
        elif ch == "?" and (i + 1 >= n or cleaned[i + 1] not in "?."):
            tern_stack.append(
                {
                    "phase": "true",
                    "q_pos": i,
                    "q_line": line_of(i),
                    "colon_pos": None,
                    "paren": depth_paren,
                    "brace": depth_brace,
                    "bracket": depth_bracket,
                }
            )
        elif ch == ":":
            # match innermost ternary awaiting colon at same depth
            for t in reversed(tern_stack):
                if (
                    t["phase"] == "true"
                    and t["paren"] == depth_paren
                    and t["brace"] == depth_brace
                    and t["bracket"] == depth_bracket
                ):
                    t["phase"] = "false"
                    t["colon_pos"] = i
                    break
        elif ch in ";,\n" or (ch == ")" and depth_paren == 0):
            # end of expression — pop completed ternaries; nested if stack>1 active
            pass

        # Detect nesting: if we open a new ? while an outer ternary is in true/false phase
        # at compatible depth, that's nested.
        if ch == "?" and (i + 1 >= n or cleaned[i + 1] not in "?."):
            # just pushed; check if another open ternary exists
            if len(tern_stack) >= 2:
                inner = tern_stack[-1]
                outer = tern_stack[-2]
                # nested if outer still open (true or false phase) and depths allow
                if outer["phase"] in ("true", "false"):
                    # same or deeper paren/brace
                    if (
                        inner["paren"] >= outer["paren"]
                        and inner["brace"] >= outer["brace"]
                    ):
                        ln = inner["q_line"]
                        snip = lines[ln - 1].strip()[:140] if 0 < ln <= len(lines) else ""
                        hits.append((ln, snip))

        # Pop finished ternaries when we leave their depth or hit semicolon
        if ch in ";":
            tern_stack.clear()
        elif ch == ")" :
            # pop ternaries that were at higher paren depth
            tern_stack[:] = [t for t in tern_stack if t["paren"] <= depth_paren]
        elif ch == "}":
            tern_stack[:] = [t for t in tern_stack if t["brace"] <= depth_brace]
        elif ch == "]":
            tern_stack[:] = [t for t in tern_stack if t["bracket"] <= depth_bracket]

        i += 1

    # dedupe by line
    seen = set()
    out = []
    for ln, snip in hits:
        if ln not in seen:
            seen.add(ln)
            out.append((ln, snip))
    return out


by_file: dict[str, list[int]] = {}
with open(root / "tmp_sonar_pull/issues_typescript_S3358.csv", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        by_file.setdefault(row["component"], []).append(int(row["line"]))

total_csv = sum(len(v) for v in by_file.values())
still = []
file_hits = {}

for component in sorted(by_file):
    path = root / component
    if not path.exists():
        still.append((component, 0, "FILE MISSING"))
        continue
    src = path.read_text(encoding="utf-8")
    hits = find_nested_ternaries(src)
    file_hits[component] = hits
    # Also check CSV lines with a window for classic nested pattern
    for csv_line in by_file[component]:
        start = max(0, csv_line - 8)
        end = min(len(src.splitlines()), csv_line + 12)
        window = "\n".join(src.splitlines()[start:end])
        wclean = strip_noise(window)
        # classic: ? ... : ... ?  (with possible newlines)
        if re.search(r"\?[^?]*:[^?]*\?", wclean.replace("\n", " ")):
            # verify it's not two separate ternaries on same window by requiring
            # the second ? appears before a semicolon after first :
            still.append((component, csv_line, src.splitlines()[csv_line - 1].strip()[:120] if csv_line <= len(src.splitlines()) else "?"))

print(f"CSV total issues: {total_csv} across {len(by_file)} files")
print(f"Heuristic window hits near CSV lines: {len(still)}")
for c, ln, snip in still[:80]:
    print(f"  {c}:{ln} :: {snip}")

# Also report state-machine hits in CSV files
sm_total = 0
print("\nState-machine nested ternary hits in CSV files:")
for component, hits in sorted(file_hits.items()):
    if hits:
        sm_total += len(hits)
        print(f"  {component}: {len(hits)} hits")
        for ln, snip in hits[:5]:
            print(f"    L{ln}: {snip}")
print(f"SM total: {sm_total}")
