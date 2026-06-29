"""
One-off: mirror multi-URL discovery + reachability filter for a host (no DB).
Writes plain lists to stdout and to --out path.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from collections import OrderedDict
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.comprehensive_audit_service import (
    ComprehensiveAuditService,
    _filter_deduped_urls_by_reachability,
)
from services.url_crawler import crawl_page


class _NoDbAuditLogger:
    """AuditLogger-compatible surface without DB or WebSocket writes."""

    def info(self, message: str, data=None) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("start_url", help="e.g. https://www.citibank.com.sg")
    parser.add_argument("--limit", type=int, default=25)
    parser.add_argument("--out", type=str, default="")
    args = parser.parse_args()

    async def run() -> str:
        url_limit = args.limit
        discovery_limit = 5000 if url_limit >= 5000 else max(url_limit * 10, 200)
        audit_logger = _NoDbAuditLogger()
        svc = ComprehensiveAuditService(db=None)  # type: ignore[arg-type]

        discovered = await crawl_page(
            args.start_url,
            audit_logger=None,
            max_links=discovery_limit,
        )
        base = svc._normalize_url(args.start_url)
        normalized_discovered = [svc._normalize_url(u) for u in discovered]
        candidate_list = [base] + normalized_discovered
        deduped = list(OrderedDict.fromkeys(candidate_list))

        filtered = await _filter_deduped_urls_by_reachability(deduped, url_limit, audit_logger)

        first_block: list[str] = [
            f"=== FIRST {url_limit} AUDIT URLS (in run order) ===",
        ]
        for i, u in enumerate(filtered):
            first_block.append(f"{i + 1}\t{u}")

        detail: list[str] = [
            "",
            f"start_url={args.start_url}",
            f"normalized_base={base}",
            f"discovery_limit={discovery_limit}",
            f"discovered_raw_count={len(discovered)}",
            f"deduped_count={len(deduped)}",
            "",
            "=== DEDUPED_ORDER (first 40) ===",
        ]
        for i, u in enumerate(deduped[:40]):
            detail.append(f"{i + 1}\t{u}")
        detail.append("")
        detail.append(f"=== AFTER_REACHABILITY (cap={url_limit}, count={len(filtered)}) ===")
        for i, u in enumerate(filtered):
            detail.append(f"{i + 1}\t{u}")

        lines = first_block + detail
        return "\n".join(lines) + "\n"

    text = asyncio.run(run())
    lines_out = text.splitlines()
    preview_lines = min(len(lines_out), 1 + int(args.limit))
    preview = "\n".join(lines_out[:preview_lines]) + "\n"
    print(preview, end="")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"Full report written to: {args.out}")


if __name__ == "__main__":
    main()
