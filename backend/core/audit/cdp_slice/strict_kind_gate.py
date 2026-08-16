"""Opt-in: non-page_load rows cannot PASS on a page-view-only hit.

Default OFF (``AUDIT_STRICT_INTERACTION_KIND``). Isolated so the feature can
be removed by deleting this file and the ``if env_audit_strict_interaction_kind()``
call sites. Does not change wait/miss defaults or page_load verdicts.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

_PAGE_LOAD_KEYS = frozenset({"page_load", "page_view"})
_PLATFORM_LABELS = {
    "gtm": "GTM/GA4",
    "launch": "Adobe Analytics",
    "aep_websdk": "AEP",
}


def gate_enabled() -> bool:
    try:
        from env_defaults import env_audit_strict_interaction_kind

        return bool(env_audit_strict_interaction_kind())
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


def _looks_like_url(text: str) -> bool:
    lowered = text.lower()
    return lowered.startswith("http://") or lowered.startswith("https://")


def _is_page_view_hit(platform: str, url: str, body: str) -> bool:
    if not url:
        return False
    from core.audit.cdp_slice.beacon import is_page_view_beacon

    return bool(is_page_view_beacon(platform, url, body))


def _hits_from_row(
    row: Dict[str, Any],
    bucket: Optional[List[Dict[str, Any]]],
) -> List[Tuple[str, str]]:
    hits: List[Tuple[str, str]] = []
    seen: set[str] = set()

    def _add(url: str, body: str) -> None:
        url = str(url or "").strip()
        if not url or not _looks_like_url(url):
            return
        token = f"{url}|{body}"
        if token in seen:
            return
        seen.add(token)
        hits.append((url, str(body or "")))

    for item in row.get("evidence") or []:
        url, body = _evidence_url_body(item)
        _add(url, body)

    hit_ids = {str(i) for i in (row.get("hit_ids") or []) if i}
    if hit_ids and bucket:
        for item in bucket:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "")
            body = str(item.get("body") or "")
            rid = str(item.get("request_id") or "").strip()
            cdp_rid = str(item.get("cdp_request_id") or "").strip()
            item_id = (
                f"rid:{rid}"
                if rid
                else (f"cdp:{cdp_rid}" if cdp_rid else f"url:{url}|blen:{len(body)}")
            )
            if item_id in hit_ids or url in hit_ids:
                _add(url, body)
    return hits


def row_is_page_view_only(
    row: Dict[str, Any],
    *,
    bucket: Optional[List[Dict[str, Any]]] = None,
    platform: str,
) -> bool:
    """True when the row's assigned hits are classifiable and all are page views."""
    hits = _hits_from_row(row, bucket)
    if not hits:
        return False
    page_view_n = 0
    other_n = 0
    for url, body in hits:
        if _is_page_view_hit(platform, url, body):
            page_view_n += 1
        else:
            other_n += 1
    return page_view_n > 0 and other_n == 0


def _downgrade_wrong_kind_row(row: Dict[str, Any], platform: str) -> None:
    label = _PLATFORM_LABELS.get(platform, platform)
    details = (
        f"Wrong kind seen: {label} page view only "
        "(not an interaction beacon)."
    )
    row["status"] = "FAIL"
    row["status_label"] = "FAIL"
    row["details"] = details
    row["ui_details"] = details
    row["recommendation"] = (
        "Interaction did not send a matching event; a page view was observed instead."
    )
    meta = dict(row.get("element_metadata") or {})
    meta["strict_kind_gated"] = True
    meta["strict_kind_reason"] = "page_view_only"
    row["element_metadata"] = meta


def apply_strict_interaction_kind(
    scenarios: List[Dict[str, Any]],
    *,
    bucket: Optional[List[Dict[str, Any]]] = None,
    platform: str,
) -> List[Dict[str, Any]]:
    """Force FAIL when a non-page_load PASS row only has page-view evidence.

    No-op when the env flag is off. Does not modify page_load / page_view rows.
    Keeps the page-view URL in evidence as proof of the wrong kind.
    """
    if not gate_enabled():
        return scenarios
    if not scenarios:
        return scenarios

    for row in scenarios:
        if not isinstance(row, dict) or _is_page_load_row(row):
            continue
        status = str(row.get("status") or "").strip().upper()
        if status != "PASS":
            continue
        if not row_is_page_view_only(row, bucket=bucket, platform=platform):
            continue
        _downgrade_wrong_kind_row(row, platform)
    return scenarios
