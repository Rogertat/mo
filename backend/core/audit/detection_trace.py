"""Structured detection-trace events for Tag Diagnostics (Phase 7).

Additive logging helpers so audit logs can answer why an element was excluded,
how a beacon wait resolved, consent state, and mapping resolution — without
changing verdict semantics.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger("audit.detection")

EVENT_ELEMENT_EXCLUDED = "element_excluded_from_scope"
EVENT_BEACON_WAIT = "beacon_wait_result"
EVENT_CONSENT_STATE = "consent_state"
EVENT_MAPPING_RESOLUTION = "mapping_resolution"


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


def log_beacon_wait_result(
    *,
    kind_expected: str,
    matched: bool,
    other_kinds: str = "none",
    platform_id: str = "",
    timeout_s: Optional[float] = None,
    audit_logger: Any = None,
) -> None:
    _emit(
        EVENT_BEACON_WAIT,
        {
            "kind_expected": str(kind_expected or "any"),
            "matched": bool(matched),
            "other_kinds": str(other_kinds or "none"),
            "platform_id": str(platform_id or ""),
            "timeout_s": timeout_s,
        },
        audit_logger=audit_logger,
    )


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
