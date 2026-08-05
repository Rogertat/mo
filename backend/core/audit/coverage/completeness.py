"""Additive completeness helpers for Page / Deep Scan (Phase 1 foundation).

These helpers do NOT change audit overall_status yet. Callers may stamp
``evidence_summary.completeness_status`` when ready. Tag Scan already has its
own completeness path; this module is for runtime Page/Deep ledgers later.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence


COMPLETE = "complete"
PARTIAL = "partial"
FAILED = "failed"


def determine_runtime_completeness_status(
    *,
    total_urls: int,
    completed_urls: int,
    failed_urls: int = 0,
    cancelled: bool = False,
) -> str:
    """Return complete / partial / failed for a runtime multi-URL scan.

    Rules (aligned with CDP plan Page Scan gate, conservative):
    - cancelled or zero progress with failures → failed
    - all requested URLs finished with no failures → complete
    - otherwise → partial
    """
    if cancelled:
        return FAILED
    if total_urls <= 0:
        return FAILED
    if completed_urls <= 0 and failed_urls > 0:
        return FAILED
    if failed_urls * 2 > total_urls:
        # Page Scan plan: more than half failed → failed
        return FAILED
    if completed_urls >= total_urls and failed_urls == 0:
        return COMPLETE
    return PARTIAL


def build_runtime_coverage_summary(
    *,
    scan_type: str,
    total_urls: int,
    completed_urls: int,
    failed_urls: int = 0,
    skipped_urls: int = 0,
    extra: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """Build an additive coverage_summary dict (does not mutate audit rows)."""
    summary: dict[str, Any] = {
        "scan_type": scan_type,
        "urls_declared": int(total_urls),
        "urls_checked": int(completed_urls),
        "urls_failed": int(failed_urls),
        "urls_skipped": int(skipped_urls),
        "completeness_status": determine_runtime_completeness_status(
            total_urls=total_urls,
            completed_urls=completed_urls,
            failed_urls=failed_urls,
        ),
    }
    if extra:
        summary.update(dict(extra))
    return summary


def count_url_dispositions(
    successful_urls: Sequence[str] | None = None,
    failed_urls: Sequence[str] | None = None,
) -> tuple[int, int, int]:
    """Return (total, completed, failed) from disposition lists."""
    ok = list(successful_urls or [])
    bad = list(failed_urls or [])
    return len(ok) + len(bad), len(ok), len(bad)
