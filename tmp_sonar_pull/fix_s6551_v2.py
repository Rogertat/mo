#!/usr/bin/env python3
"""S6551 v2: repair broken imports + replace remaining String()/coercions."""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISSUE_FILE = Path(__file__).resolve().parent / "fix_typescript_S6551.txt"


def parse_issues() -> dict[str, list[str]]:
    """file -> list of flagged expressions (from Sonar message)."""
    by_file: dict[str, list[str]] = defaultdict(list)
    for raw in ISSUE_FILE.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or "|" not in raw:
            continue
        loc, msg = raw.split("|", 1)
        file_part, _line = loc.rsplit(":", 1)
        file_part = file_part.replace("\\", "/")
        m = re.match(r"'(.+?)' will use", msg)
        if m:
            by_file[file_part].append(m.group(1))
        else:
            by_file[file_part].append("")
    return by_file


def fix_broken_imports(text: str) -> str:
    """Move as-string import that was wrongly inserted inside another import { }."""
    # Pattern: import {\nimport { asString... } from "...as-string"\n  rest
    pattern = re.compile(
        r"import \{\n"
        r"import \{ ([^}]+) \} from \"@/lib/as-string\"\n"
        r"((?:.*\n)*?)\} from ",
        re.MULTILINE,
    )

    def repl(m: re.Match[str]) -> str:
        as_imp = m.group(1).strip()
        rest = m.group(2)
        return (
            f'import {{ {as_imp} }} from "@/lib/as-string"\n'
            f"import {{\n"
            f"{rest}}} from "
        )

    prev = None
    while prev != text:
        prev = text
        text = pattern.sub(repl, text, count=1)
    return text


def find_string_calls(text: str) -> list[tuple[int, int, str]]:
    """Return list of (start, end, inner) for String(...) with balanced parens."""
    results: list[tuple[int, int, str]] = []
    i = 0
    while True:
        j = text.find("String(", i)
        if j < 0:
            break
        # skip asString / firstString
        before = text[max(0, j - 10) : j]
        if before.endswith("as") or before.endswith("first"):
            i = j + 7
            continue
        # also skip IdentifierString( etc — require word boundary
        if j > 0 and (text[j - 1].isalnum() or text[j - 1] == "_"):
            i = j + 7
            continue
        start_inner = j + len("String(")
        depth = 1
        k = start_inner
        while k < len(text) and depth:
            ch = text[k]
            if ch in ("'", '"', "`"):
                quote = ch
                k += 1
                while k < len(text):
                    if text[k] == "\\":
                        k += 2
                        continue
                    if text[k] == quote:
                        k += 1
                        break
                    k += 1
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    inner = text[start_inner:k]
                    results.append((j, k + 1, inner))
                    i = k + 1
                    break
            k += 1
        else:
            i = j + 7
    return results


def strip_empty_fallback(expr: str) -> str:
    return re.sub(r"""\s*(\|\||\?\?)\s*['"]{2}\s*$""", "", expr.strip()).strip()


