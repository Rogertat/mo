"""Pure helpers for durable Deep Scan status / progress (Sonar-friendly)."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, MutableMapping, Optional, Tuple

_PAGE_TIMEOUT_REASON_TOKENS = (
    "page_budget",
    "timeout",
    "timed_out",
    "deadline_exceeded",
)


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
                from core.audit.coverage.progress import calculate_scan_progress_percentage

                real_time_status["progress_percentage"] = calculate_scan_progress_percentage(
                    total_pages=page_count,
                    completed_pages=completed,
                    current_page_total_interactions=int(
                        real_time_status.get("current_page_total_interactions") or 0
                    ),
                    current_page_completed_interactions=int(
                        real_time_status.get("current_page_completed_interactions") or 0
                    ),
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


def _page_entries(snap: Any) -> List[Any]:
    if snap is None:
        return []
    if isinstance(snap, Mapping):
        return list(snap.get("pages") or [])
    return list(getattr(snap, "pages", None) or [])


def _page_field(page: Any, key: str) -> str:
    if isinstance(page, Mapping):
        return str(page.get(key) or "")
    return str(getattr(page, key, "") or "")


def count_pages_timed_out(snap: Any) -> int:
    """Count failed ledger pages whose reason looks like a page/time budget hit."""
    timed_out = 0
    for page in _page_entries(snap):
        status = _page_field(page, "status").lower()
        reason = _page_field(page, "reason").lower()
        if status != "failed":
            continue
        if any(token in reason for token in _PAGE_TIMEOUT_REASON_TOKENS):
            timed_out += 1
    return timed_out


def build_deep_scan_outcome_report(
    *,
    ledger_snap: Any = None,
    discovery_meta: Optional[Mapping[str, Any]] = None,
    completeness_status: str = "",
) -> Dict[str, Any]:
    """Operator-facing PARTIAL / COMPLETE counters for durable Deep Scan finish."""
    counts = ledger_counts_from_snapshot(ledger_snap)
    meta = dict(discovery_meta or {})
    deadline_exceeded = bool(meta.get("deadline_exceeded"))
    inventory_truncated = bool(meta.get("inventory_truncated") or deadline_exceeded)
    discovery_status = str(
        meta.get("discovery_status")
        or ("partial" if inventory_truncated else "complete")
    ).strip().lower() or "complete"
    urls_discovered = int(
        meta.get("urls_discovered")
        or meta.get("url_count")
        or counts["page_count"]
        or 0
    )
    pages_timed_out = count_pages_timed_out(ledger_snap)
    status = str(completeness_status or "").strip().lower()
    if not status:
        if (
            inventory_truncated
            or pages_timed_out
            or counts["failed"]
            or counts["deferred"]
            or discovery_status == "partial"
        ):
            status = "partial"
        else:
            status = "complete"

    return {
        "discovery_status": discovery_status,
        "urls_discovered": urls_discovered,
        "deadline_exceeded": deadline_exceeded,
        "inventory_truncated": inventory_truncated,
        "pages_completed": counts["completed"],
        "pages_timed_out": pages_timed_out,
        "pages_failed": counts["failed"],
        "pages_deferred": counts["deferred"],
        "completeness_status": status,
    }


def apply_deep_scan_outcome_report(
    evidence: Optional[Mapping[str, Any]],
    technical: Optional[Mapping[str, Any]],
    report: Mapping[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Merge outcome counters into evidence_summary + technical_details."""
    evidence_out = dict(evidence or {})
    technical_out = dict(technical or {})
    payload = dict(report or {})

    evidence_out["deep_scan_outcome"] = payload
    technical_out["deep_scan_outcome"] = payload

    for key in (
        "discovery_status",
        "urls_discovered",
        "deadline_exceeded",
        "inventory_truncated",
        "pages_completed",
        "pages_timed_out",
        "pages_failed",
        "pages_deferred",
        "completeness_status",
    ):
        if key in payload:
            evidence_out[key] = payload[key]
            technical_out[key] = payload[key]

    coverage = dict(evidence_out.get("coverage_summary") or {})
    coverage.update(
        {
            "discovery_status": payload.get("discovery_status"),
            "urls_discovered": payload.get("urls_discovered"),
            "deadline_exceeded": payload.get("deadline_exceeded"),
            "inventory_truncated": payload.get("inventory_truncated"),
            "pages_completed": payload.get("pages_completed"),
            "pages_timed_out": payload.get("pages_timed_out"),
            "pages_failed": payload.get("pages_failed"),
            "pages_deferred": payload.get("pages_deferred"),
            "completeness_status": payload.get("completeness_status"),
        }
    )
    evidence_out["coverage_summary"] = coverage
    tech_coverage = dict(technical_out.get("coverage_summary") or {})
    tech_coverage.update(coverage)
    technical_out["coverage_summary"] = tech_coverage

    if payload.get("completeness_status") == "partial":
        if payload.get("deadline_exceeded") or payload.get("inventory_truncated"):
            evidence_out["deep_scan_disclaimer"] = (
                "PARTIAL — discovery hit a budget/cap; audited discovered pages only, "
                "not the whole site."
            )
        elif int(payload.get("pages_timed_out") or 0) > 0 or int(
            payload.get("pages_failed") or 0
        ) > 0:
            evidence_out["deep_scan_disclaimer"] = (
                "PARTIAL — some pages timed out or failed after retry; "
                "results cover completed pages only."
            )
        else:
            evidence_out.setdefault(
                "deep_scan_disclaimer",
                "PARTIAL — scan finished with coverage gaps.",
            )

    return evidence_out, technical_out


