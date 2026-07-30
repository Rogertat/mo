"""Evidence-window helpers for CDP interaction scenarios (Phase 5 / E5-S4)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def build_evidence_window(
    beacons: List[Dict[str, Any]],
    *,
    platform_id: str,
    since: int = 0,
    prefer: Optional[str] = None,
    control_label: str = "",
    action_id: str = "",
    frame_id: str = "",
    started_at_ms: int = 0,
) -> Dict[str, Any]:
    """Return compact metadata describing the correlation window for a scenario."""
    from core.audit.cdp_slice.beacon import (
        extract_payload_summary,
        filter_platform_beacons,
        pick_evidence_beacon,
    )

    since = max(0, int(since or 0))
    started_at_ms = max(0, int(started_at_ms or 0))
    window = list(beacons[since:])
    if started_at_ms:
        window = [
            beacon
            for beacon in window
            if int(beacon.get("ts_ms") or beacon.get("timestamp_ms") or 0) >= started_at_ms
        ] or window
    platform_beacons = filter_platform_beacons(window, platform_id)
    best = pick_evidence_beacon(window, platform_id, prefer=prefer)
    summary: Dict[str, Any] = {}
    if isinstance(best, dict):
        summary = extract_payload_summary(
            str(best.get("platform") or ""),
            str(best.get("url") or ""),
            str(best.get("body") or ""),
        )
    return {
        "start_index": since,
        "end_index": len(beacons),
        "window_count": len(window),
        "platform_beacon_count": len(platform_beacons),
        "prefer": str(prefer or "any"),
        "action_id": str(action_id or ""),
        "frame_id": str(frame_id or ""),
        "started_at_ms": started_at_ms,
        "control_label": str(control_label or ""),
        "matched": best is not None,
        "best_beacon_url": str((best or {}).get("url") or ""),
        "best_beacon_summary": summary,
        "best_beacon_index": (since + window.index(best)) if best in window else -1,
        "correlated_beacon_ids": _beacon_ids(platform_beacons),
        "observed_reason": "matched_platform_beacon" if best is not None else "",
        "not_observed_reason": "" if best is not None else "no_qualifying_beacon",
    }


def _beacon_ids(beacons: List[Dict[str, Any]]) -> List[str]:
    ids: List[str] = []
    for index, beacon in enumerate(beacons):
        raw = beacon.get("id") or beacon.get("request_id") or beacon.get("url") or f"beacon-{index}"
        value = str(raw).strip()
        if value and value not in ids:
            ids.append(value[:256])
    return ids
