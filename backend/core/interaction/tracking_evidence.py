"""Attach observed beacon / data-layer evidence to audit scenario rows."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from core.contract.comparator import build_observed_tracking
from core.contract.data_layer_globals import NAMESPACE_DATA_LAYER
from core.contract.provenance import utc_now_iso


def _normalize_beacon_rows(
    beacons: Optional[List[Union[Dict[str, Any], str]]],
) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    for item in beacons or []:
        if isinstance(item, str):
            url = item.strip()
            if url:
                rows.append({"url": url, "post_data": ""})
            continue
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or item.get("raw_url") or "").strip()
        if not url:
            continue
        rows.append(
            {
                "url": url,
                "post_data": str(item.get("post_data") or ""),
            }
        )
    return rows


def _synthesize_page_level_capture(
    pushes: List[Dict[str, Any]],
    *,
    namespace: str = NAMESPACE_DATA_LAYER,
) -> Dict[str, Any]:
    """Build capture envelopes for page-load DL snapshots (no interaction window).

    Interaction probes record before/after windows; infrastructure page-view audits
    only have a page-level push list. Synthesize the minimum fields site-observed
    provenance requires so Auto Heal can authorize deploy from crawled evidence.
    """
    captured_at = utc_now_iso()
    candidates: List[Dict[str, Any]] = []
    for index, push in enumerate(pushes):
        if not isinstance(push, dict):
            continue
        entry_ns = str(push.get("__namespace") or push.get("namespace") or namespace).strip()
        candidates.append(
            {
                "index": index,
                "namespace": entry_ns or namespace,
                "captured_at": captured_at,
                "monotonic_ms": float(index),
                "payload": dict(push),
            }
        )
    count = len(candidates)
    return {
        "datalayer_candidates": candidates,
        "capture_window": {
            "before_count": 0,
            "after_count": count,
            "start_monotonic_ms": 0.0,
            "end_monotonic_ms": float(max(count - 1, 0)),
        },
    }


def attach_observed_tracking_evidence(
    scenario: Dict[str, Any],
    *,
    beacons: Optional[List[Union[Dict[str, Any], str]]] = None,
    datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
    synthesize_page_capture: bool = False,
    data_layer_namespace: str = NAMESPACE_DATA_LAYER,
) -> Dict[str, Any]:
    """Merge observed_contract onto a scenario from captured beacons and DL pushes."""
    result = dict(scenario)
    pushes = [dict(p) for p in (datalayer_pushes or []) if isinstance(p, dict)]
    observed = build_observed_tracking(
        beacons=_normalize_beacon_rows(beacons),
        datalayer_pushes=pushes,
    )
    contract = observed.to_api_dict()
    if synthesize_page_capture and pushes:
        contract.update(
            _synthesize_page_level_capture(
                pushes,
                namespace=str(data_layer_namespace or NAMESPACE_DATA_LAYER).strip()
                or NAMESPACE_DATA_LAYER,
            )
        )
    result["observed_contract"] = contract

    meta = dict(result.get("element_metadata") or {})
    meta["observed_contract"] = contract
    result["element_metadata"] = meta
    return result


def stamp_page_load_observed_evidence(
    scenario: Dict[str, Any],
    *,
    beacons: Optional[List[Union[Dict[str, Any], str]]] = None,
    datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
    fallback_pushes: Optional[List[Dict[str, Any]]] = None,
    data_layer_namespace: str = NAMESPACE_DATA_LAYER,
) -> Dict[str, Any]:
    """Stamp page-load infra rows with site-observed evidence for Auto Heal.

    Prefer real data-layer pushes; fall back to platform-synthesized pushes
    (GA4 collect / AEP page-view markers) when the page-level DL list is empty.
    """
    result = dict(scenario)
    result.setdefault("interaction_filter_key", "page_load")
    pushes = [dict(p) for p in (datalayer_pushes or []) if isinstance(p, dict)]
    if not pushes:
        pushes = [dict(p) for p in (fallback_pushes or []) if isinstance(p, dict)]
    beacon_rows = _normalize_beacon_rows(beacons)
    if not pushes and not beacon_rows:
        return result
    return attach_observed_tracking_evidence(
        result,
        beacons=beacon_rows,
        datalayer_pushes=pushes,
        synthesize_page_capture=bool(pushes),
        data_layer_namespace=data_layer_namespace,
    )


def ga4_events_as_datalayer_pushes(
    events: Optional[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """Convert parsed GA4 collect hits into DL-shaped pushes for page-load contracts."""
    pushes: List[Dict[str, Any]] = []
    for event in events or []:
        if not isinstance(event, dict):
            continue
        name = str(event.get("eventName") or event.get("en") or "").strip()
        if not name:
            continue
        push: Dict[str, Any] = {"event": name}
        params = event.get("parameters")
        if isinstance(params, dict):
            for key, value in params.items():
                if value is None:
                    continue
                push[str(key)] = value
        page_url = str(event.get("pageUrl") or "").strip()
        if page_url:
            push.setdefault("page_location", page_url)
        mid = str(event.get("measurementId") or "").strip()
        if mid and mid != "unknown":
            push.setdefault("measurement_id", mid)
        pushes.append(push)
    return pushes


def aep_page_view_fallback_pushes(
    *,
    page_view_valid: bool,
    page_view_evidence: Optional[List[Any]] = None,
) -> List[Dict[str, Any]]:
    """Build a minimal page-view push when Edge evidence exists but DL is empty."""
    if not page_view_valid and not page_view_evidence:
        return []
    push: Dict[str, Any] = {
        "event": "page_view",
        "eventType": "web.webpagedetails.pageViews",
    }
    evidence = [
        str(item).strip()
        for item in (page_view_evidence or [])
        if str(item or "").strip()
    ]
    if evidence:
        push["evidence"] = evidence[:5]
    return [push]
