"""Verify S1192 fixes: flagged literals should appear <3 times as STRING tokens."""
from __future__ import annotations

import ast
import io
import json
import tokenize
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARSED = ROOT / "tmp_sonar_pull" / "s1192_parsed.json"


def string_token_value(tok_string: str) -> str | None:
    try:
        node = ast.parse(tok_string, mode="eval")
        if isinstance(node.body, ast.Constant) and isinstance(node.body.value, str):
            return node.body.value
    except Exception:
        return None
    return None


def count_string_literals(source: str) -> Counter:
    counts: Counter = Counter()
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError:
        return counts
    for tok in tokens:
        if tok.type != tokenize.STRING:
            continue
        i = 0
        while i < len(tok.string) and tok.string[i] in "rRuUfFbB":
            i += 1
        prefix = tok.string[:i]
        if "f" in prefix.lower():
            continue
        # skip RHS of NAME = "..." constant definitions at column 0
        if tok.start[1] == 0 or tok.line[: tok.start[1]].strip() == "":
            line = tok.line
            if line.lstrip().split("=", 1)[0].strip().isidentifier() and line.lstrip().split("=", 1)[0].strip().isupper():
                # still count? Sonar counts definition too typically... 
                # For leftover check: Sonar counts ALL occurrences including the constant definition's RHS.
                # After fix, occurrences should be: 1 definition + 0 usages as literals = 1 total string token
                # So leftover if count >= 3 still.
                pass
        val = string_token_value(tok.string)
        if val is not None:
            counts[val] += 1
    return counts


def main() -> None:
    rows = json.loads(PARSED.read_text(encoding="utf-8"))
    by_file: dict[str, list] = defaultdict(list)
    for r in rows:
        by_file[r["file"]].append(r)

    remaining = []
    fixed = 0
    missing_files = 0
    for path, issues in by_file.items():
        p = ROOT / path
        if not p.exists():
            missing_files += 1
            continue
        source = p.read_text(encoding="utf-8")
        counts = count_string_literals(source)
        for issue in issues:
            lit = issue.get("literal")
            # recover from source line if needed
            line = issue.get("line") or 1
            lines = source.splitlines()
            if lit not in counts or (lit and lit.startswith("?")):
                # try resolve from line
                if 1 <= line <= len(lines):
                    try:
                        toks = list(tokenize.generate_tokens(io.StringIO(lines[line - 1] + "\n").readline))
                        for t in toks:
                            if t.type == tokenize.STRING:
                                v = string_token_value(t.string)
                                if v:
                                    lit = v
                                    break
                    except tokenize.TokenError:
                        pass
            c = counts.get(lit or "", 0)
            if c >= 3:
                remaining.append((path, lit, c, issue.get("count")))
            else:
                fixed += 1

    print(f"fixed_issues={fixed} remaining={len(remaining)} missing_files={missing_files}")
    for path, lit, c, orig in remaining[:40]:
        print(f"  REMAIN {path}: count={c} orig={orig} lit={lit!r}"[:160])


if __name__ == "__main__":
    main()
