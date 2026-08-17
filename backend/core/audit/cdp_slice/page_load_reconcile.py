"""Opt-in page_load restamp when a page-view beacon already exists on the page.

Default OFF (``AUDIT_PAGE_LOAD_RECONCILE``). Isolated so the feature can be
removed by deleting this file and the ``if env_audit_page_load_reconcile()``
call sites. Does not change wait/miss defaults or other interaction keys.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

_PAGE_LOAD_KEYS = frozenset({"page_load", "page_view"})
_PLATFORM_LABELS = {
    "gtm": "GTM/GA4",
    "launch": "Adobe Analytics",
    "aep_websdk": "AEP",
}


def reconcile_enabled() -> bool:
    try:
        from env_defaults import env_audit_page_load_reconcile

        return bool(env_audit_page_load_reconcile())
    except Exception:
        return False


def _is_page_load_row(row: Dict[str, Any]) -> bool:
    key = str(row.get("interaction_filter_key") or "").strip().lower()
    return key in _PAGE_LOAD_KEYS


def _evidence_url_body(item: Any) -> Tuple[str, str]:
    if isinstance(item, dict):
        return str(item.get("url") or "").strip(), str(item.get("body") or "")
    text = str(item or "").strip()
    if not text:
        return "", ""
    if text.lower().startswith("url="):
        text = text[4:].strip()
    return text, ""


def _is_page_view_hit(platform: str, url: str, body: str) -> bool:
    if not url:
        return False
    from core.audit.cdp_slice.beacon import is_page_view_beacon

    return bool(is_page_view_beacon(platform, url, body))


def find_page_view_beacon(
    bucket: Optional[List[Dict[str, Any]]],
    platform: str,
    sibling_scenarios: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    """First real page-view hit. May reuse a hit already used by another key."""
    for item in bucket or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        body = str(item.get("body") or "")
        if _is_page_view_hit(platform, url, body):
            found = dict(item)
            found.setdefault("platform", platform)
            found["reconcile_source"] = "bucket"
            return found

    for row in sibling_scenarios or []:
        if not isinstance(row, dict) or _is_page_load_row(row):
            continue
        for ev in row.get("evidence") or []:
            url, body = _evidence_url_body(ev)
            if _is_page_view_hit(platform, url, body):
                return {
                    "url": url,
                    "body": body,
                    "platform": platform,
                    "reconcile_source": "sibling_evidence",
                }
    return None


def _payload_evidence(beacon: Dict[str, Any], platform: str) -> List[str]:
    from core.audit.cdp_slice.beacon import extract_payload_summary

    url = str(beacon.get("url") or "")
    body = str(beacon.get("body") or "")
    plat = str(beacon.get("platform") or platform)
    lines: List[str] = []
    if url:
        lines.append(f"url={url[:240]}")
        lines.append(url)
    summary = extract_payload_summary(plat, url, body)
    for key, value in summary.items():
        if value not in ("", None):
            lines.append(f"{key}={value}")
    return lines[:8]


def _upgrade_page_load_row(
    row: Dict[str, Any],
    beacon: Dict[str, Any],
    platform: str,
) -> None:
    label = _PLATFORM_LABELS.get(platform, platform)
    row["status"] = "PASS"
    row["status_label"] = "PASS"
    row["validation_layer"] = "presence"
    details = f"{label} page view beacon observed (reconciled)."
    row["details"] = details
    row["ui_details"] = details
    row["evidence"] = _payload_evidence(beacon, platform)
    row["recommendation"] = "Tracking looks correct."
    if str(row.get("blocked_reason") or "") == "delayed_miss":
        row.pop("blocked_reason", None)
    if str(row.get("gap_code") or "") == "delayed_miss":
        row.pop("gap_code", None)
    meta = dict(row.get("element_metadata") or {})
    meta["page_load_reconciled"] = True
    meta["page_load_reconcile_source"] = str(
        beacon.get("reconcile_source") or "bucket"
    )
    row["element_metadata"] = meta


def reconcile_page_load_scenarios(
    scenarios: List[Dict[str, Any]],
    *,
    bucket: Optional[List[Dict[str, Any]]] = None,
    platform: str,
) -> List[Dict[str, Any]]:
    """Restamp FAIL page_load to PASS when a page-view beacon exists.

    No-op when the env flag is off. Does not modify other interaction keys.
    """
    if not reconcile_enabled():
        return scenarios
    if not scenarios:
        return scenarios

    beacon = find_page_view_beacon(bucket, platform, sibling_scenarios=scenarios)
    if beacon is None:
        return scenarios

    for row in scenarios:
        if not isinstance(row, dict) or not _is_page_load_row(row):
            continue
        status = str(row.get("status") or "").strip().upper()
        if status == "PASS" or status == "INFO":
            continue
        _upgrade_page_load_row(row, beacon, platform)
    return scenarios
