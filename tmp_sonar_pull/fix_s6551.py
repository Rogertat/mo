#!/usr/bin/env python3
"""Fix typescript:S6551 (no-base-to-string) at listed Sonar sites."""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISSUE_FILE = Path(__file__).resolve().parent / "fix_typescript_S6551.txt"
IMPORT_LINE = 'import { asString, firstString } from "@/lib/as-string"\n'
IMPORT_AS_ONLY = 'import { asString } from "@/lib/as-string"\n'

# Match String(<expr>) — non-greedy, balanced enough for our call sites
STRING_CALL = re.compile(r"String\(([^()]*?(?:\([^()]*\)[^()]*)*)\)")


def parse_issues() -> dict[str, set[int]]:
    by_file: dict[str, set[int]] = defaultdict(set)
    for raw in ISSUE_FILE.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or "|" not in raw:
            continue
        loc, _msg = raw.split("|", 1)
        file_part, line_s = loc.rsplit(":", 1)
        by_file[file_part.replace("\\", "/")].add(int(line_s))
    return by_file


def strip_empty_fallback(expr: str) -> str:
    expr = expr.strip()
    # Remove trailing || "" / || '' / ?? "" / ?? ''
    expr = re.sub(r"""\s*(\|\||\?\?)\s*['"]{2}\s*$""", "", expr)
    return expr.strip()


def split_or_chain(expr: str) -> list[str]:
    """Split a || / ?? chain into parts (no nested parens expected in our sites)."""
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    i = 0
    while i < len(expr):
        ch = expr[i]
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
    part = part.strip()
    return bool(re.fullmatch(r"""['"](?:\\.|[^'\\"])*['"]""", part))


def rewrite_string_call(inner: str) -> str | None:
    """Return replacement expression for String(inner), or None if leave alone."""
    inner = inner.strip()
    if not inner:
        return '""'

    # String(value) / String(raw) / String(error) simple identifier
    cleaned = strip_empty_fallback(inner)
    parts = split_or_chain(cleaned)

    # Drop empty-string literals from chain (already stripped trailing; also mid-chain)
    parts = [p for p in parts if not (is_string_literal(p) and p.strip("'\"") == "")]

    if not parts:
        return '""'

    # Keep non-empty string literal fallbacks (e.g. "heal", "<Label>")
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
        args = ", ".join(non_literals)
        core = f"firstString({args})"

    if literal_fallback is not None:
        return f"{core} || {literal_fallback}"
    return core


def rewrite_line(line: str) -> tuple[str, bool, bool]:
    """Returns (new_line, changed, uses_first_string)."""
    uses_first = False
    changed = False

    def repl(m: re.Match[str]) -> str:
        nonlocal uses_first, changed
        inner = m.group(1)
        # Skip String() on already-narrowed strings / asString results — still rewrite unknowns
        replacement = rewrite_string_call(inner)
        if replacement is None:
            return m.group(0)
        if "firstString(" in replacement:
            uses_first = True
        changed = True
        return replacement

    # Only rewrite String(...) on the line
    if "String(" not in line:
        return line, False, False

    new_line = STRING_CALL.sub(repl, line)

    # Collapse .trim() after asString/firstString (helper already trims strings)
    # asString(x).trim() -> asString(x)
    # firstString(...).trim() -> firstString(...)
    collapsed = re.sub(
        r"\b(asString|firstString)\(([^()]*(?:\([^()]*\)[^()]*)*)\)\.trim\(\)",
        r"\1(\2)",
        new_line,
    )
    if collapsed != new_line:
        new_line = collapsed
        changed = True

    return new_line, changed, uses_first


def ensure_import(text: str, need_first: bool) -> str:
    if "from \"@/lib/as-string\"" in text or "from '@/lib/as-string'" in text:
        # Upgrade import if needed
        if need_first and "firstString" not in text.split("from \"@/lib/as-string\"")[0][-80:]:
            text = re.sub(
                r'import\s*\{\s*asString\s*\}\s*from\s*"@/lib/as-string"',
                'import { asString, firstString } from "@/lib/as-string"',
                text,
                count=1,
            )
        return text

    import_stmt = IMPORT_LINE if need_first else IMPORT_AS_ONLY

    # Prefer after existing imports
    lines = text.splitlines(keepends=True)
    last_import = -1
    for i, ln in enumerate(lines):
        if ln.startswith("import ") or ln.startswith("import\t"):
            last_import = i
        elif last_import >= 0 and ln.strip() == "":
            # keep scanning contiguous import block
            continue
        elif last_import >= 0 and not ln.startswith("import "):
            break
    if last_import >= 0:
        lines.insert(last_import + 1, import_stmt)
    else:
        lines.insert(0, import_stmt)
    return "".join(lines)


def fix_local_as_string_helper(text: str) -> tuple[str, bool]:
    """Replace unsafe local asString bodies that call String(value)."""
    pattern = re.compile(
        r"function asString\(value: unknown\): string \{\n"
        r"  return value == null \? \"\" : String\(value\)\.trim\(\)\n"
        r"\}",
        re.MULTILINE,
    )
    safe = (
        "function asString(value: unknown): string {\n"
        "  if (typeof value === \"string\") return value.trim()\n"
        "  if (typeof value === \"number\" || typeof value === \"boolean\") return String(value)\n"
        "  if (typeof value === \"bigint\") return value.toString()\n"
        "  return \"\"\n"
        "}"
    )
    new_text, n = pattern.subn(safe, text)
    # Also semicolon variant
    pattern2 = re.compile(
        r"function asString\(value: unknown\): string \{\n"
        r"  return value == null \? \"\" : String\(value\)\.trim\(\);\n"
        r"\}",
        re.MULTILINE,
    )
    safe2 = (
        "function asString(value: unknown): string {\n"
        "  if (typeof value === \"string\") return value.trim();\n"
        "  if (typeof value === \"number\" || typeof value === \"boolean\") return String(value);\n"
        "  if (typeof value === \"bigint\") return value.toString();\n"
        "  return \"\";\n"
        "}"
    )
    new_text, n2 = pattern2.subn(safe2, new_text)
    return new_text, (n + n2) > 0


