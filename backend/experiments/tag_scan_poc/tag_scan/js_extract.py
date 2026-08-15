"""Low-level helpers for extracting balanced JS object/array literals."""

from __future__ import annotations

from typing import List, Optional, Tuple


def find_assignment_start(text: str, key: str) -> Optional[int]:
    """Return index of opener after `key:` / `key=` (object or array)."""
    import re

    match = re.search(
        rf"""(?:^|[;,{{\s]){re.escape(key)}\s*[:=]\s*([\[{{])""",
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


def split_top_level_object_entries(object_literal: str) -> List[Tuple[str, str]]:
    """Split `{ "a":{...}, b:{...} }` into (key, value_literal) pairs."""
    import re

    inner = object_literal.strip()
    if not (inner.startswith("{") and inner.endswith("}")):
        return []
    body = inner[1:-1]
    entries: List[Tuple[str, str]] = []
    i = 0
    n = len(body)
    key_re = re.compile(r"""\s*(?:["']([^"']+)["']|([A-Za-z0-9_|.\-]+))\s*:""")

    while i < n:
        match = key_re.match(body, i)
        if not match:
            i += 1
            continue
        key = match.group(1) or match.group(2) or ""
        i = match.end()
        while i < n and body[i].isspace():
            i += 1
        if i >= n:
            break
        if body[i] in "{[":
            value = extract_balanced(body, i)
            if value is None:
                break
            entries.append((key, value))
            i += len(value)
        else:
            # scalar / function / other — take until top-level comma
            start = i
            depth = 0
            in_str: Optional[str] = None
            escape = False
            while i < n:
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
                if ch in "{[(":
                    depth += 1
                elif ch in "}])":
                    depth -= 1
                elif ch == "," and depth == 0:
                    break
                i += 1
            entries.append((key, body[start:i].strip().rstrip(",")))
        while i < n and body[i] in ", \t\r\n":
            i += 1
    return entries
