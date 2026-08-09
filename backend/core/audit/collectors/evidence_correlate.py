"""Correlate Event + Tracking + Network collector evidence for one evidence window.

Phase 3: joins the three collector drains into a compact summary for
``evidence_window.correlation``, details-log sections, and optional ``ui_details``
suffix. Does **not** change PASS/FAIL (Network remains the beacon source of truth).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Mapping, Optional, Sequence


NONE_PLACEHOLDER = "(none)"

logger = logging.getLogger(__name__)


def _as_dict(value: Any) -> Dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _truncate(text: str, limit: int = 160) -> str:
    value = " ".join(str(text or "").split())
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 1)] + "..."


def _event_layer(events: Dict[str, Any]) -> Dict[str, Any]:
    types = [
        str(t).strip()
        for t in (events.get("types_seen") or [])
        if str(t).strip()
    ]
    count = int(events.get("event_count") or len(events.get("events") or []) or 0)
    return {
        "present": count > 0,
        "count": count,
        "types": types,
        "matched_expected": bool(events.get("matched_expected")),
        "miss_reason": str(events.get("miss_reason") or "").strip(),
        "expected_types": list(events.get("expected_types") or []),
    }


def _tracking_layer(tracking: Dict[str, Any]) -> Dict[str, Any]:
    push_count = int(tracking.get("push_count") or len(tracking.get("pushes") or []) or 0)
    satellite = int(
        tracking.get("satellite_track_count")
        or len(tracking.get("satellite_tracks") or [])
        or 0
    )
    alloy = int(
        tracking.get("alloy_call_count") or len(tracking.get("alloy_calls") or []) or 0
    )
    return {
        "present": bool(push_count or satellite or alloy),
        "push_count": push_count,
        "satellite_track_count": satellite,
        "alloy_call_count": alloy,
    }


def _network_layer(
    *,
    matched: bool,
    beacon_count: int,
    best_beacon_url: str,
    best_beacon_summary: Optional[Mapping[str, Any]],
) -> Dict[str, Any]:
    summary = _as_dict(best_beacon_summary)
    return {
        "present": bool(matched or beacon_count > 0),
        "matched": bool(matched),
        "beacon_count": max(0, int(beacon_count or 0)),
        "best_url": str(best_beacon_url or "").strip(),
        "best_summary": summary,
    }


def _soft_hints(
    event: Dict[str, Any],
    tracking: Dict[str, Any],
    network: Dict[str, Any],
) -> List[str]:
    hints: List[str] = []
    miss = str(event.get("miss_reason") or "").strip()
    if miss:
        hints.append(miss)
    if event.get("present") and not tracking.get("present") and not network.get("matched"):
        hints.append("event_without_tracking")
    if tracking.get("present") and not network.get("matched"):
        hints.append("tracking_without_beacon")
    if network.get("matched") and not tracking.get("present"):
        hints.append("beacon_without_tracking_api")
    if network.get("matched") and event.get("present") is False and not miss:
        # Exercise may be unobservable (closed shadow) while beacon still fired.
        hints.append("beacon_without_dom_event")
    # De-dupe while preserving order
    seen = set()
    out: List[str] = []
    for hint in hints:
        if hint and hint not in seen:
            seen.add(hint)
            out.append(hint)
    return out


def _summary_line(
    event: Dict[str, Any],
    tracking: Dict[str, Any],
    network: Dict[str, Any],
) -> str:
    if event.get("present"):
        types = ",".join(event.get("types") or []) or "events"
        e_part = f"E=yes({types})"
    elif event.get("miss_reason"):
        e_part = f"E=no({event.get('miss_reason')})"
    else:
        e_part = "E=n/a"

    if tracking.get("present"):
        bits = []
        if tracking.get("push_count"):
            bits.append(f"{tracking['push_count']}push")
        if tracking.get("satellite_track_count"):
            bits.append(f"{tracking['satellite_track_count']}sat")
        if tracking.get("alloy_call_count"):
            bits.append(f"{tracking['alloy_call_count']}alloy")
        t_part = f"T=yes({'+'.join(bits) or 'api'})"
    else:
        t_part = "T=no"

    if network.get("matched"):
        n_part = "N=yes"
    elif network.get("beacon_count"):
        n_part = f"N=partial({network['beacon_count']})"
    else:
        n_part = "N=no"

    return f"{e_part} {t_part} {n_part}"


def _ui_suffix(summary: str) -> str:
    return f"collectors: {summary}"


def _event_log_lines(events: Dict[str, Any], *, limit: int = 8) -> List[str]:
    rows = list(events.get("events") or [])[: max(0, limit)]
    if not rows:
        miss = str(events.get("miss_reason") or "").strip()
        if miss:
            return [f"(none - {miss})"]
        return [NONE_PLACEHOLDER]
    lines: List[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        typ = str(row.get("type") or "?")
        tag = str(row.get("tag") or "")
        hint = str(row.get("selectorHint") or row.get("id") or "")
        uid = str(row.get("targetAuditUid") or "")
        piece = f"{typ}"
        if tag:
            piece += f" {tag}"
        if hint:
            piece += f" {hint}"
        if uid:
            piece += f" uid={uid}"
        lines.append(_truncate(piece, 200))
    return lines or [NONE_PLACEHOLDER]


def _tracking_log_lines(tracking: Dict[str, Any], *, limit: int = 8) -> List[str]:
    lines: List[str] = []
    for entry in list(tracking.get("pushes") or [])[:limit]:
        if not isinstance(entry, dict):
            continue
        ns = str(entry.get("namespace") or "push")
        payload = entry.get("payload") if isinstance(entry.get("payload"), dict) else {}
        event_name = str(
            payload.get("event") or payload.get("eventName") or entry.get("capture_kind") or ""
        )
        lines.append(_truncate(f"{ns} event={event_name or '(object)'}", 200))
    for entry in list(tracking.get("satellite_tracks") or [])[:limit]:
        if not isinstance(entry, dict):
            continue
        payload = entry.get("payload") if isinstance(entry.get("payload"), dict) else {}
        name = str(payload.get("event") or payload.get("eventName") or "")
        lines.append(_truncate(f"_satellite.track name={name or '?'}", 200))
    for entry in list(tracking.get("alloy_calls") or [])[:limit]:
        if not isinstance(entry, dict):
            continue
        cmd = str(entry.get("command") or "alloy")
        et = str(entry.get("eventType") or "")
        lines.append(_truncate(f"alloy({cmd}) eventType={et or '?'}", 200))
    return lines or [NONE_PLACEHOLDER]


def _network_log_lines(
    network: Dict[str, Any],
    *,
    limit: int = 4,
) -> List[str]:
    if network.get("matched"):
        url = _truncate(str(network.get("best_url") or ""), 180)
        summary = network.get("best_summary") or {}
        extra = ""
        if isinstance(summary, dict) and summary:
            kind = str(
                summary.get("kind")
                or summary.get("event_type")
                or summary.get("event")
                or ""
            ).strip()
            if kind:
                extra = f" kind={kind}"
        return [f"matched{extra} url={url or '(unknown)'}"]
    count = int(network.get("beacon_count") or 0)
    if count:
        return [f"unmatched platform beacons in window: {count}"]
    return [NONE_PLACEHOLDER]


def correlate_collectors(
    *,
    events: Optional[Mapping[str, Any]] = None,
    tracking: Optional[Mapping[str, Any]] = None,
    network_matched: bool = False,
    network_beacon_count: int = 0,
    best_beacon_url: str = "",
    best_beacon_summary: Optional[Mapping[str, Any]] = None,
    filter_key: str = "",
) -> Dict[str, Any]:
    """Join E+T+N into one correlation payload for evidence windows / logs."""
    events_d = _as_dict(events)
    tracking_d = _as_dict(tracking)
    event = _event_layer(events_d)
    tracking_layer = _tracking_layer(tracking_d)
    network = _network_layer(
        matched=network_matched,
        beacon_count=network_beacon_count,
        best_beacon_url=best_beacon_url,
        best_beacon_summary=best_beacon_summary,
    )
    summary = _summary_line(event, tracking_layer, network)
    hints = _soft_hints(event, tracking_layer, network)
    result = {
        "filter_key": str(filter_key or "").strip(),
        "layers": {
            "event": event,
            "tracking": tracking_layer,
            "network": network,
        },
        "summary": summary,
        "ui_suffix": _ui_suffix(summary),
        "hints": hints,
        "log_sections": {
            "EVENT_TIMELINE": _event_log_lines(events_d),
            "TRACKING_CALLS": _tracking_log_lines(tracking_d),
            "NETWORK_BEACONS": _network_log_lines(network),
        },
    }
    logger.debug(
        "Collector correlation key=%s summary=%s hints=%s",
        filter_key or "-",
        summary,
        ",".join(hints) if hints else "-",
    )
    return result


def correlate_from_evidence_window(
    window: Optional[Mapping[str, Any]],
    *,
    filter_key: str = "",
) -> Dict[str, Any]:
    """Build correlation from an existing evidence_window dict."""
    win = _as_dict(window)
    if win.get("correlation") and isinstance(win["correlation"], Mapping):
        # Already correlated - return a copy.
        return dict(win["correlation"])
    return correlate_collectors(
        events=win.get("events") if isinstance(win.get("events"), Mapping) else None,
        tracking=win.get("tracking") if isinstance(win.get("tracking"), Mapping) else None,
        network_matched=bool(win.get("matched")),
        network_beacon_count=int(
            win.get("platform_beacon_count") or win.get("window_count") or 0
        ),
        best_beacon_url=str(win.get("best_beacon_url") or ""),
        best_beacon_summary=win.get("best_beacon_summary")
        if isinstance(win.get("best_beacon_summary"), Mapping)
        else None,
        filter_key=filter_key or str(win.get("control_label") or ""),
    )


def append_collector_ui_suffix(details: str, correlation: Optional[Mapping[str, Any]]) -> str:
    """Append a short collectors suffix to ui_details / details (idempotent)."""
    base = str(details or "").rstrip()
    corr = _as_dict(correlation)
    suffix = str(corr.get("ui_suffix") or "").strip()
    if not suffix:
        return base
    if "collectors:" in base.lower():
        return base
    if not base:
        return suffix
    combined = f"{base} | {suffix}"
    if len(combined) > 3900:
        return combined[:3897] + "..."
    return combined


def format_correlation_log_lines(
    correlation: Optional[Mapping[str, Any]],
    *,
    stamp: str = "",
    indent: str = "            ",
) -> List[str]:
    """Render EVENT_TIMELINE / TRACKING_CALLS / NETWORK_BEACONS lines for details logs."""
    corr = _as_dict(correlation)
    if not corr:
        return []
    prefix = f"[{stamp}] {indent}" if stamp else indent
    lines: List[str] = []
    summary = str(corr.get("summary") or "").strip()
    if summary:
        lines.append(f"{prefix}collectors: {summary}")
    hints = [str(h) for h in (corr.get("hints") or []) if str(h).strip()]
    if hints:
        lines.append(f"{prefix}collector_hints: {', '.join(hints[:6])}")
    sections = corr.get("log_sections") if isinstance(corr.get("log_sections"), Mapping) else {}
    for name in ("EVENT_TIMELINE", "TRACKING_CALLS", "NETWORK_BEACONS"):
        entries = sections.get(name) if isinstance(sections, Mapping) else None
        if not isinstance(entries, Sequence) or not entries:
            continue
        lines.append(f"{prefix}--- {name} ---")
        for entry in list(entries)[:12]:
            lines.append(f"{prefix}  {entry}")
    return lines


def attach_correlation_to_window(
    window: Dict[str, Any],
    *,
    filter_key: str = "",
) -> Dict[str, Any]:
    """Mutate/return evidence_window with ``correlation`` attached."""
    if not isinstance(window, dict):
        return {}
    window["correlation"] = correlate_from_evidence_window(window, filter_key=filter_key)
    return window


__all__ = [
    "append_collector_ui_suffix",
    "attach_correlation_to_window",
    "correlate_collectors",
    "correlate_from_evidence_window",
    "format_correlation_log_lines",
]
