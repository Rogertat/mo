"""Audit depth / page-cap helpers (Phase 8 — truncation correctness).

Depth tiers size *crawl discovery*. Explicit URL lists are authoritative and are
only reduced by the named safety cap ``AUDIT_MAX_PAGES_PER_RUN``.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

ACCEPTED_TIER_DEPTHS = frozenset(
    {"single", "10", "25", "50", "100", "all", "entire", "manual_entry"}
)

_DEFAULT_SAFETY_CAP = 20000
_DEFAULT_ALL_CAP = 100000


def env_audit_max_pages_per_run() -> int:
    """Hard safety cap for pages processed in one audit run (default 20,000)."""
    try:
        from env_defaults import env_audit_max_pages_per_run as _env

        return int(_env())
    except Exception:
        raw = os.getenv("AUDIT_MAX_PAGES_PER_RUN", str(_DEFAULT_SAFETY_CAP)).strip()
        try:
            return max(1, int(raw))
        except ValueError:
            return _DEFAULT_SAFETY_CAP


def normalize_audit_depth(raw: Any) -> str:
    depth = str(raw or "single").strip().lower() or "single"
    if depth == "entire":
        return "all"
    if depth == "manual_entry":
        return "single"
    return depth


def is_accepted_audit_depth(raw: Any) -> bool:
    """True when depth is a known tier or a positive integer string."""
    depth = normalize_audit_depth(raw)
    if depth in ACCEPTED_TIER_DEPTHS or depth in {"all"}:
        return True
    if depth.isdigit() and int(depth) >= 1:
        return True
    return False


def validate_audit_depth_value(raw: Any) -> Optional[str]:
    """Return an error message when depth is invalid; else None."""
    text = str(raw or "").strip()
    if not text:
        return None  # callers default to single
    if is_accepted_audit_depth(text):
        return None
    return (
        f"Invalid audit_depth {text!r}. "
        "Use single, 10, 25, 50, 100, all, or a positive integer."
    )


def parse_audit_depth_to_limit(
    audit_depth: Any,
    *,
    safety_cap: Optional[int] = None,
    unknown_fallback: str = "safety_cap",
) -> int:
    """Convert audit_depth to a numeric page limit.

    ``unknown_fallback``:
      - ``safety_cap`` (execution defense-in-depth): return safety cap + ERROR log
      - ``reject``: raise ValueError (API validation path)
    """
    cap = max(1, int(safety_cap if safety_cap is not None else env_audit_max_pages_per_run()))
    depth = normalize_audit_depth(audit_depth)

    if depth == "single":
        return 1
    if depth in {"10", "25", "50", "100"}:
        return min(int(depth), cap)
    if depth == "all":
        return min(_DEFAULT_ALL_CAP, max(cap, _DEFAULT_ALL_CAP))
    if depth.isdigit():
        return max(1, min(int(depth), cap))

    msg = f"Unknown audit_depth value: {audit_depth!r} (normalized: {depth!r})"
    if unknown_fallback == "reject":
        raise ValueError(msg)
    logger.error("%s; falling back to safety cap %s (not 1)", msg, cap)
    return cap


def apply_safety_cap_to_urls(
    urls: Sequence[str],
    *,
    safety_cap: Optional[int] = None,
    reason: str = "AUDIT_MAX_PAGES_PER_RUN",
) -> Tuple[List[str], Dict[str, Any]]:
    """Truncate an explicit URL list only at the safety cap.

    Returns ``(urls, truncation_meta)``. Meta is empty when no truncation occurs.
    """
    cap = max(1, int(safety_cap if safety_cap is not None else env_audit_max_pages_per_run()))
    requested = list(urls)
    if len(requested) <= cap:
        return requested, {
            "requested_url_count": len(requested),
            "audited_url_count": len(requested),
            "truncated": False,
        }
    kept = requested[:cap]
    meta = {
        "requested_url_count": len(requested),
        "audited_url_count": len(kept),
        "truncated": True,
        "truncation_reason": reason,
        "safety_cap": cap,
    }
    logger.warning(
        "Explicit URL list truncated by safety cap: requested=%s capped=%s reason=%s",
        len(requested),
        len(kept),
        reason,
    )
    return kept, meta


def effective_discovery_max_pages(
    *,
    requested_page_target: Optional[int] = None,
    env_cap: Optional[int] = None,
) -> int:
    """BFS discovery limit = max(env discovery cap, requested page target)."""
    try:
        from env_defaults import env_audit_deep_cdp_discovery_max_pages

        base = int(env_cap if env_cap is not None else env_audit_deep_cdp_discovery_max_pages())
    except Exception:
        base = int(env_cap) if env_cap is not None else 200
    base = max(1, base)
    target = max(0, int(requested_page_target or 0))
    return max(base, target) if target else base


def normalize_target_url_list(
    urls: Optional[Iterable[Any]],
    *,
    safety_cap: Optional[int] = None,
) -> Optional[List[str]]:
    """Dedupe and safety-cap a schedule/API target URL list."""
    if not urls:
        return None
    cleaned: List[str] = []
    seen = set()
    for raw in urls:
        if not isinstance(raw, str):
            continue
        value = raw.strip()
        if not value or value in seen:
            continue
        seen.add(value)
        cleaned.append(value)
    if not cleaned:
        return None
    capped, _meta = apply_safety_cap_to_urls(cleaned, safety_cap=safety_cap)
    return capped