def fix_file(rel_path: str, lines_to_fix: set[int]) -> tuple[int, bool]:
    path = ROOT / rel_path
    if not path.exists():
        print(f"MISSING {rel_path}", file=sys.stderr)
        return 0, False

    original = path.read_text(encoding="utf-8")
    text = original
    text, helper_fixed = fix_local_as_string_helper(text)

    file_lines = text.splitlines(keepends=True)
    changed_count = 0
    need_first = False
    need_import = False

    for line_no in sorted(lines_to_fix):
        idx = line_no - 1
        if idx < 0 or idx >= len(file_lines):
            print(f"  BAD LINE {rel_path}:{line_no}", file=sys.stderr)
            continue
        old = file_lines[idx]
        new, changed, uses_first = rewrite_line(old.rstrip("\r\n"))
        # preserve newline style
        nl = "\r\n" if old.endswith("\r\n") else "\n" if old.endswith("\n") else ""
        if changed and new + nl != old:
            file_lines[idx] = new + nl
            changed_count += 1
            need_import = True
            if uses_first:
                need_first = True
        elif "String(" in old and line_no in lines_to_fix:
            # Manual patterns not matching String() — try pick-helper patterns
            pass

    text = "".join(file_lines)

    # Special-case: pick helpers that do String(value).trim() on flagged lines
    text2, pick_n = fix_pick_helpers(text, lines_to_fix)
    if pick_n:
        text = text2
        changed_count += pick_n
        need_import = True

    if need_import:
        text = ensure_import(text, need_first)

    if helper_fixed:
        changed_count += 1

    if text != original:
        path.write_text(text, encoding="utf-8", newline="")
        return changed_count, True
    return 0, False


def fix_pick_helpers(text: str, lines_to_fix: set[int]) -> tuple[str, int]:
    """Rewrite pick/firstNonEmpty helpers that String() unknown schema values."""
    n = 0
    # Pattern A: if (value != null && String(value).trim()) return String(value).trim()
    # or return String(value)
    patterns = [
        (
            re.compile(
                r"const value = schema\[key\]\n"
                r"    if \(value != null && String\(value\)\.trim\(\)\) \{\n"
                r"      return String\(value\)\.trim\(\)\n"
                r"    \}"
            ),
            "const value = schema[key]\n"
            "    const text = asString(value)\n"
            "    if (text) {\n"
            "      return text\n"
            "    }",
        ),
        (
            re.compile(
                r"const value = schema\[key\];\n"
                r"    if \(value != null && String\(value\)\.trim\(\)\) \{\n"
                r"      return String\(value\)\.trim\(\);\n"
                r"    \}"
            ),
            "const value = schema[key];\n"
            "    const text = asString(value);\n"
            "    if (text) {\n"
            "      return text;\n"
            "    }",
        ),
        (
            re.compile(
                r"const value = schema\[key\];\n"
                r"      if \(value != null && String\(value\)\.trim\(\)\) return String\(value\)\.trim\(\);"
            ),
            "const value = schema[key];\n"
            "      const text = asString(value);\n"
            "      if (text) return text;",
        ),
        (
            re.compile(
                r"const value = schema\[key\]\n"
                r"      if \(value != null && String\(value\)\.trim\(\)\) return String\(value\)\.trim\(\)"
            ),
            "const value = schema[key]\n"
            "      const text = asString(value)\n"
            "      if (text) return text",
        ),
        (
            re.compile(
                r"const value = raw\[key\];\n"
                r"      if \(value != null && String\(value\)\.trim\(\)\) return String\(value\);"
            ),
            "const value = raw[key];\n"
            "      const text = asString(value);\n"
            "      if (text) return text;",
        ),
        (
            re.compile(
                r"const value = raw\[key\]\n"
                r"      if \(value != null && String\(value\)\.trim\(\)\) return String\(value\)"
            ),
            "const value = raw[key]\n"
            "      const text = asString(value)\n"
            "      if (text) return text",
        ),
    ]
    for pat, repl in patterns:
        text, count = pat.subn(repl, text)
        n += count

    # normalizeAdobeImsHost / similar: const value = String(raw || "").trim() || DEFAULT
    text, c = re.subn(
        r'const value = String\(raw \|\| ""\)\.trim\(\) \|\| DEFAULT_ADOBE_IMS_HOST',
        'const value = asString(raw) || DEFAULT_ADOBE_IMS_HOST',
        text,
    )
    n += c

    return text, n


def main() -> int:
    issues = parse_issues()
    total_files = 0
    total_changes = 0
    unchanged: list[str] = []

    for rel, line_set in sorted(issues.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        count, wrote = fix_file(rel, line_set)
        if wrote:
            total_files += 1
            total_changes += count
            print(f"OK {rel}: ~{count} edits ({len(line_set)} findings)")
        else:
            unchanged.append(f"{rel} ({len(line_set)} findings @ {sorted(line_set)})")

    print(f"\nUpdated {total_files} files, ~{total_changes} line edits")
    if unchanged:
        print(f"\nUnchanged ({len(unchanged)}):")
        for u in unchanged:
            print(f"  {u}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
