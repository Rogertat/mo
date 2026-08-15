#!/usr/bin/env python3
"""Approximate Sonar TS S3776 cognitive complexity for ranking leftovers."""
from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FN_PATTERNS = [
    re.compile(r"^(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(", re.M),
    re.compile(
        r"^(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s*)?\([^)]*\)\s*(?::\s*[^=]+)?=>\s*\{",
        re.M,
    ),
    re.compile(r"^(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s+)?function\s*\(", re.M),
    re.compile(r"^(?:export\s+)?default\s+function\s+(\w+)\s*\(", re.M),
]


def find_functions(src: str) -> list[tuple[int, str, int]]:
    hits: list[tuple[int, str, int]] = []
    for p in FN_PATTERNS:
        for m in p.finditer(src):
            hits.append((m.start(), m.group(1), m.end()))
    hits.sort()
    return hits


def extract_body(src: str, start_paren_end: int) -> tuple[int | None, int | None]:
    i = start_paren_end
    while i < len(src) and src[i] != "{":
        if src[i] == "=" and i + 1 < len(src) and src[i + 1] == ">":
            j = i
            while j < len(src) and src[j] != "{":
                j += 1
            i = j
            break
        i += 1
    if i >= len(src) or src[i] != "{":
        return None, None
    depth = 0
    in_str = None
    escape = False
    for j in range(i, len(src)):
        c = src[j]
        if in_str:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == in_str:
                in_str = None
            continue
        if c in ("\"", "'", "`"):
            in_str = c
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i, j
    return None, None


def complexity(body: str) -> int:
    """Heuristic close to Sonar: +1+nest for structural; +1 for &&/||/??/ternary."""
    body = re.sub(r"//.*?$", "", body, flags=re.M)
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    score = 0
    nest = 0
    i = 0
    in_str = None
    escape = False
    # Brace nesting for blocks is imperfect vs Sonar (which nests control structures only).
    # Use control-structure nesting stack instead.
    ctrl_nest = 0
    brace_stack: list[str] = []  # 'ctrl' | 'other'

    while i < len(body):
        c = body[i]
        if in_str:
            if escape:
                escape = False
            elif c == "\\":
                escape = True
            elif c == in_str:
                in_str = None
            i += 1
            continue
        if c in ("\"", "'", "`"):
            in_str = c
            i += 1
            continue

        if body[i : i + 2] in ("&&", "||", "??"):
            score += 1
            i += 2
            continue

        if c == "?" and i + 1 < len(body) and body[i + 1] not in ("?", "."):
            score += 1 + ctrl_nest
            i += 1
            continue

        m = re.match(r"\b(else\s+if|if|for|while|do|switch|case|catch)\b", body[i:])
        if m:
            kw = re.sub(r"\s+", " ", m.group(1))
            score += 1 + ctrl_nest
            # look ahead for following {
            j = i + len(m.group(0))
            while j < len(body) and body[j] in " \t\r\n":
                j += 1
            # for if/for/while/catch/switch: increase nest when body opens
            if kw in ("if", "else if", "for", "while", "do", "switch", "catch"):
                # mark pending nest increase on next {
                brace_stack.append("pending_ctrl")
            i += len(m.group(0))
            continue

        if c == "{":
            if brace_stack and brace_stack[-1] == "pending_ctrl":
                brace_stack[-1] = "ctrl"
                ctrl_nest += 1
            else:
                brace_stack.append("other")
            i += 1
            continue
        if c == "}":
            if brace_stack:
                kind = brace_stack.pop()
                if kind == "ctrl":
                    ctrl_nest = max(0, ctrl_nest - 1)
                elif kind == "pending_ctrl":
                    pass
            i += 1
            continue

        i += 1
    return score


def main() -> None:
    files: list[str] = []
    with open(ROOT / "tmp_sonar_pull" / "issues_typescript_S3776.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            files.append(row["component"])
    files = sorted(set(files))

    results: list[tuple[int, str, str, int]] = []
    for rel in files:
        path = ROOT / rel
        if not path.exists():
            print(f"MISSING {rel}")
            continue
        src = path.read_text(encoding="utf-8")
        seen_starts: set[int] = set()
        for start, name, end in find_functions(src):
            if start in seen_starts:
                continue
            seen_starts.add(start)
            b0, b1 = extract_body(src, end)
            if b0 is None:
                continue
            body = src[b0 : b1 + 1]
            cc = complexity(body)
            if cc > 15:
                line = src[:start].count("\n") + 1
                results.append((cc, rel, name, line))

    results.sort(reverse=True)
    print(f"Functions over 15 (approx): {len(results)}")
    by_file: dict[str, int] = {}
    for cc, rel, name, line in results:
        by_file[rel] = by_file.get(rel, 0) + 1
        print(f"  CC~{cc:3d}  {rel}:{line}  {name}")
    print("--- by file ---")
    for rel, n in sorted(by_file.items(), key=lambda x: -x[1]):
        print(f"  {n:2d}  {rel}")


if __name__ == "__main__":
    main()