def discovery_meta_from_audit_maps(
    evidence: Optional[Mapping[str, Any]] = None,
    technical: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Pull discovery counters from persisted evidence / technical maps."""
    evidence_map = dict(evidence or {})
    technical_map = dict(technical or {})
    recon = dict(technical_map.get("inventory_reconciliation") or {})
    discovery_meta = dict(technical_map.get("discovery_meta") or {})
    merged: Dict[str, Any] = {}
    for source in (discovery_meta, recon, technical_map, evidence_map):
        for key in (
            "discovery_status",
            "urls_discovered",
            "deadline_exceeded",
            "inventory_truncated",
            "discovery_max_pages",
            "discovery_deferred_count",
            "discovery_retried_count",
            "discovery_budget_s",
            "estimated_pages",
            "url_count",
        ):
            if key in source and source.get(key) is not None and key not in merged:
                merged[key] = source.get(key)
    return merged


def resolve_durable_finish_outcome(
    *,
    completeness_status: str,
    outcome_report: Optional[Mapping[str, Any]] = None,
) -> str:
    """Map gate + outcome report to COMPLETED | PARTIAL | FAILED."""
    gate = str(completeness_status or "").strip().lower()
    report = dict(outcome_report or {})
    if gate == "failed":
        return "FAILED"
    if gate == "partial":
        return "PARTIAL"
    if gate == "complete":
        if (
            report.get("deadline_exceeded")
            or report.get("inventory_truncated")
            or int(report.get("pages_timed_out") or 0) > 0
            or int(report.get("pages_failed") or 0) > 0
            or str(report.get("discovery_status") or "").lower() == "partial"
        ):
            return "PARTIAL"
        return "COMPLETED"
    # Unknown / empty gate: prefer PARTIAL when gaps are visible.
    if (
        report.get("deadline_exceeded")
        or report.get("inventory_truncated")
        or int(report.get("pages_timed_out") or 0) > 0
        or int(report.get("pages_failed") or 0) > 0
        or str(report.get("discovery_status") or "").lower() == "partial"
        or str(report.get("completeness_status") or "").lower() == "partial"
    ):
        return "PARTIAL"
    return "COMPLETED"
