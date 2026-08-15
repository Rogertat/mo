"""CLI entrypoint for GTM Tag Scan POC."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .report import format_json, format_report, print_report
from .service import run_gtm_tag_scan


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gtm-tag-scan",
        description=(
            "Standalone Google Tag Manager Tag Scan POC - assess a deployed public "
            "gtm.js container (configuration only)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Page with GTM embed
  python -m gtm_tag_scan https://example.com

  # Direct gtm.js URL
  python -m gtm_tag_scan "https://www.googletagmanager.com/gtm.js?id=GTM-XXXX"

  # Offline fixture
  python -m gtm_tag_scan --fixture

  # JSON
  python -m gtm_tag_scan --fixture --json
""",
    )
    parser.add_argument(
        "target",
        nargs="?",
        help="Page URL, gtm.js URL, or local .js path",
    )
    parser.add_argument(
        "--fixture",
        action="store_true",
        help="Use the bundled sample GTM fixture",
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
            / "gtm-GENDEMO123456.min.js"
        )

    if not target:
        parser.print_help()
        print(
            "\nError: provide a target URL/path, or pass --fixture.",
            file=sys.stderr,
        )
        return 2

    report = run_gtm_tag_scan(target, timeout=args.timeout)
    print_report(format_json(report) if args.json else format_report(report))

    if report.status == "failed":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
