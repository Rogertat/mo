"""Find remaining illegal || / ?? mixes (including inside parentheses)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tmp_sonar_pull"))
from fix_s6606_mixed import find_illegal_or_spans, fix_text  # noqa: E402
from fix_s6606 import looks_boolean_operand, left_operand  # noqa: E402


def main() -> None:
    dry = "--fix" not in sys.argv
    paths = [
        p
        for p in (ROOT / "frontend").rglob("*")
        if p.suffix in {".ts", ".tsx"} and "node_modules" not in p.parts
    ]
    total = 0
    for path in sorted(paths):
        text = path.read_text(encoding="utf-8")
        spans = find_illegal_or_spans(text)
        actionable = []
        for start, end in spans:
            lhs = left_operand(text, start)
            rhs = text[end:]
            if looks_boolean_operand(lhs) or rhs.lstrip().startswith("!"):
                continue
            # Ignore if || and ?? are in distant parts of file: require nearby ??
            window = text[max(0, start - 200) : start + 200]
            if "??" not in window:
                continue
            actionable.append((start, end, text[max(0, start - 30) : start + 50].replace("\n", " ")))
        if not actionable:
            continue
        print(path.relative_to(ROOT).as_posix(), len(actionable))
        for _, _, snip in actionable[:5]:
            print("  ", snip)
        if not dry:
            new, n = fix_text(text)
            # fix_text may still convert distant boolean — instead surgically replace actionable
            chars = list(text)
            n = 0
            for start, end, _ in sorted(actionable, reverse=True):
                chars[start:end] = list("??")
                n += 1
            path.write_text("".join(chars), encoding="utf-8")
            total += n
            print("  fixed", n)
    print("dry" if dry else "applied", "total", total)


if __name__ == "__main__":
    main()
