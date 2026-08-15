"""Fix || defaults inside template ${} expressions that the main pass missed."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Only touch issue-list files
files = set()
for line in open(ROOT / "tmp_sonar_pull/fix_typescript_S6606.txt", encoding="utf-8"):
    line = line.strip()
    if line:
        files.add(line.split(":")[0])

OR_IN_DEFAULT = re.compile(
    r"""\|\|(?=\s*(?:['\"`]|\[\]|\{\}|0\b|false\b|null\b|undefined\b))"""
)


def fix_template_exprs(text: str) -> tuple[str, int]:
    """Replace safe || defaults inside ${...} of template literals."""
    chars = list(text)
    i = 0
    n = len(text)
    changed = 0
    while i < n:
        if text[i] == "`":
            i += 1
            while i < n:
                if text[i] == "\\":
                    i += 2
                    continue
                if text[i] == "`":
                    i += 1
                    break
                if text[i] == "$" and i + 1 < n and text[i + 1] == "{":
                    # find matching }
                    start = i + 2
                    depth = 1
                    j = start
                    while j < n and depth:
                        if text[j] in "'\"`":
                            q = text[j]
                            j += 1
                            while j < n:
                                if text[j] == "\\":
                                    j += 2
                                    continue
                                if text[j] == q:
                                    j += 1
                                    break
                                j += 1
                            continue
                        if text[j] == "{":
                            depth += 1
                        elif text[j] == "}":
                            depth -= 1
                        j += 1
                    end = j - 1  # position of closing }
                    expr = "".join(chars[start:end])
                    new_expr, c = OR_IN_DEFAULT.subn("??", expr)
                    # also replace a || b || 'x' chains ending in literal: convert all || before literal
                    # simple: any || followed later by literal default in expr — convert all || to ??
                    if "||" in new_expr and re.search(
                        r"""\|\|\s*(?:['\"`]|\[\]|\{\}|0\b|false\b|null\b|undefined\b)""",
                        new_expr,
                    ):
                        new_expr2 = re.sub(r"(?<!\?)\|\|(?!\?)", "??", new_expr)
                        c = new_expr.count("||")  # rough
                        new_expr = new_expr2
                    if new_expr != expr:
                        chars[start:end] = list(new_expr)
                        changed += 1
                    i = start + len(new_expr) + 1  # after }
                    continue
                i += 1
            continue
        i += 1
    return "".join(chars), changed


def main() -> None:
    total = 0
    for rel in sorted(files):
        path = ROOT / rel
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        new, n = fix_template_exprs(text)
        if n:
            path.write_text(new, encoding="utf-8")
            total += n
            print(f"  {n:3d}  {rel}")
    print(f"template fixes: {total}")


if __name__ == "__main__":
    main()