def split_or_chain(expr: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    i = 0
    in_str: str | None = None
    while i < len(expr):
        ch = expr[i]
        if in_str:
            buf.append(ch)
            if ch == "\\" and i + 1 < len(expr):
                buf.append(expr[i + 1])
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch in ("'", '"', "`"):
            in_str = ch
            buf.append(ch)
            i += 1
            continue
        if ch in "([{":
            depth += 1
            buf.append(ch)
            i += 1
            continue
        if ch in ")]}":
            depth = max(0, depth - 1)
            buf.append(ch)
            i += 1
            continue
        if depth == 0 and expr.startswith("||", i):
            parts.append("".join(buf).strip())
            buf = []
            i += 2
            continue
        if depth == 0 and expr.startswith("??", i):
            parts.append("".join(buf).strip())
            buf = []
            i += 2
            continue
        buf.append(ch)
        i += 1
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def is_string_literal(part: str) -> bool:
    return bool(re.fullmatch(r"""['"](?:\\.|[^'\\"])*['"]""", part.strip()))


def rewrite_inner(inner: str) -> str | None:
    cleaned = strip_empty_fallback(inner)
    # Collapse whitespace for chain split but keep original parts from cleaned
    # Normalize newlines/indent inside
    flat = re.sub(r"\s+", " ", cleaned).strip()
    parts = split_or_chain(flat)
    parts = [p for p in parts if not (is_string_literal(p) and p.strip("'\"") == "")]
    if not parts:
        return '""'

    literal_fallback = None
    non_literals: list[str] = []
    for p in parts:
        if is_string_literal(p):
            if literal_fallback is None:
                literal_fallback = p
        else:
            non_literals.append(p)

    if not non_literals:
        return literal_fallback if literal_fallback is not None else '""'

    if len(non_literals) == 1:
        core = f"asString({non_literals[0]})"
    else:
        core = f"firstString({', '.join(non_literals)})"

    if literal_fallback is not None:
        return f"{core} || {literal_fallback}"
    return core


def should_rewrite(inner: str, flagged_exprs: list[str]) -> bool:
    """Rewrite if looks like unknown coercion or matches a flagged expression."""
    flat = re.sub(r"\s+", " ", inner).strip()
    # Always rewrite empty-fallback patterns (classic S6551 sites)
    if re.search(r"""(\|\||\?\?)\s*['"]{2}""", flat):
        return True
    # Simple identifier / property access (value, raw, sub, error, toolRaw, ...)
    if re.fullmatch(r"[A-Za-z_][\w.?]*", flat):
        return True
    # Match against flagged expressions (normalized)
    for expr in flagged_exprs:
        if not expr:
            continue
        eflat = re.sub(r"\s+", " ", expr.replace("\\u0010", " ")).strip()
        # Compare without trailing || ""
        ecore = strip_empty_fallback(eflat)
        icore = strip_empty_fallback(flat)
        if ecore and (ecore in icore or icore in ecore or ecore == icore):
            return True
    # schema/meta/row/record unknown access with || or ??
    if re.search(r"\b(schema|meta|row|record|item|it|config|completion|manifest|proof|creds|coverage|audit|body|state|historyItem|rule|de|push|technical|direct|cache|o|v|val|key|raw|value|toolRaw|status|outcome)\b", flat):
        if "||" in flat or "??" in flat or "?" in flat or "." in flat:
            return True
    return False


def collapse_trim_after_helper(text: str) -> str:
    # asString(x).trim() / firstString(...).trim()
    prev = None
    while prev != text:
        prev = text
        text = re.sub(
            r"\b(asString|firstString)\(([^()]*(?:\([^()]*\)[^()]*)*)\)\.trim\(\)",
            r"\1(\2)",
            text,
        )
    return text


def ensure_import(text: str, need_first: bool) -> str:
    if 'from "@/lib/as-string"' in text or "from '@/lib/as-string'" in text:
        if need_first:
            text = re.sub(
                r'import\s*\{\s*asString\s*\}\s*from\s*"@/lib/as-string"',
                'import { asString, firstString } from "@/lib/as-string"',
                text,
            )
        return text
    stmt = (
        'import { asString, firstString } from "@/lib/as-string"\n'
        if need_first
        else 'import { asString } from "@/lib/as-string"\n'
    )
    # Insert before first import or at top
    m = re.search(r"^import\s", text, re.MULTILINE)
    if m:
        return text[: m.start()] + stmt + text[m.start() :]
    return stmt + text


def fix_pick_and_helpers(text: str) -> tuple[str, bool]:
    changed = False
    replacements = [
        (
            re.compile(
                r"if \(value != null && String\(value\)\.trim\(\)\) \{\n"
                r"(\s*)return String\(value\)\.trim\(\)\n"
                r"(\s*)\}"
            ),
            r"const text = asString(value)\n\1if (text) {\n\1  return text\n\2}",
        ),
        (
            re.compile(
                r"if \(value != null && String\(value\)\.trim\(\)\) \{\n"
                r"(\s*)return String\(value\)\.trim\(\);\n"
                r"(\s*)\}"
            ),
            r"const text = asString(value);\n\1if (text) {\n\1  return text;\n\2}",
        ),
        (
            re.compile(
                r"if \(value != null && String\(value\)\.trim\(\)\) return String\(value\)\.trim\(\);"
            ),
            "const text = asString(value);\n      if (text) return text;",
        ),
        (
            re.compile(
                r"if \(value != null && String\(value\)\.trim\(\)\) return String\(value\)\.trim\(\)"
            ),
            "const text = asString(value)\n      if (text) return text",
        ),
        (
            re.compile(
                r"if \(value != null && String\(value\)\.trim\(\)\) return String\(value\);"
            ),
            "const text = asString(value);\n      if (text) return text;",
        ),
        (
            re.compile(
                r"if \(value != null && String\(value\)\.trim\(\)\) return String\(value\)"
            ),
            "const text = asString(value)\n      if (text) return text",
        ),
    ]
    for pat, repl in replacements:
        text2, n = pat.subn(repl, text)
        if n:
            text = text2
            changed = True
    return text, changed


def process_file(rel: str, flagged_exprs: list[str]) -> bool:
    path = ROOT / rel
    if not path.exists():
        print(f"MISSING {rel}", file=sys.stderr)
        return False
    original = path.read_text(encoding="utf-8")
    text = fix_broken_imports(original)
    text, _ = fix_pick_and_helpers(text)

    calls = find_string_calls(text)
    # rewrite from end to start
    need_first = "firstString" in text
    any_change = text != original
    for start, end, inner in reversed(calls):
        if not should_rewrite(inner, flagged_exprs):
            continue
        replacement = rewrite_inner(inner)
        if replacement is None:
            continue
        if replacement == text[start:end]:
            continue
        if "firstString(" in replacement:
            need_first = True
        text = text[:start] + replacement + text[end:]
        any_change = True

    text = collapse_trim_after_helper(text)
    if "asString(" in text or "firstString(" in text:
        text = ensure_import(text, need_first)
        # Fix again if ensure_import somehow nested (shouldn't)
        text = fix_broken_imports(text)

    if text != original:
        path.write_text(text, encoding="utf-8", newline="")
        return True
    return False


def main() -> int:
    issues = parse_issues()
    updated = 0
    for rel, exprs in sorted(issues.items()):
        if process_file(rel, exprs):
            updated += 1
            print(f"OK {rel}")
        else:
            print(f"-- {rel}")
    print(f"\nUpdated {updated}/{len(issues)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
