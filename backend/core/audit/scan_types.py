"""Shared scan-type contract helpers for additive CDP scan routing."""

from __future__ import annotations

from typing import Dict, Literal, Optional, TYPE_CHECKING
from urllib.parse import urlparse

if TYPE_CHECKING:
    from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

SCAN_TYPE_PAGE = "page_scan"
SCAN_TYPE_TAG = "tag_scan"
SCAN_TYPE_DEEP = "deep_scan"

VALID_SCAN_TYPES = frozenset({SCAN_TYPE_PAGE, SCAN_TYPE_TAG, SCAN_TYPE_DEEP})
ScanTypeLiteral = Literal["page_scan", "tag_scan", "deep_scan"]

# Phase 0 contract freeze — legacy audit_depth compatibility (read-only mapping).
# Legacy requests without scan_type are NOT auto-converted; this table documents intent only.
AUDIT_DEPTH_COMPATIBILITY: Dict[str, str] = {
    "single": SCAN_TYPE_PAGE,
    "entire": SCAN_TYPE_DEEP,
    "all": SCAN_TYPE_DEEP,
    "10": SCAN_TYPE_DEEP,
    "25": SCAN_TYPE_DEEP,
    "50": SCAN_TYPE_DEEP,
    "100": SCAN_TYPE_DEEP,
}

# Phase 0 safety policy version — see docs/v2/cdp-safety-policy.md
SAFETY_POLICY_VERSION = "cdp-safety-v1"

_RISKY_JOURNEY_ACTIONS = frozenset(
    {"submit", "purchase", "checkout", "login", "delete", "update_account"}
)


def resolve_scan_type(request: "AnalyticsPresenceAuditRequest | object") -> Optional[str]:
    """Return an explicit scan_type or None for legacy requests."""
    raw = getattr(request, "scan_type", None)
    if raw is None:
        return None
    normalized = str(raw).strip().lower()
    return normalized or None


def _non_blank(value: Optional[str]) -> bool:
    return bool(value is not None and str(value).strip())


def resolve_target_url(request: "AnalyticsPresenceAuditRequest | object") -> str:
    """Resolve the canonical target URL from ``url`` and optional ``entry_url``."""
    from core.audit.issue_counting import normalize_audit_url

    raw_url = getattr(request, "url", None)
    raw_entry_url = getattr(request, "entry_url", None)

    url_norm = normalize_audit_url(raw_url) if _non_blank(raw_url) else ""
    entry_norm = normalize_audit_url(raw_entry_url) if _non_blank(raw_entry_url) else ""

    if url_norm and entry_norm and url_norm != entry_norm:
        raise ValueError("url and entry_url must resolve to the same value after normalization")

    resolved = entry_norm or url_norm
    if not resolved:
        raise ValueError("url or entry_url is required")
    return resolved


def resolve_page_scan_urls(request: "AnalyticsPresenceAuditRequest | object") -> list[str]:
    from core.audit.issue_counting import normalize_audit_url

    urls = getattr(request, "urls", None) or []
    effective: list[str] = []
    seen: set[str] = set()
    for raw in urls:
        if not _non_blank(raw):
            continue
        normalized = normalize_audit_url(str(raw))
        if normalized not in seen:
            seen.add(normalized)
            effective.append(normalized)

    if effective:
        return effective

    try:
        return [resolve_target_url(request)]
    except ValueError:
        return []


def _validate_page_scan_journeys(
    request: "AnalyticsPresenceAuditRequest | object",
    effective_urls: list[str],
) -> None:
    journeys = getattr(request, "journeys", None) or []
    if len(journeys) > 1:
        raise ValueError("page_scan supports at most one journey")
    if not journeys:
        return
    journey = journeys[0] if isinstance(journeys[0], dict) else {}
    allowed_domains = {
        str(item).strip().lower()
        for item in (journey.get("allowed_domains") or [])
        if str(item).strip()
    }
    if allowed_domains:
        for url in effective_urls:
            if urlparse(url).netloc.lower() not in allowed_domains:
                raise ValueError(
                    "page_scan journey allowed_domains must include every selected URL"
                )
    validate_journey_safety_contract(journey)


def validate_journey_safety_contract(journey: dict) -> None:
    """Phase 0 hook — enforce documented safety policy for explicit journeys."""
    actions = journey.get("actions") or []
    if not actions:
        return
    allowed_domains = {
        str(item).strip().lower()
        for item in (journey.get("allowed_domains") or [])
        if str(item).strip()
    }
    if not allowed_domains:
        raise ValueError("journeys with actions require allowed_domains for safety policy enforcement")
    for step in actions:
        action = str((step or {}).get("action") or "").strip().lower()
        if action in _RISKY_JOURNEY_ACTIONS and not str(
            journey.get("test_identity_reference") or ""
        ).strip():
            raise ValueError(
                f"journey action '{action}' requires test_identity_reference per safety policy"
            )


