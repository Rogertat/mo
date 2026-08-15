"""Low-level helpers for extracting balanced JS object/array literals."""

from __future__ import annotations

import re
from typing import List, Optional, Tuple


def find_assignment_start(text: str, key: str) -> Optional[int]:
    """Return index of opener after `key:` / `key=` (object or array)."""
    match = re.search(
        rf"""(?:^|[;,{{\s])["']?{re.escape(key)}["']?\s*[:=]\s*([\[{{])""",
        text,
        re.MULTILINE,
    )
    if not match:
        return None
    return match.start(1)


def extract_balanced(text: str, start: int) -> Optional[str]:
    """Extract a balanced `{...}` or `[...]` starting at *start*."""
    if start < 0 or start >= len(text):
        return None
    opener = text[start]
    if opener not in "{[":
        return None
    closer = "}" if opener == "{" else "]"
    depth = 0
    in_str: Optional[str] = None
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"'):
            in_str = ch
            continue
        if ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None


def split_top_level_objects(array_literal: str) -> List[str]:
    """Split `[ {...}, {...} ]` into object literal strings."""
    inner = array_literal.strip()
    if not (inner.startswith("[") and inner.endswith("]")):
        return []
    body = inner[1:-1]
    objects: List[str] = []
    depth = 0
    in_str: Optional[str] = None
    escape = False
    start: Optional[int] = None
    for i, ch in enumerate(body):
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"'):
            in_str = ch
            continue
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                objects.append(body[start : i + 1])
                start = None
    return objects


def split_top_level_array_items(array_literal: str) -> List[str]:
    """Split a top-level `[a,b,[c,d]]` into item literals (objects or nested arrays)."""
    inner = array_literal.strip()
    if not (inner.startswith("[") and inner.endswith("]")):
        return []
    body = inner[1:-1]
    items: List[str] = []
    depth = 0
    in_str: Optional[str] = None
    escape = False
    start = 0
    i = 0
    while i < len(body):
        ch = body[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in ("'", '"'):
            in_str = ch
            i += 1
            continue
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
        elif ch == "," and depth == 0:
            item = body[start:i].strip()
            if item:
                items.append(item)
            start = i + 1
        i += 1
    tail = body[start:].strip()
    if tail:
        items.append(tail)
    return items
