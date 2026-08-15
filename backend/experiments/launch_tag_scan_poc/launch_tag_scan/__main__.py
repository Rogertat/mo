"""CLI entrypoint for Adobe Launch Tag Scan POC."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .report import format_json, format_report, print_report
from .service import run_launch_tag_scan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="launch-tag-scan",
        description=(
            "Standalone Adobe Launch Tag Scan POC - assess a deployed public "
            "Launch / Tags container (configuration only)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Page with Launch embed
  python -m launch_tag_scan https://example.com

  # Direct Launch library URL
  python -m launch_tag_scan https://assets.adobedtm.com/.../launch-....min.js

  # Offline fixture
  python -m launch_tag_scan --fixture

  # JSON
  python -m launch_tag_scan --fixture --json
""",
    )
    parser.add_argument(
        "target",
        nargs="?",
        help="Page URL, Launch JS URL (launch-*.min.js), or local .js path",
    )
    parser.add_argument(
        "--fixture",
        action="store_true",
        help="Use the bundled sample Launch development fixture",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print JSON instead of the text report",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="HTTP timeout seconds (default: 30)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    target = args.target
    if args.fixture:
        target = str(
            Path(__file__).resolve().parent.parent
            / "fixtures"
            / "launch-ENDEMO123456-development.min.js"
        )

    if not target:
        parser.print_help()
        print(
            "\nError: provide a target URL/path, or pass --fixture.",
            file=sys.stderr,
        )
        return 2

    report = run_launch_tag_scan(target, timeout=args.timeout)
    print_report(format_json(report) if args.json else format_report(report))

    if report.status == "failed":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