def map_audit_depth_to_scan_type(audit_depth: Optional[str]) -> Optional[str]:
    """Return the scan_type a legacy audit_depth would map to (documentation helper)."""
    if audit_depth is None:
        return None
    normalized = str(audit_depth).strip().lower()
    if not normalized:
        return None
    if normalized == "entire":
        normalized = "all"
    return AUDIT_DEPTH_COMPATIBILITY.get(normalized)


def validate_scan_request(request: "AnalyticsPresenceAuditRequest | object") -> None:
    """Validate scan-type-specific request combinations."""
    scan_type = resolve_scan_type(request)
    if scan_type is None:
        return

    if scan_type not in VALID_SCAN_TYPES:
        raise ValueError(
            f"Unsupported scan_type '{scan_type}'. "
            f"Expected one of: {', '.join(sorted(VALID_SCAN_TYPES))}"
        )

    if scan_type in {SCAN_TYPE_TAG, SCAN_TYPE_DEEP}:
        raw_url = getattr(request, "url", None)
        raw_entry_url = getattr(request, "entry_url", None)
        if not _non_blank(raw_url) and not _non_blank(raw_entry_url):
            raise ValueError(f"{scan_type} requires url or entry_url")
        resolve_target_url(request)

    if scan_type == SCAN_TYPE_PAGE:
        effective_urls = resolve_page_scan_urls(request)
        if not effective_urls:
            raise ValueError("page_scan requires 1 to 5 URLs")
        if len(effective_urls) > 5:
            raise ValueError("page_scan supports at most 5 URLs")
        _validate_page_scan_journeys(request, effective_urls)


def resolve_effective_audit_depth(request: "AnalyticsPresenceAuditRequest | object") -> str:
    """Return the audit depth implied by an explicit scan_type request."""
    scan_type = resolve_scan_type(request)
    if scan_type == SCAN_TYPE_TAG:
        return "single"
    if scan_type == SCAN_TYPE_DEEP:
        return "all"
    if scan_type == SCAN_TYPE_PAGE:
        return "single"
    raw_depth = getattr(request, "audit_depth", None)
    return str(raw_depth or "single").strip().lower() or "single"


def uses_scan_router(scan_type: Optional[str]) -> bool:
    """Return True when the request should route through ScanRouter.

    Legacy requests without ``scan_type`` stay on the existing orchestrator thread
    path. Tag Scan always routes. Page/Deep Scan require ``CDP_SCAN_TYPES_ENABLED``.
    """
    if scan_type == SCAN_TYPE_TAG:
        return True
    if scan_type in {SCAN_TYPE_PAGE, SCAN_TYPE_DEEP}:
        from env_defaults import env_cdp_scan_types_enabled

        return env_cdp_scan_types_enabled()
    return False


def assert_scan_type_routing_allowed(scan_type: Optional[str]) -> None:
    """Raise ValueError when an explicit scan_type cannot be routed."""
    if scan_type is None:
        return
    if scan_type not in VALID_SCAN_TYPES:
        raise ValueError(
            f"Unsupported scan_type '{scan_type}'. "
            f"Expected one of: {', '.join(sorted(VALID_SCAN_TYPES))}"
        )
    if scan_type in {SCAN_TYPE_PAGE, SCAN_TYPE_DEEP} and not uses_scan_router(scan_type):
        raise ValueError(
            f"{scan_type} is disabled. Set CDP_SCAN_TYPES_ENABLED=true to enable "
            "Page Scan and Deep Scan routing."
        )


def resolve_planned_progress_url_total(
    request: "AnalyticsPresenceAuditRequest | object",
    technical_details: Optional[dict] = None,
) -> Optional[int]:
    """Best-known page budget for progress UI before crawl discovery finishes."""
    td = technical_details if isinstance(technical_details, dict) else {}
    requested = td.get("requested_urls") or []
    if isinstance(requested, list) and len(requested) > 1:
        return len(requested)

    scan_type = str(td.get("scan_type") or resolve_scan_type(request) or "").strip().lower()
    raw_depth = str(
        getattr(request, "audit_depth", None)
        or td.get("audit_depth_requested")
        or td.get("audit_depth")
        or "single"
    ).strip().lower()
    if raw_depth == "entire":
        raw_depth = "all"

    if scan_type == SCAN_TYPE_TAG or raw_depth == "single":
        return 1
    if scan_type == SCAN_TYPE_PAGE and isinstance(requested, list) and requested:
        return len(requested)
    if raw_depth in {"10", "25", "50", "100"}:
        from core.deep_scan import max_links_for_depth

        return int(max_links_for_depth(raw_depth))
    if isinstance(requested, list) and len(requested) == 1:
        if scan_type == SCAN_TYPE_DEEP and raw_depth in {"all", "entire"}:
            return None
        return 1
    return None
