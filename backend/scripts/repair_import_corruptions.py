"""Repair 'from module import module.with.dots' corruptions from shim rewrite."""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
SKIP = {".git", "__pycache__", ".cache", "logs"}

PAT = re.compile(
    r"from\s+([\w.]+)\s+import\s+((?:core|middleware|util|monitoring|controllers|models|db)\.[\w.]+)"
)
PAT_REL = re.compile(r"from\s+(\.[\w.]*)\s+import\s+middleware\.(\w+)")


def main() -> None:
    fixed = 0
    for path in BACKEND.rglob("*.py"):
        if any(p in SKIP for p in path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        new = PAT.sub(lambda m: f"from {m.group(1)} import {m.group(2).split('.')[-1]}", text)
        new = PAT_REL.sub(r"from \1 import \2", new)
        if new != text:
            path.write_text(new, encoding="utf-8")
            fixed += 1
            print(f"FIXED {path.relative_to(BACKEND)}")
    print(f"fixed={fixed}")


if __name__ == "__main__":
    main()
