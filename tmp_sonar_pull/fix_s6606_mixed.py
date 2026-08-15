"""
Fix illegal mixing of || and ?? (JS/TS SyntaxError) anywhere an expression
level contains both without parentheses separating them.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tmp_sonar_pull"))
from fix_s6606 import (  # noqa: E402
    OR_RE,
    left_operand,
    looks_boolean_operand,
    mask_strings_comments,
)


def find_groups(masked: str, open_ch: str, close_ch: str) -> list[tuple[int, int]]:
    """Return (open_idx, close_idx) for each matching pair at any depth."""
    stack: list[int] = []
    pairs: list[tuple[int, int]] = []
    for i, ch in enumerate(masked):
        if ch == open_ch:
            stack.append(i)
        elif ch == close_ch and stack:
            start = stack.pop()
            pairs.append((start, i))
    return pairs


def segment_has_both(segment: str) -> bool:
    """True if segment contains both || and ?? outside of nested () and []."""
    masked = list(mask_strings_comments(segment))
    # blank nested () and []
    for open_ch, close_ch in (("(", ")"), ("[", "]")):
        stack: list[int] = []
        for i, ch in enumerate(masked):
            if ch == open_ch:
                stack.append(i)
            elif ch == close_ch and stack:
                start = stack.pop()
                # only blank if this pair is nested (stack non-empty after? )
                # blank ALL interiors of () [] in this segment
                for j in range(start + 1, i):
                    masked[j] = " "
    top = "".join(masked)
    return "||" in top and "??" in top


def find_illegal_or_spans(text: str) -> list[tuple[int, int]]:
    """
    Return list of (start, end) for || operators that illegally share an
    expression level with ?? (same for the whole text and each () group).
    """
    masked = mask_strings_comments(text)
    illegal: list[tuple[int, int]] = []

    # Check whole text and every parenthesized / bracketed group
    regions = [(-1, len(text))]  # sentinel: whole text as region with content [0:len)
    for a, b in find_groups(masked, "(", ")"):
        regions.append((a, b))
    for a, b in find_groups(masked, "[", "]"):
        regions.append((a, b))

    seen_ops: set[int] = set()
    for a, b in regions:
        if a < 0:
            segment = text
            offset = 0
            seg_masked = masked
        else:
            # interior
            segment = text[a + 1 : b]
            offset = a + 1
            seg_masked = masked[a + 1 : b]
        if not segment_has_both(segment):
            continue
        # mark every top-level || inside this segment (not nested further)
        # Build local top mask blanking nested () []
        local = list(mask_strings_comments(segment))
        for open_ch, close_ch in (("(", ")"), ("[", "]")):
            stack: list[int] = []
            for i, ch in enumerate(local):
                if ch == open_ch:
                    stack.append(i)
                elif ch == close_ch and stack:
                    start = stack.pop()
                    for j in range(start + 1, i):
                        local[j] = " "
        local_s = "".join(local)
        for m in OR_RE.finditer(local_s):
            if local_s[m.start() : m.end()] != "||":
                continue
            abs_start = offset + m.start()
            if abs_start in seen_ops:
                continue
            seen_ops.add(abs_start)
            illegal.append((abs_start, abs_start + 2))
    return illegal


def fix_text(text: str) -> tuple[str, int]:
    spans = find_illegal_or_spans(text)
    if not spans:
        return text, 0
    chars = list(text)
    changed = 0
    for start, end in sorted(spans, reverse=True):
        lhs = left_operand("".join(chars), start)
        rhs = "".join(chars[end:])
        if looks_boolean_operand(lhs) or rhs.lstrip().startswith("!"):
            # boolean OR mixed with ?? — must parenthesize instead
            # Leave for manual; rare
            continue
        chars[start:end] = list("??")
        changed += 1
    return "".join(chars), changed


def process(path: Path, dry_run: bool) -> int:
    original = path.read_text(encoding="utf-8")
    new, n = fix_text(original)
    if n and not dry_run:
        path.write_text(new, encoding="utf-8")
    return n


def main() -> None:
    dry_run = "--dry-run" in sys.argv
    paths = [
        p
        for p in (ROOT / "frontend").rglob("*")
        if p.suffix in {".ts", ".tsx"} and "node_modules" not in p.parts
    ]
    total = 0
    touched = 0
    for path in sorted(paths):
        n = process(path, dry_run)
        if n:
            touched += 1
            total += n
            print(f"  {n:3d}  {path.relative_to(ROOT).as_posix()}")
    print(f"DRY_RUN={dry_run} files={touched} replacements={total}")

    # verify
    illegal_files = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        spans = find_illegal_or_spans(text)
        # filter boolean skips that remain
        remain = []
        for start, end in spans:
            lhs = left_operand(text, start)
            rhs = text[end:]
            if looks_boolean_operand(lhs) or rhs.lstrip().startswith("!"):
                remain.append((start, text[max(0, start - 40) : start + 40]))
        if remain:
            illegal_files.append((path.as_posix(), remain[:3]))
    print(f"remaining illegal (incl boolean conflicts): {len(illegal_files)}")
    for p, items in illegal_files[:20]:
        print(p)
        for _, snip in items:
            print("   ", repr(snip))


if __name__ == "__main__":
    main()
