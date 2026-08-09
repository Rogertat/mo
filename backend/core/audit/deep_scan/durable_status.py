"""Pure helpers for durable Deep Scan status / progress (Sonar-friendly)."""

from __future__ import annotations

from typing import Any, Dict, Mapping, MutableMapping, Optional


def format_durable_scan_activity(
    *,
    completed: int,
    page_count: int,
    queued: int,
    leased: int,
    max_inflight: int,
) -> str:
    """Human-readable activity when page work is capped / serialized."""
    total = max(0, int(page_count))
    done = max(0, int(completed))
    return (
        f"Scanning {done}/{total} pages "
        f"({int(leased)} active, {int(queued)} queued, "
        f"inflight cap {int(max_inflight)})"
    )


def ledger_counts_from_snapshot(snap: Any) -> Dict[str, int]:
    """Normalize Memory/Redis ledger snapshot or dict into int counters."""
    if snap is None:
        return {
            "page_count": 0,
            "queued": 0,
            "leased": 0,
            "completed": 0,
            "failed": 0,
            "deferred": 0,
        }
    if isinstance(snap, Mapping):
        return {
            "page_count": int(snap.get("page_count") or 0),
            "queued": int(snap.get("queued") or 0),
            "leased": int(snap.get("leased") or 0),
            "completed": int(snap.get("completed") or 0),
            "failed": int(snap.get("failed") or 0),
            "deferred": int(snap.get("deferred") or 0),
        }
    return {
        "page_count": int(getattr(snap, "page_count", 0) or 0),
        "queued": int(getattr(snap, "queued_count", 0) or 0),
        "leased": int(getattr(snap, "leased_count", 0) or 0),
        "completed": int(getattr(snap, "completed_count", 0) or 0),
        "failed": int(getattr(snap, "failed_count", 0) or 0),
        "deferred": int(getattr(snap, "deferred_count", 0) or 0),
    }


def apply_ledger_to_realtime_status(
    real_time_status: MutableMapping[str, Any],
    snap: Any,
    *,
    max_inflight: int,
) -> Dict[str, int]:
    """Overlay durable page-ledger counters onto /status payload. Returns counts."""
    counts = ledger_counts_from_snapshot(snap)
    page_count = counts["page_count"]
    completed = counts["completed"]
    queued = counts["queued"]
    leased = counts["leased"]
    failed = counts["failed"]
    deferred = counts["deferred"]

    real_time_status["pages_queued"] = queued
    real_time_status["pages_leased"] = leased
    real_time_status["pages_completed"] = completed
    real_time_status["pages_failed"] = failed
    real_time_status["pages_deferred"] = deferred
    real_time_status["page_count"] = page_count
    real_time_status["max_inflight_pages"] = int(max_inflight)

    if page_count > 0:
        real_time_status["total_urls"] = page_count
        real_time_status["completed_urls"] = completed
        if str(real_time_status.get("status") or "").upper() == "RUNNING":
            real_time_status["current_activity"] = format_durable_scan_activity(
                completed=completed,
                page_count=page_count,
                queued=queued,
                leased=leased,
                max_inflight=max_inflight,
            )
            if completed < page_count:
                real_time_status["progress_percentage"] = int(
                    (completed / page_count) * 100
                )
            else:
                real_time_status["progress_percentage"] = 99
    return counts


def apply_progress_event_to_evidence(
    evidence: Optional[Mapping[str, Any]],
    event: Mapping[str, Any],
    *,
    max_inflight: int = 5,
) -> Dict[str, Any]:
    """Merge durable progress event counters into evidence_summary."""
    out = dict(evidence or {})
    ledger = event.get("page_ledger") if isinstance(event.get("page_ledger"), Mapping) else {}
    counts = ledger_counts_from_snapshot(ledger)
    page_count = counts["page_count"]
    completed = counts["completed"]
    if page_count > 0:
        out["total_urls"] = page_count
        out["completed_urls"] = completed
        out["urls_discovered"] = page_count
        out["urls_completed"] = completed
        out["current_activity"] = format_durable_scan_activity(
            completed=completed,
            page_count=page_count,
            queued=counts["queued"],
            leased=counts["leased"],
            max_inflight=max_inflight,
        )
    state = str(event.get("state") or "").upper()
    if state == "DISCOVERING" and not out.get("current_activity"):
        out["current_activity"] = "Discovering URLs…"
        out["discovery_in_progress"] = True
    out["pages_queued"] = counts["queued"]
    out["pages_leased"] = counts["leased"]
    out["pages_failed"] = counts["failed"]
    out["pages_deferred"] = counts["deferred"]
    out["max_inflight_pages"] = int(max_inflight)
    return out
