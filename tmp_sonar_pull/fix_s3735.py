"""Rewrite fire-and-forget `void expr` to `expr.catch(() => {})` for S3735."""
from __future__ import annotations

import re
from pathlib import Path

CATCH = ".catch(() => {})"
LIST_PATH = Path("tmp_sonar_pull/fix_typescript_S3735.txt")
ROOT = Path(".")


def load_issues() -> list[tuple[str, int]]:
    issues: list[tuple[str, int]] = []
    for line in LIST_PATH.read_text(encoding="utf-8").strip().splitlines():
        path, rest = line.split(":", 1)
        lineno = int(rest.split("|", 1)[0])
        issues.append((path.replace("\\", "/"), lineno))
    return issues


def is_type_void_context(line: str, idx: int) -> bool:
    before = line[:idx].rstrip()
    after = line[idx + 4 :]
    if before.endswith(":") or before.endswith("<") or before.endswith("|") or before.endswith("&"):
        return True
    stripped_after = after.lstrip()
    if stripped_after.startswith(">") or stripped_after.startswith(",") or stripped_after.startswith("|"):
        return True
    return False


def find_void_ops(text: str) -> list[int]:
    hits: list[int] = []
    i = 0
    while True:
        m = re.search(r"(?<![\w$])void(?![\w$])", text[i:])
        if not m:
            break
        start = i + m.start()
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", start)
        if line_end < 0:
            line_end = len(text)
        line = text[line_start:line_end]
        local_idx = start - line_start
        if is_type_void_context(line, local_idx):
            i = start + 4
            continue
        hits.append(start)
        i = start + 4
    return hits


def skip_ws(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def consume_call(text: str, i: int) -> int | None:
    assert text[i] == "("
    depth = 0
    in_s = None
    esc = False
    j = i
    while j < len(text):
        c = text[j]
        if in_s:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == in_s:
                in_s = None
            j += 1
            continue
        if c in ("'", '"', "`"):
            in_s = c
            j += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return None


def parse_call_expr_end(text: str, start: int) -> tuple[int, str] | None:
    i = skip_ws(text, start)
    if text.startswith("Promise", i):
        i += len("Promise")
    else:
        m = re.match(r"[A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*", text[i:])
        if not m:
            return None
        i += m.end()

    i = skip_ws(text, i)
    if i >= len(text) or text[i] != "(":
        j = skip_ws(text, start)
        m = re.match(r"[A-Za-z_$][\w$]*", text[j:])
        if m and (j + m.end() >= len(text) or text[j + m.end()] not in ".("):
            return j + m.end(), "bare"
        return None

    end = consume_call(text, i)
    if end is None:
        return None

    while True:
        k = skip_ws(text, end)
        if text.startswith(".", k):
            k += 1
            k = skip_ws(text, k)
            m = re.match(r"(then|catch|finally)\b", text[k:])
            if not m:
                break
            k += m.end()
            k = skip_ws(text, k)
            if k >= len(text) or text[k] != "(":
                break
            end2 = consume_call(text, k)
            if end2 is None:
                return None
            end = end2
            continue
        break

    return end, "call"


def already_has_catch(expr: str) -> bool:
    return bool(re.search(r"\.catch\s*\([^)]*\)\s*$", expr, re.DOTALL))


def transform_file(path: Path, only_offsets: set[int] | None) -> list[tuple]:
    text = path.read_text(encoding="utf-8")
    originals = text
    hits = find_void_ops(text)
    changes: list[tuple] = []

    for start in reversed(hits):
        if only_offsets is not None and start not in only_offsets:
            continue
        after_void = start + 4
        parsed = parse_call_expr_end(text, after_void)
        if parsed is None:
            continue
        end, kind = parsed
        expr = text[skip_ws(text, after_void) : end]
        line_no = text.count("\n", 0, start) + 1

        if kind == "bare":
            line_start = text.rfind("\n", 0, start) + 1
            line_end = text.find("\n", end)
            if line_end < 0:
                line_end = len(text)
            line_body = text[line_start:line_end].strip()
            if line_body == f"void {expr}":
                del_end = line_end + 1 if line_end < len(text) and text[line_end] == "\n" else line_end
                text = text[:line_start] + text[del_end:]
                changes.append((line_no, "deleted bare void", expr))
            else:
                text = text[:start] + text[end:]
                changes.append((line_no, "removed bare void", expr))
            continue

        replacement_expr = expr if already_has_catch(expr) else f"{expr}{CATCH}"
        text = text[:start] + replacement_expr + text[end:]
        changes.append((line_no, "catch", expr[:100].replace("\n", " ")))

    if text != originals:
        path.write_text(text, encoding="utf-8")
    return changes


def main() -> None:
    issues = load_issues()
    listed_files = sorted({p for p, _ in issues})
    all_changes: list[tuple[str, list]] = []
    skipped: list[tuple] = []

    for fpath in listed_files:
        p = ROOT / fpath
        if not p.exists():
            skipped.append((fpath, None, "file missing"))
            continue
        text = p.read_text(encoding="utf-8")
        hits = find_void_ops(text)
        hit_lines = {text.count("\n", 0, h) + 1: h for h in hits}

        listed_for_file = [ln for pf, ln in issues if pf == fpath]
        target_offsets: set[int] = set()
        used_hits: set[int] = set()

        for ln in listed_for_file:
            if ln in hit_lines:
                target_offsets.add(hit_lines[ln])
                used_hits.add(hit_lines[ln])
            else:
                candidates = [
                    (abs(hl - ln), hl, off)
                    for hl, off in hit_lines.items()
                    if off not in used_hits
                ]
                candidates.sort()
                if candidates and candidates[0][0] <= 120:
                    target_offsets.add(candidates[0][2])
                    used_hits.add(candidates[0][2])
                else:
                    skipped.append((fpath, ln, "no nearby void (maybe already fixed)"))

        # audit-results-real line map is badly drifted; fix all void-ops in that file
        if fpath.endswith("audit-results-real.tsx"):
            target_offsets.update(hits)

        if not target_offsets:
            continue

        changes = transform_file(p, only_offsets=target_offsets)
        all_changes.append((fpath, changes))

    print("=== CHANGES ===")
    total = 0
    for fpath, changes in all_changes:
        print(f"{fpath}: {len(changes)}")
        total += len(changes)
        for c in changes[:8]:
            print(f"  {c}")
        if len(changes) > 8:
            print(f"  ... +{len(changes) - 8} more")
    print("TOTAL_FIXES", total)
    print("=== SKIPS ===")
    for s in skipped:
        print(s)

    # Verify remaining voids on originally listed lines
    print("=== REMAINING LISTED-LINE VOIDS ===")
    for fpath, ln in issues:
        p = ROOT / fpath
        if not p.exists():
            continue
        lines = p.read_text(encoding="utf-8").splitlines()
        if 1 <= ln <= len(lines) and re.search(r"(?<![\w$])void(?![\w$])\s+\S", lines[ln - 1]):
            # ignore type voids
            line = lines[ln - 1]
            if ": void" in line or "Promise<void>" in line or "() => void" in line or ") => void" in line:
                continue
            if re.search(r"(?<![\w$])void\s+[A-Za-z_$(]", line):
                print(f"{fpath}:{ln}: {line.strip()[:100]}")


if __name__ == "__main__":
    main()
