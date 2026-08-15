"""Compare latest nodriver vs Playwright button-scan reports side by side.

Usage:
  cd backend/poc
  python -m playwright_poc.compare_button_reports
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "out"


def _load(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _labels(report: Dict[str, Any], key: str) -> Set[str]:
    summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
    vals = summary.get(key) or []
    return {str(x) for x in vals if x}


def _print_row(label: str, left: Any, right: Any) -> None:
    print(f"{label:<22} | {str(left):<28} | {str(right)}")


def main(argv: Optional[List[str]] = None) -> int:
    _ = argv
    nd_path = OUT_DIR / "aep_buttons_poc_report_latest.json"
    pw_path = OUT_DIR / "pw_aep_buttons_poc_report_latest.json"
    nd = _load(nd_path)
    pw = _load(pw_path)

    if nd is None and pw is None:
        print("No reports found. Run both scanners first:")
        print("  python -m aep_poc.run_aep_buttons_check --url <URL>")
        print("  python -m playwright_poc.run_aep_buttons_check --url <URL>")
        return 2

    print("\n=== NODRIVER vs PLAYWRIGHT BUTTON SCAN ===")
    _print_row("Field", "nodriver", "playwright")
    print("-" * 80)
    _print_row(
        "Report",
        nd_path.name if nd else "(missing)",
        pw_path.name if pw else "(missing)",
    )
    _print_row(
        "Engine",
        (nd or {}).get("engine", "n/a"),
        (pw or {}).get("engine", "n/a"),
    )
    nd_s = (nd or {}).get("summary") or {}
    pw_s = (pw or {}).get("summary") or {}
    _print_row("Discovered", nd_s.get("discovered", "n/a"), pw_s.get("discovered", "n/a"))
    _print_row("Probed", nd_s.get("probed", "n/a"), pw_s.get("probed", "n/a"))
    _print_row("Passed", nd_s.get("passed", "n/a"), pw_s.get("passed", "n/a"))
    _print_row("Failed", nd_s.get("failed", "n/a"), pw_s.get("failed", "n/a"))
    _print_row(
        "Duration",
        (nd or {}).get("duration") or nd_s.get("duration", "n/a"),
        (pw or {}).get("duration") or pw_s.get("duration", "n/a"),
    )
    _print_row(
        "Duration (s)",
        (nd or {}).get("duration_seconds") or nd_s.get("duration_seconds", "n/a"),
        (pw or {}).get("duration_seconds") or pw_s.get("duration_seconds", "n/a"),
    )

    if nd and pw:
        nd_pass = _labels(nd, "passed_labels")
        pw_pass = _labels(pw, "passed_labels")
        both = sorted(nd_pass & pw_pass)
        only_nd = sorted(nd_pass - pw_pass)
        only_pw = sorted(pw_pass - nd_pass)
        print("\nPASS overlap:")
        print(f"  both engines: {len(both)}")
        for x in both:
            print(f"    [BOTH] {x}")
        print(f"  nodriver only: {len(only_nd)}")
        for x in only_nd:
            print(f"    [ND] {x}")
        print(f"  playwright only: {len(only_pw)}")
        for x in only_pw:
            print(f"    [PW] {x}")

        nd_s_val = float((nd or {}).get("duration_seconds") or nd_s.get("duration_seconds") or 0)
        pw_s_val = float((pw or {}).get("duration_seconds") or pw_s.get("duration_seconds") or 0)
        if nd_s_val > 0 and pw_s_val > 0:
            faster = "nodriver" if nd_s_val < pw_s_val else "playwright"
            delta = abs(nd_s_val - pw_s_val)
            print(f"\nTiming winner: {faster} (delta {delta:.3f}s)")

    print(f"\nNodriver report:    {nd_path}")
    print(f"Playwright report:  {pw_path}")
    print("=========================================\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
