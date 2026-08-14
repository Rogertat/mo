"""Structured detection-trace events for Tag Diagnostics (Phase 7).

Additive logging helpers so audit logs can answer why an element was excluded,
how a beacon wait resolved, consent state, and mapping resolution — without
changing verdict semantics.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger("audit.detection")

EVENT_ELEMENT_EXCLUDED = "element_excluded_from_scope"
EVENT_BEACON_WAIT = "beacon_wait_result"
EVENT_CONSENT_STATE = "consent_state"
EVENT_MAPPING_RESOLUTION = "mapping_resolution"
EVENT_INTERACTION_STARTED = "interaction_started"
EVENT_INTERACTION_COMPLETED = "interaction_completed"


def _emit(event: str, payload: Dict[str, Any], audit_logger: Any = None) -> None:
    safe = {k: v for k, v in (payload or {}).items() if v is not None}
    try:
        logger.info("%s %s", event, json.dumps(safe, default=str, sort_keys=True))
    except Exception:
        logger.info("%s %r", event, safe)
    if audit_logger is None:
        return
    try:
        # Prefer structured call if the logger exposes it; else string line.
        if hasattr(audit_logger, "event") and callable(getattr(audit_logger, "event")):
            audit_logger.event(event, safe)
        elif hasattr(audit_logger, "info"):
            audit_logger.info("%s %s", event, json.dumps(safe, default=str, sort_keys=True))
    except Exception:
        pass


def log_element_excluded_from_scope(
    *,
    element: str,
    key: str,
    rule: Optional[str] = None,
    confidence: Optional[float] = None,
    audit_logger: Any = None,
) -> None:
    _emit(
        EVENT_ELEMENT_EXCLUDED,
        {
            "element": str(element or "")[:240],
            "key": str(key or ""),
            "rule": rule,
            "confidence": confidence,
        },
        audit_logger=audit_logger,
    )


def summarize_beacon_entries(
    beacons: Optional[List[Dict[str, Any]]],
    *,
    limit: int = 12,
) -> List[Dict[str, Any]]:
    """Compact beacon rows for structured interaction logs."""
    rows: List[Dict[str, Any]] = []
    for beacon in (beacons or [])[: max(0, int(limit))]:
        if not isinstance(beacon, dict):
            continue
        body = beacon.get("body")
        if body in (None, "") and beacon.get("post_data") not in (None, ""):
            body = beacon.get("post_data")
        rows.append(
            {
                "url": str(beacon.get("url") or "")[:240],
                "platform": str(beacon.get("platform") or ""),
                "method": str(beacon.get("method") or ""),
                "source": str(beacon.get("source") or ""),
                "kind": str(beacon.get("kind") or ""),
                "body_preview": str(body or "")[:160],
            }
        )
    return rows


def log_beacon_wait_result(
    *,
    kind_expected: str,
    matched: bool,
    other_kinds: str = "none",
    platform_id: str = "",
    timeout_s: Optional[float] = None,
    filter_key: str = "",
    control_label: str = "",
    action: str = "",
    selector: str = "",
    since_index: Optional[int] = None,
    window_beacon_count: Optional[int] = None,
    beacons: Optional[List[Dict[str, Any]]] = None,
    audit_logger: Any = None,
) -> None:
    payload: Dict[str, Any] = {
        "kind_expected": str(kind_expected or "any"),
        "matched": bool(matched),
        "other_kinds": str(other_kinds or "none"),
        "platform_id": str(platform_id or ""),
        "timeout_s": timeout_s,
        "filter_key": str(filter_key or "") or None,
        "control_label": str(control_label or "")[:120] or None,
        "action": str(action or "") or None,
        "selector": str(selector or "")[:200] or None,
        "since_index": since_index,
        "window_beacon_count": window_beacon_count,
    }
    summarized = summarize_beacon_entries(beacons)
    if summarized:
        payload["beacons"] = summarized
    _emit(EVENT_BEACON_WAIT, payload, audit_logger=audit_logger)


def log_interaction_started(
    *,
    url: str,
    filter_key: str,
    platform_id: str = "",
    action: str = "",
    control_label: str = "",
    selector: str = "",
    mapped_keys: Optional[List[str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    since_index: Optional[int] = None,
    audit_logger: Any = None,
) -> None:
    _emit(
        EVENT_INTERACTION_STARTED,
        {
            "url": str(url or "")[:240],
            "filter_key": str(filter_key or ""),
            "platform_id": str(platform_id or ""),
            "action": str(action or ""),
            "control_label": str(control_label or "")[:120],
            "selector": str(selector or "")[:200],
            "mapped_keys": list(mapped_keys or [])[:20] or None,
            "since_index": since_index,
            "metadata": metadata or None,
        },
        audit_logger=audit_logger,
    )


def log_interaction_completed(
    *,
    url: str,
    filter_key: str,
    platform_id: str = "",
    action: str = "",
    control_label: str = "",
    selector: str = "",
    status: str = "",
    detail: str = "",
    duration_s: Optional[float] = None,
    metadata: Optional[Dict[str, Any]] = None,
    evidence_window: Optional[Dict[str, Any]] = None,
    beacons: Optional[List[Dict[str, Any]]] = None,
    audit_logger: Any = None,
) -> None:
    payload: Dict[str, Any] = {
        "url": str(url or "")[:240],
        "filter_key": str(filter_key or ""),
        "platform_id": str(platform_id or ""),
        "action": str(action or ""),
        "control_label": str(control_label or "")[:120],
        "selector": str(selector or "")[:200],
        "status": str(status or "").upper(),
        "detail": str(detail or "")[:400],
        "duration_s": round(float(duration_s), 3) if duration_s is not None else None,
        "metadata": metadata or None,
    }
    if isinstance(evidence_window, dict):
        payload["evidence_window"] = {
            "matched": evidence_window.get("matched"),
            "window_count": evidence_window.get("window_count"),
            "platform_beacon_count": evidence_window.get("platform_beacon_count"),
            "best_beacon_url": str(evidence_window.get("best_beacon_url") or "")[:240]
            or None,
            "best_beacon_summary": evidence_window.get("best_beacon_summary"),
            "not_observed_reason": evidence_window.get("not_observed_reason"),
        }
    summarized = summarize_beacon_entries(beacons)
    if summarized:
        payload["beacons"] = summarized
    _emit(EVENT_INTERACTION_COMPLETED, payload, audit_logger=audit_logger)


def log_consent_state(
    *,
    vendor: str = "",
    accepted: bool = False,
    recollected: bool = False,
    cmp_detected: bool = False,
    reloaded: bool = False,
    audit_logger: Any = None,
) -> None:
    _emit(
        EVENT_CONSENT_STATE,
        {
            "vendor": str(vendor or ""),
            "accepted": bool(accepted),
            "recollected": bool(recollected),
            "cmp_detected": bool(cmp_detected),
            "reloaded": bool(reloaded),
        },
        audit_logger=audit_logger,
    )


def log_mapping_resolution(
    *,
    metric: str,
    matched_rule: Optional[str] = None,
    matched_field: Optional[str] = None,
    trigger_resolution: Optional[str] = None,
    classification: Optional[str] = None,
    reason_code: Optional[str] = None,
    audit_logger: Any = None,
) -> None:
    _emit(
        EVENT_MAPPING_RESOLUTION,
        {
            "metric": str(metric or "")[:240],
            "matched_rule": matched_rule,
            "matched_field": matched_field,
            "trigger_resolution": trigger_resolution,
            "classification": classification,
            "reason_code": reason_code,
        },
        audit_logger=audit_logger,
    )
