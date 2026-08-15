"""CLI entrypoint for the standalone Tag Scan POC."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .report import format_json, format_report, print_report
from .service import run_tag_scan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tag-scan",
        description=(
            "Standalone Tag Scan POC - assess a deployed Adobe Launch / AEP Web SDK "
            "public container (configuration only; no crawl or runtime proof)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Scan a live page (discovers launch-*.min.js from HTML)
  python -m tag_scan https://example.com

  # Scan a direct Launch container URL
  python -m tag_scan https://assets.adobedtm.com/.../launch-EN....min.js

  # Scan a local fixture (offline)
  python -m tag_scan fixtures/launch-EN9f3a2c1b-production.min.js

  # JSON output
  python -m tag_scan fixtures/launch-EN9f3a2c1b-production.min.js --json
""",
    )
    parser.add_argument(
        "target",
        nargs="?",
        help="Page URL, Launch container URL, or local .js file path",
    )
    parser.add_argument(
        "--fixture",
        action="store_true",
        help="Use the bundled sample AEP Launch fixture (offline demo)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON instead of the text report",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="HTTP timeout in seconds (default: 30)",
    )
    parser.add_argument(
        "--no-splits",
        action="store_true",
        help="Do not follow referenced launch-*.min.js split chunks",
    )
    parser.add_argument(
        "--max-splits",
        type=int,
        default=3,
        help="Max split chunks to fetch (default: 3)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    target = args.target
    if args.fixture:
        fixture = (
            Path(__file__).resolve().parent.parent
            / "fixtures"
            / "launch-EN9f3a2c1b-production.min.js"
        )
        target = str(fixture)
    if not target:
        parser.print_help()
        print(
            "\nError: provide a target URL/path, or pass --fixture for the offline demo.",
            file=sys.stderr,
        )
        return 2

    report = run_tag_scan(
        target,
        timeout=args.timeout,
        follow_splits=not args.no_splits,
        max_splits=args.max_splits,
    )

    if args.json:
        print_report(format_json(report))
    else:
        print_report(format_report(report))

    if report.status == "failed":
        return 1
    if report.status == "partial":
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
