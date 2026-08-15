"""Scan ALL S3358 CSV files with cleaned nested-ternary heuristic."""
from __future__ import annotations

import csv
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
root = pathlib.Path(__file__).resolve().parents[1]

STR = re.compile(r'("([^"\\]|\\.)*"|\'([^\'\\]|\\.)*\'|`([^`\\]|\\.)*`)')
COMMENT = re.compile(r"//.*?$|/\*.*?\*/", re.M | re.S)
NESTED = re.compile(r"\?(?:[^?]|\?(?![?.])){1,300}:(?:[^?]|\?(?![?.])){1,300}\?", re.S)


def clean(src: str) -> str:
    s = COMMENT.sub("", src)
    s = STR.sub('""', s)
    s = s.replace("??", "  ").replace("?.", "  ")
    s = s.replace("?:", ": ")
    return s


def find_hits(raw: str) -> list[tuple[int, str]]:
    c = clean(raw)
    orig_lines = raw.splitlines()
    seen: set[int] = set()
    out: list[tuple[int, str]] = []
    for m in NESTED.finditer(c):
        ln = c.count("\n", 0, m.start()) + 1
        if ln in seen:
            continue
        seen.add(ln)
        snip = orig_lines[ln - 1].strip()[:120] if ln <= len(orig_lines) else ""
        # Filter common false positives: consecutive simple ternaries in JSX
        # Keep all for review; mark if window has classic nested shape
        out.append((ln, snip))
    return out


def near_csv(raw: str, csv_line: int, radius: int = 15) -> bool:
    """True if nested ternary still exists near original CSV line."""
    lines = raw.splitlines()
    start = max(0, csv_line - radius - 1)
    end = min(len(lines), csv_line + radius)
    window = "\n".join(lines[start:end])
    return bool(NESTED.search(clean(window)))


def main() -> None:
    by_file: dict[str, list[int]] = {}
    with open(root / "tmp_sonar_pull/issues_typescript_S3358.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            by_file.setdefault(row["component"], []).append(int(row["line"]))

    remaining_csv = []
    file_hit_counts = {}
    for component, csv_lines in sorted(by_file.items()):
        path = root / component
        if not path.exists():
            remaining_csv.append((component, csv_lines[0], "MISSING"))
            continue
        raw = path.read_text(encoding="utf-8")
        hits = find_hits(raw)
        file_hit_counts[component] = len(hits)
        for ln in csv_lines:
            if near_csv(raw, ln):
                remaining_csv.append((component, ln, raw.splitlines()[min(ln - 1, len(raw.splitlines()) - 1)].strip()[:100]))

    print(f"CSV rows still near nested ternary: {len(remaining_csv)}")
    for c, ln, snip in remaining_csv:
        print(f"  {c}:{ln} :: {snip}")

    print("\nFiles with any nested-ternary heuristic hits:")
    total = 0
    for c, n in sorted(file_hit_counts.items(), key=lambda x: -x[1]):
        if n:
            total += n
            print(f"  {n:4d}  {c}")
    print(f"TOTAL_FILE_HITS={total}")


if __name__ == "__main__":
    main()
