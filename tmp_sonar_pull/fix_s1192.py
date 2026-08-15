"""Fix python:S1192 by extracting duplicated string literals to module constants.

Uses tokenize so only STRING tokens are replaced.
Constants are inserted immediately after the last top-level import.
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import keyword
import re
import tokenize
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARSED = ROOT / "tmp_sonar_pull" / "s1192_parsed.json"

NAME_OVERRIDES: dict[str, str] = {
    "application/json": "MIME_APPLICATION_JSON",
    "application/vnd.api+json": "MIME_VND_API_JSON",
    "application/vnd.api+json;revision=1": "MIME_VND_API_JSON_REV1",
    "application/x-www-form-urlencoded": "MIME_FORM_URLENCODED",
    "application/octet-stream": "MIME_OCTET_STREAM",
    "image/png": "MIME_IMAGE_PNG",
    "image/jpeg": "MIME_IMAGE_JPEG",
    "image/svg+xml": "MIME_IMAGE_SVG",
    "https://": "SCHEME_HTTPS",
    "http://": "SCHEME_HTTP",
    "mailto:": "SCHEME_MAILTO",
    "about:blank": "URL_ABOUT_BLANK",
    "Yet to start": "STATUS_YET_TO_START",
    "In Progress": "STATUS_IN_PROGRESS",
    "IN PROGRESS": "STATUS_IN_PROGRESS_UPPER",
    "Page Load": "LABEL_PAGE_LOAD",
    "page load": "LABEL_PAGE_LOAD_LOWER",
    "Click Interactions": "LABEL_CLICK_INTERACTIONS",
    "Hover Interactions": "LABEL_HOVER_INTERACTIONS",
    "Scroll Interactions": "LABEL_SCROLL_INTERACTIONS",
    "Input Interactions": "LABEL_INPUT_INTERACTIONS",
    "Selection Interactions": "LABEL_SELECTION_INTERACTIONS",
    "Popup & Overlay Interactions": "LABEL_POPUP_OVERLAY_INTERACTIONS",
    "Navigation Interactions": "LABEL_NAVIGATION_INTERACTIONS",
    "Gesture Interactions": "LABEL_GESTURE_INTERACTIONS",
    "Media Interactions": "LABEL_MEDIA_INTERACTIONS",
    "Feedback Interactions": "LABEL_FEEDBACK_INTERACTIONS",
    "Authentication Interactions": "LABEL_AUTHENTICATION_INTERACTIONS",
    "Page Lifecycle": "LABEL_PAGE_LIFECYCLE",
    "Adobe Analytics": "LABEL_ADOBE_ANALYTICS",
    "Adobe Launch": "LABEL_ADOBE_LAUNCH",
    "Tag Management": "LABEL_TAG_MANAGEMENT",
    "Ground Truth": "LABEL_GROUND_TRUTH",
    "Server Container": "LABEL_SERVER_CONTAINER",
    "[REDACTED]": "REDACTED_PLACEHOLDER",
    "(none)": "NONE_PLACEHOLDER",
    "%SELECTOR%": "PLACEHOLDER_SELECTOR",
    "%SEL%": "PLACEHOLDER_SEL",
    "element.name": "KEY_ELEMENT_NAME",
    "element.text": "KEY_ELEMENT_TEXT",
    "Form Name": "LABEL_FORM_NAME",
    "Form ID": "LABEL_FORM_ID",
    "page[size]": "PARAM_PAGE_SIZE",
    "page[number]": "PARAM_PAGE_NUMBER",
    "meta:xdmType": "KEY_META_XDM_TYPE",
    "web.webInteraction": "KEY_WEB_WEB_INTERACTION",
    "web.webInteraction.name": "KEY_WEB_WEB_INTERACTION_NAME",
    "ep.link_text": "KEY_EP_LINK_TEXT",
    "ims-na1.adobelogin.com": "HOST_IMS_NA1",
    "example.com": "HOST_EXAMPLE_COM",
    ".min.js": "SUFFIX_MIN_JS",
    "/b/ss/": "PATH_AA_BEACON",
    "audit.watchdog": "TASK_AUDIT_WATCHDOG",
    "audit.sweep_due_schedules": "TASK_AUDIT_SWEEP_DUE",
    "%(asctime)s - %(name)s - %(levelname)s - %(message)s": "LOG_FORMAT_STANDARD",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ": "USER_AGENT_CHROME_WIN_PREFIX",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36": "USER_AGENT_CHROME_WIN",
    "discovered | ambiguous | unsupported": "ENUM_DISCOVERY_STATUS",
    "complete | partial | failed": "ENUM_COMPLETION_STATUS",
    "generic placeholder": "LABEL_GENERIC_PLACEHOLDER",
    "Preparing report": "STATUS_PREPARING_REPORT",
    "literal:<Form Name>": "LITERAL_FORM_NAME",
    "literal:<Scroll Percent>": "LITERAL_SCROLL_PERCENT",
    "literal:other": "LITERAL_OTHER",
    "https://ns.adobe.com/xdm/context/experienceevent": "XDM_EXPERIENCE_EVENT_NS",
    "adobe-analytics::actions::send-beacon": "AA_ACTION_SEND_BEACON",
    "adobe-analytics::actions::clear-variables": "AA_ACTION_CLEAR_VARIABLES",
    "📋 Full stack trace:": "MSG_FULL_STACK_TRACE",
}


def const_name_for(literal: str, used: set[str]) -> str:
    if literal in NAME_OVERRIDES:
        base = NAME_OVERRIDES[literal]
    else:
        cleaned = re.sub(r"[^A-Za-z0-9]+", "_", literal).strip("_").upper()
        if not cleaned:
            cleaned = "STR"
        if cleaned[0].isdigit():
            cleaned = "N_" + cleaned
        if len(cleaned) > 60:
            cleaned = cleaned[:60].rstrip("_")
        lower = literal.lower()
        if any(
            w in lower
            for w in (
                "required",
                "not found",
                "failed",
                "error",
                "invalid",
                "decommission",
                "mismatch",
                "inactive",
                "already",
            )
        ) or (len(literal) > 40 and " " in literal):
            if not cleaned.startswith("MSG_"):
                cleaned = "MSG_" + cleaned
        elif " " in literal and not cleaned.startswith(("LABEL_", "STATUS_", "MSG_", "KEY_")):
            cleaned = "LABEL_" + cleaned
        base = cleaned
        if keyword.iskeyword(base.lower()) or base in {"TRUE", "FALSE", "NONE", "TYPE", "ID", "CLASS"}:
            base = "CONST_" + base

    name = base
    i = 2
    while name in used:
        name = f"{base}_{i}"
        i += 1
    used.add(name)
    return name


def python_string_literal(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def ast_eval_string(s: str) -> str:
    node = ast.parse(s, mode="eval")
    if not isinstance(node.body, ast.Constant) or not isinstance(node.body.value, str):
        raise ValueError("not a string constant")
    return node.body.value


def string_token_value(tok_string: str) -> str | None:
    try:
        return ast_eval_string(tok_string)
    except Exception:
        return None


def find_insert_index(source: str) -> int:
    """Return 0-based line index immediately after the last top-level import."""
    lines = source.splitlines(keepends=True)
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError:
        return 0

    last_import_end_line = 0  # 1-based
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == tokenize.NAME and tok.string in ("import", "from"):
            # top-level only
            if tok.start[1] == 0 or (tok.line[: tok.start[1]].strip() == "" and _line_indent(lines, tok.start[0]) == 0):
                # advance to end of this logical line / statement
                end_line = tok.end[0]
                j = i + 1
                paren = 0
                while j < len(tokens):
                    t = tokens[j]
                    if t.type == tokenize.OP and t.string == "(":
                        paren += 1
                    elif t.type == tokenize.OP and t.string == ")":
                        paren = max(0, paren - 1)
                    elif t.type == tokenize.NEWLINE and paren == 0:
                        end_line = t.end[0]
                        break
                    elif t.type == tokenize.ENDMARKER:
                        break
                    j += 1
                last_import_end_line = max(last_import_end_line, end_line)
        i += 1

    if last_import_end_line == 0:
        # after module docstring
        i = 0
        while i < len(tokens) and tokens[i].type in (
            tokenize.ENCODING,
            tokenize.COMMENT,
            tokenize.NL,
            tokenize.NEWLINE,
        ):
            i += 1
        if i < len(tokens) and tokens[i].type == tokenize.STRING:
            last_import_end_line = tokens[i].end[0]

    return last_import_end_line  # 0-based index = this value (line after last import)


def _line_indent(lines: list[str], line_no_1based: int) -> int:
    if line_no_1based < 1 or line_no_1based > len(lines):
        return 0
    raw = lines[line_no_1based - 1]
    return len(raw) - len(raw.lstrip(" \t"))


def collect_existing_constants(source: str) -> dict[str, str]:
    existing: dict[str, str] = {}
    for m in re.finditer(r"^([A-Z][A-Z0-9_]*)\s*=\s*(.+)$", source, flags=re.MULTILINE):
        name, rhs = m.group(1), m.group(2).strip()
        if not re.match(r'^[rRuUfFbB]{0,2}["\']', rhs):
            continue
        try:
            tokens = list(tokenize.generate_tokens(io.StringIO(rhs).readline))
        except tokenize.TokenError:
            continue
        for tok in tokens:
            if tok.type == tokenize.STRING:
                val = string_token_value(tok.string)
                if val is not None:
                    existing[val] = name
                break
    return existing


def offset_for(lines: list[str], line: int, col: int) -> int:
    off = 0
    for i in range(line - 1):
        off += len(lines[i])
    return off + col


def resolve_literal_from_source(source: str, line_1based: int, csv_literal: str) -> str | None:
    """If CSV literal is missing/corrupt, recover the string token on that line."""
    lines = source.splitlines(keepends=True)
    if not (1 <= line_1based <= len(lines)):
        return csv_literal

    # Fast path: literal appears as a string token somewhere
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError:
        return csv_literal

    values_on_line: list[str] = []
    all_values: list[str] = []
    for tok in tokens:
        if tok.type != tokenize.STRING:
            continue
        prefix = ""
        i = 0
        while i < len(tok.string) and tok.string[i] in "rRuUfFbB":
            prefix += tok.string[i]
            i += 1
        if "f" in prefix.lower():
            continue
        val = string_token_value(tok.string)
        if val is None:
            continue
        all_values.append(val)
        if tok.start[0] == line_1based:
            values_on_line.append(val)

    if csv_literal and csv_literal in all_values:
        return csv_literal

    # Corrupted CSV (e.g. emoji -> ????) — pick best match on the reported line
    if values_on_line:
        if csv_literal:
            # same suffix after non-ascii corruption
            ascii_suffix = re.sub(r"^[^\x20-\x7e]+", "", csv_literal)
            for v in values_on_line:
                if ascii_suffix and v.endswith(ascii_suffix.lstrip("?")):
                    return v
                if csv_literal.replace("?", "") and csv_literal.replace("?", "") in v.replace("📋", ""):
                    return v
            # if only one string on the line, use it
            if len(values_on_line) == 1:
                return values_on_line[0]
        return values_on_line[0]

    return csv_literal


def process_file(rel_path: str, issues: list[dict], dry_run: bool = False) -> dict:
    path = ROOT / rel_path
    if not path.exists():
        return {"file": rel_path, "status": "missing"}

    source = path.read_text(encoding="utf-8")

    # Resolve literals (handle CSV corruption)
    resolved: list[str] = []
    for issue in issues:
        lit = resolve_literal_from_source(source, issue.get("line") or 1, issue.get("literal") or "")
        if lit:
            resolved.append(lit)
    unique_lits = list(dict.fromkeys(resolved))

    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError as e:
        return {"file": rel_path, "status": "tokenize_error", "error": str(e)}

    # Count occurrences; skip literals that don't appear 3+ times as STRING tokens
    # (Sonar already flagged them, but stay safe)
    existing = collect_existing_constants(source)
    used_names = set(existing.values())
    used_names.update(re.findall(r"\b([A-Z][A-Z0-9_]{2,})\b", source))

    lit_to_name: dict[str, str] = {}
    new_constants: list[tuple[str, str]] = []
    for lit in unique_lits:
        if lit in existing:
            lit_to_name[lit] = existing[lit]
        else:
            name = const_name_for(lit, used_names)
            lit_to_name[lit] = name
            new_constants.append((name, lit))

    lines = source.splitlines(keepends=True)
    replacements: list[tuple[int, int, str]] = []
    for tok in tokens:
        if tok.type != tokenize.STRING:
            continue
        prefix_chars = []
        i = 0
        while i < len(tok.string) and tok.string[i] in "rRuUfFbB":
            prefix_chars.append(tok.string[i])
            i += 1
        if "f" in "".join(prefix_chars).lower():
            continue
        val = string_token_value(tok.string)
        if val is None or val not in lit_to_name:
            continue
        name = lit_to_name[val]
        line_text = tok.line
        if re.match(rf"^\s*{re.escape(name)}\s*=", line_text):
            continue
        m_def = re.match(r"^\s*([A-Z][A-Z0-9_]*)\s*=", line_text)
        if m_def and existing.get(val) == m_def.group(1):
            continue

        start = offset_for(lines, tok.start[0], tok.start[1])
        end = offset_for(lines, tok.end[0], tok.end[1])
        replacements.append((start, end, name, tok))

    # Expand replacements that sit inside implicit string concatenations so we
    # replace the whole concat group with one constant (avoids `NAME "tail"` syntax errors).
    replacements = _expand_implicit_concat_replacements(
        tokens, lines, replacements, lit_to_name, used_names, new_constants
    )

    new_source = source
    for start, end, name, _tok in sorted(replacements, key=lambda x: -x[0]):
        new_source = new_source[:start] + name + new_source[end:]

    if new_constants:
        insert_at = find_insert_index(new_source)
        body_lines = new_source.splitlines(keepends=True)
        block: list[str] = ["\n"]
        for name, lit in new_constants:
            block.append(f"{name} = {python_string_literal(lit)}\n")
        block.append("\n")
        # Avoid triple blank lines
        while insert_at < len(body_lines) and body_lines[insert_at].strip() == "":
            insert_at += 1
        body_lines[insert_at:insert_at] = block
        new_source = "".join(body_lines)

    result = {
        "file": rel_path,
        "status": "ok",
        "replaced": len(replacements),
        "new_constants": len(new_constants),
        "literals": len(unique_lits),
    }

    if dry_run:
        result["status"] = "dry_run"
        return result

    if not replacements and not new_constants:
        result["status"] = "no_replacements"
        return result

    # Sanity: must still parse
    try:
        ast.parse(new_source)
    except SyntaxError as e:
        return {
            "file": rel_path,
            "status": "syntax_error",
            "error": str(e),
            "replaced": result["replaced"],
            "new_constants": result["new_constants"],
            "literals": result["literals"],
        }

    path.write_text(new_source, encoding="utf-8")
    return result


def _expand_implicit_concat_replacements(
    tokens: list,
    lines: list[str],
    replacements: list[tuple],
    lit_to_name: dict[str, str],
    used_names: set[str],
    new_constants: list[tuple[str, str]],
) -> list[tuple]:
    """If a replaced STRING is adjacent to other STRING tokens, replace the whole group."""
    skip = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT, tokenize.ENCODING}
    tok_index = {id(t): i for i, t in enumerate(tokens)}

    # Map start offset -> replacement for quick lookup
    by_start = {r[0]: r for r in replacements}
    consumed_starts: set[int] = set()
    out: list[tuple] = []

    for start, end, name, tok in sorted(replacements, key=lambda x: x[0]):
        if start in consumed_starts:
            continue
        idx = tok_index.get(id(tok))
        if idx is None:
            out.append((start, end, name, tok))
            continue

        # Walk left to start of concat group
        left = idx
        while left - 1 >= 0:
            j = left - 1
            while j >= 0 and tokens[j].type in skip:
                j -= 1
            if j < 0 or tokens[j].type != tokenize.STRING:
                break
            # f-strings break the simple case
            p = tokens[j].string
            k = 0
            while k < len(p) and p[k] in "rRuUfFbB":
                k += 1
            if "f" in p[:k].lower():
                break
            left = j

        # Walk right to end of concat group
        right = idx
        while right + 1 < len(tokens):
            j = right + 1
            while j < len(tokens) and tokens[j].type in skip:
                j += 1
            if j >= len(tokens) or tokens[j].type != tokenize.STRING:
                break
            p = tokens[j].string
            k = 0
            while k < len(p) and p[k] in "rRuUfFbB":
                k += 1
            if "f" in p[:k].lower():
                break
            right = j

        if left == right:
            out.append((start, end, name, tok))
            continue

        # Full concatenated value
        parts: list[str] = []
        group_tokens = []
        for t_i in range(left, right + 1):
            t = tokens[t_i]
            if t.type != tokenize.STRING:
                continue
            val = string_token_value(t.string)
            if val is None:
                parts = []
                break
            parts.append(val)
            group_tokens.append(t)
        if not parts or len(group_tokens) < 2:
            out.append((start, end, name, tok))
            continue

        full = "".join(parts)
        # Reuse or create constant for full string
        if full in lit_to_name:
            full_name = lit_to_name[full]
        else:
            # Prefer renaming the original constant to the full string when the
            # flagged literal was only a prefix of the concat.
            full_name = const_name_for(full, used_names)
            lit_to_name[full] = full_name
            # Update new_constants: replace prefix const with full if prefix only used for this
            new_constants[:] = [(n, v) for (n, v) in new_constants if n != name]
            new_constants.append((full_name, full))
            # Keep lit_to_name[prefix] pointing to full_name so other prefix-only
            # replacements also expand consistently
            lit_to_name[parts[0] if tok is group_tokens[0] else string_token_value(tok.string) or ""] = full_name

        g_start = offset_for(lines, group_tokens[0].start[0], group_tokens[0].start[1])
        g_end = offset_for(lines, group_tokens[-1].end[0], group_tokens[-1].end[1])
        for gt in group_tokens:
            gs = offset_for(lines, gt.start[0], gt.start[1])
            consumed_starts.add(gs)
            by_start.pop(gs, None)
        out.append((g_start, g_end, full_name, group_tokens[0]))

    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--file", action="append", default=[])
    ap.add_argument("--limit-files", type=int, default=0)
    args = ap.parse_args()

    rows = json.loads(PARSED.read_text(encoding="utf-8"))
    by_file: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_file[r["file"]].append(r)

    files = sorted(by_file.keys(), key=lambda p: -len(by_file[p]))
    if args.file:
        wanted = set(args.file)
        files = [f for f in files if f in wanted]
    if args.limit_files:
        files = files[: args.limit_files]

    totals = {"files": 0, "replaced": 0, "new_constants": 0, "failed": 0, "issues": 0}
    for f in files:
        totals["issues"] += len(by_file[f])
        res = process_file(f, by_file[f], dry_run=args.dry_run)
        totals["files"] += 1
        if res.get("status") in ("ok", "dry_run"):
            totals["replaced"] += res.get("replaced", 0)
            totals["new_constants"] += res.get("new_constants", 0)
            print(
                f"{res['status']:12} {f}: replaced={res.get('replaced')} "
                f"consts={res.get('new_constants')} lits={res.get('literals')}"
            )
        else:
            totals["failed"] += 1
            print(f"FAIL         {f}: {res}")
    print("---")
    print(totals)


if __name__ == "__main__":
    main()
