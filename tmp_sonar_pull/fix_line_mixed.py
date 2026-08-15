"""Recursively find ||/?? mixes on each line and inside () groups on that line."""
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

OR_OR_QQ = re.compile(r"\|\||\?\?")


def local_top_mask(segment: str) -> str:
    masked = list(mask_strings_comments(segment))
    for open_ch, close_ch in (("(", ")"), ("[", "]")):
        stack: list[int] = []
        for i, ch in enumerate(masked):
            if ch == open_ch:
                stack.append(i)
            elif ch == close_ch and stack:
                start = stack.pop()
                for j in range(start + 1, i):
                    masked[j] = " "
    return "".join(masked)


def collect_or_needing_fix(segment: str, base: int = 0) -> list[int]:
    """Return absolute indices of || that share a level with ?? in segment or nested ()."""
    found: list[int] = []
    top = local_top_mask(segment)
    if "||" in top and "??" in top:
        for m in OR_RE.finditer(top):
            found.append(base + m.start())
    # recurse into top-level () groups only
    masked = mask_strings_comments(segment)
    depth = 0
    start = -1
    for i, ch in enumerate(masked):
        if ch == "(":
            if depth == 0:
                start = i
            depth += 1
        elif ch == ")":
            if depth == 0:
                continue
            depth -= 1
            if depth == 0 and start >= 0:
                interior = segment[start + 1 : i]
                found.extend(collect_or_needing_fix(interior, base + start + 1))
                start = -1
    return found


def fix_line(line: str) -> tuple[str, int]:
    idxs = collect_or_needing_fix(line)
    if not idxs:
        return line, 0
    # unique sorted reverse
    chars = list(line)
    changed = 0
    for idx in sorted(set(idxs), reverse=True):
        if "".join(chars[idx : idx + 2]) != "||":
            continue
        lhs = left_operand("".join(chars), idx)
        rhs = "".join(chars[idx + 2 :])
        if looks_boolean_operand(lhs) or rhs.lstrip().startswith("!"):
            continue
        chars[idx : idx + 2] = list("??")
        changed += 1
    return "".join(chars), changed


def main() -> None:
    apply = "--fix" in sys.argv
    total = 0
    samples = []
    for path in sorted((ROOT / "frontend").rglob("*")):
        if path.suffix not in {".ts", ".tsx"} or "node_modules" in path.parts:
            continue
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        file_n = 0
        for i, raw in enumerate(lines):
            if raw.endswith("\r\n"):
                body, nl = raw[:-2], "\r\n"
            elif raw.endswith("\n"):
                body, nl = raw[:-1], "\n"
            else:
                body, nl = raw, ""
            if "||" not in body or "??" not in body:
                continue
            new_body, n = fix_line(body)
            if n:
                if apply:
                    lines[i] = new_body + nl
                file_n += n
                if len(samples) < 30:
                    samples.append(
                        f"{path.relative_to(ROOT).as_posix()}:{i+1}: {body.strip()[:100]} => {new_body.strip()[:100]}"
                    )
        if file_n and apply:
            path.write_text("".join(lines), encoding="utf-8")
        if file_n:
            total += file_n
            print(f"{file_n:3d}  {path.relative_to(ROOT).as_posix()}")
    print("--- samples ---")
    for s in samples:
        print(s)
    print(f"{'APPLIED' if apply else 'DRY'} total={total}")


if __name__ == "__main__":
    main()
