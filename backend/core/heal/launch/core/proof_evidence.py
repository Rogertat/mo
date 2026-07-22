"""Beacon evidence evaluation for runtime proof (correlation eVar + event match)."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional

from core.heal.launch.core.runtime_proof import (
    SS_BEACON_PATH_RE,
    beacon_has_event,
    parse_ss_beacon_url,
)

_CORRELATION_EVAR_HINTS = ("heal_correlation", "_heal_correlation")
_PAGE_VIEW_AUDIT_SCENARIOS = frozenset({"adobe_page_view"})


def row_uses_page_view_audit_proof(row: Dict[str, Any]) -> bool:
    """True when proof should mirror the adobe_page_view audit (beacon + RSID + PageName)."""
    scenario = str(row.get("scenario_id") or "").strip().lower()
    if scenario in _PAGE_VIEW_AUDIT_SCENARIOS:
        return True
    return str(row.get("proof_evidence_mode") or "").strip().lower() == "page_view_audit"


def filter_ss_beacon_urls(urls: Iterable[str]) -> List[str]:
    """Return only Adobe Analytics /b/ss/ beacon URLs."""
    return [url for url in urls if SS_BEACON_PATH_RE.search(str(url or ""))]


def beacon_carries_correlation_id(beacon_url: str, correlation_id: str) -> bool:
    """True when a beacon query carries the heal correlation ID in any eVar or param."""
    cid = str(correlation_id or "").strip()
    if not cid:
        return False
    if cid in str(beacon_url or ""):
        return True
    parsed = parse_ss_beacon_url(beacon_url)
    for value in (parsed.get("evars") or {}).values():
        if cid in str(value):
            return True
    for key, values in (parsed.get("raw_params") or {}).items():
        key_text = str(key or "").lower()
        if any(hint in key_text for hint in _CORRELATION_EVAR_HINTS):
            if isinstance(values, list):
                if any(cid in str(item) for item in values):
                    return True
            elif cid in str(values):
                return True
    return False


def beacon_matches_expected_event(
    beacon_url: str,
    *,
    datalayer_event_name: str = "",
    event_id: Any = None,
) -> bool:
    """True when beacon events or payload suggest the expected interaction fired."""
    event_name = str(datalayer_event_name or "").strip().lower()
    parsed = parse_ss_beacon_url(beacon_url)
    events_param = str(parsed.get("events") or "")
    if event_id and beacon_has_event(events_param, event_id):
        return True
    pev2 = str(parsed.get("pev2") or "").strip().lower()
    if event_name and event_name in pev2:
        return True
    if not event_name:
        return bool(events_param.strip() or pev2)
    raw_text = str(beacon_url or "").lower()
    if event_name and event_name in raw_text:
        return True
    for value in (parsed.get("evars") or {}).values():
        value_text = str(value).lower()
        if event_name and event_name in value_text:
            return True
        stem = event_name.replace("interaction", "").strip()
        if stem and stem in value_text:
            return True
    # Interaction link beacons (pe=lnk_o) with populated eVars count as a match
    # when the audit already observed tracking for this interaction type.
    if event_name and str(parsed.get("pe") or "").strip().lower() in {"lnk_o", "lnk_e", "lnk_d"}:
        if any(str(value or "").strip() for value in (parsed.get("evars") or {}).values()):
            return True
    return bool(events_param.strip())


def beacon_satisfies_adobe_page_view_audit(beacon_url: str) -> bool:
    """Match ``adobe_page_view`` audit: one page-view /b/ss/ hit with RSID and PageName."""
    from core.platform.launch.analytics_beacon import is_page_view_beacon, parse_ss_beacon

    url = str(beacon_url or "").strip()
    if not url or not is_page_view_beacon(url):
        return False
    parsed = parse_ss_beacon(url)
    rsids = [str(r).strip() for r in (parsed.get("reportSuites") or []) if str(r or "").strip()]
    if not rsids:
        rsid = str(parsed.get("reportSuite") or "").strip()
        if rsid:
            rsids = [part.strip() for part in rsid.split(",") if part.strip()]
    pagename = str(parsed.get("pageName") or "").strip()
    return bool(rsids) and bool(pagename)


def evaluate_adobe_page_view_proof_evidence(
    beacon_urls: Iterable[str],
    *,
    correlation_id: str = "",
) -> Dict[str, Any]:
    """Proof evidence for listen-mode page-view heals (audit criteria, not correlation-only)."""
    ss_urls = filter_ss_beacon_urls(beacon_urls)
    audit_matches = [url for url in ss_urls if beacon_satisfies_adobe_page_view_audit(url)]
    correlation_urls = [
        url for url in ss_urls if correlation_id and beacon_carries_correlation_id(url, correlation_id)
    ]
    has_correlation = bool(correlation_urls)
    matched = bool(audit_matches)
    if has_correlation:
        matched = True
    samples = audit_matches[:3] or correlation_urls[:3] or ss_urls[:3]
    return {
        "beacon_count": len(ss_urls),
        "matched_event_name": matched,
        "has_correlation_id": has_correlation,
        "page_view_audit_pass": bool(audit_matches),
        "samples": samples,
        "control_fired": False,
    }


def evaluate_proof_driver_evidence(
    beacon_urls: Iterable[str],
    *,
    correlation_id: str,
    datalayer_event_name: str = "",
    event_id: Any = None,
) -> Dict[str, Any]:
    """
    Build RuntimeProofRunner evidence from captured beacon URLs.

    Returns dict with beacon_count, matched_event_name, has_correlation_id, samples.
    """
    ss_urls = filter_ss_beacon_urls(beacon_urls)
    matched_urls: List[str] = []
    correlation_urls: List[str] = []

    for url in ss_urls:
        if beacon_matches_expected_event(
            url,
            datalayer_event_name=datalayer_event_name,
            event_id=event_id,
        ):
            matched_urls.append(url)
        if beacon_carries_correlation_id(url, correlation_id):
            correlation_urls.append(url)

    has_correlation = bool(correlation_urls)
    matched_event = bool(matched_urls)
    # Correlation-bearing beacons are the strongest proof signal.
    if has_correlation:
        matched_event = True

    samples = correlation_urls[:3] or matched_urls[:3] or ss_urls[:3]
    return {
        "beacon_count": len(ss_urls),
        "matched_event_name": matched_event,
        "has_correlation_id": has_correlation,
        "samples": samples,
        "control_fired": False,
    }


def evaluate_negative_control_evidence(
    beacon_urls: Iterable[str],
    *,
    datalayer_event_name: str = "",
    event_id: Any = None,
) -> Dict[str, Any]:
    """Return control_fired=True when row event appears without intentional interaction."""
    ss_urls = filter_ss_beacon_urls(beacon_urls)
    bleed = any(
        beacon_matches_expected_event(
            url,
            datalayer_event_name=datalayer_event_name,
            event_id=event_id,
        )
        for url in ss_urls
    )
    return {
        "beacon_count": len(ss_urls),
        "matched_event_name": False,
        "has_correlation_id": False,
        "samples": ss_urls[:3],
        "control_fired": bleed,
    }


__all__ = [
    "beacon_carries_correlation_id",
    "beacon_matches_expected_event",
    "beacon_satisfies_adobe_page_view_audit",
    "evaluate_adobe_page_view_proof_evidence",
    "evaluate_negative_control_evidence",
    "evaluate_proof_driver_evidence",
    "filter_ss_beacon_urls",
    "row_uses_page_view_audit_proof",
]
