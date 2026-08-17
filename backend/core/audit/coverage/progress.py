"""Live scan progress: pages completed plus current-page interaction work.

The pollable ``/status`` API should not stay at 0% while a page is collecting
and exercising interactions. Progress is:

    (completed_pages + current_page_fraction) / total_pages * 100

where ``current_page_fraction`` is completed/total interactions on in-flight
page(s). Finished audits still report 100% from overall_status mapping.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, MutableMapping, Optional

logger = logging.getLogger(__name__)

_RUNNING_PROGRESS_CAP = 99


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def calculate_scan_progress_percentage(
    *,
    total_pages: int,
    completed_pages: int = 0,
    current_page_total_interactions: int = 0,
    current_page_completed_interactions: int = 0,
    inflight_page_fractions: Optional[List[float]] = None,
) -> int:
    """Return 0–99 while work remains; callers map completion to 100.

    Examples (10 pages):
    - 0 pages done → 0
    - 2 pages done → 20
    - 1 page done and current page 5/20 interactions → 12
    """
    total = max(0, _as_int(total_pages, 0))
    if total <= 0:
        return 0
    done = max(0, min(_as_int(completed_pages, 0), total))
    if done >= total:
        return _RUNNING_PROGRESS_CAP

    fraction = 0.0
    if inflight_page_fractions:
        fraction = sum(max(0.0, min(1.0, float(part))) for part in inflight_page_fractions)
    else:
        current_total = max(0, _as_int(current_page_total_interactions, 0))
        current_done = max(0, _as_int(current_page_completed_interactions, 0))
        if current_total > 0:
            fraction = min(1.0, current_done / float(current_total))

    remaining = float(total - done)
    fraction = min(remaining, max(0.0, fraction))
    raw = ((done + fraction) / float(total)) * 100.0
    return int(max(0, min(_RUNNING_PROGRESS_CAP, raw)))


def build_scan_progress_fields(
    *,
    total_pages: int,
    completed_pages: int = 0,
    current_page: int = 0,
    current_page_total_interactions: int = 0,
    current_page_completed_interactions: int = 0,
    total_scenarios: int = 0,
    passed_scenarios: int = 0,
    failed_scenarios: int = 0,
    current_activity: Optional[str] = None,
    inflight_page_fractions: Optional[List[float]] = None,
) -> Dict[str, Any]:
    """Shape returned by the live progress API while an audit is RUNNING."""
    total = max(0, _as_int(total_pages, 0))
    completed = max(0, min(_as_int(completed_pages, 0), total if total else _as_int(completed_pages, 0)))
    current_total = max(0, _as_int(current_page_total_interactions, 0))
    current_done = max(0, min(_as_int(current_page_completed_interactions, 0), current_total or _as_int(current_page_completed_interactions, 0)))
    percent = calculate_scan_progress_percentage(
        total_pages=total,
        completed_pages=completed,
        current_page_total_interactions=current_total,
        current_page_completed_interactions=current_done,
        inflight_page_fractions=inflight_page_fractions,
    )
    activity = current_activity
    if not activity:
        if current_total > 0:
            activity = (
                f"Checking page {max(1, _as_int(current_page, completed + 1))} of {total or 1}: "
                f"{current_done}/{current_total} interactions"
            )
        elif total > 0:
            activity = f"Checking pages… {completed} of {total} completed"
        else:
            activity = "Checking pages…"
    return {
        "progress_percentage": percent,
        "total_urls": total,
        "completed_urls": completed,
        "pages_completed": completed,
        "current_url_index": max(0, _as_int(current_page, 0)),
        "current_page_total_interactions": current_total,
        "current_page_completed_interactions": current_done,
        "total_scenarios": max(0, _as_int(total_scenarios, 0)),
        "passed_scenarios": max(0, _as_int(passed_scenarios, 0)),
        "failed_scenarios": max(0, _as_int(failed_scenarios, 0)),
        "current_activity": activity,
    }


def overlay_progress_on_status(
    real_time_status: MutableMapping[str, Any],
    evidence: Optional[Mapping[str, Any]] = None,
) -> None:
    """Copy live counters onto ``/status`` and recompute ``progress_percentage``."""
    src = dict(evidence or {})
    status_value = str(real_time_status.get("status") or "").upper()
    _copy_if_missing(
        real_time_status,
        src,
        "total_urls",
        aliases=("pages_found", "urls_discovered", "requested_pages"),
    )
    _copy_if_missing(
        real_time_status,
        src,
        "completed_urls",
        aliases=("pages_checked", "urls_completed", "pages_completed"),
    )
    _copy_if_missing(real_time_status, src, "pages_completed", aliases=("completed_urls",))
    _copy_if_missing(real_time_status, src, "current_url_index")
    _copy_if_missing(real_time_status, src, "current_page_total_interactions")
    _copy_if_missing(real_time_status, src, "current_page_completed_interactions")
    _copy_if_missing(real_time_status, src, "total_scenarios")
    _copy_if_missing(real_time_status, src, "passed_scenarios")
    _copy_if_missing(real_time_status, src, "failed_scenarios")
    if status_value in {"COMPLETED", "FAILED", "CANCELLED"}:
        return

    total = _as_int(real_time_status.get("total_urls"), 0)
    completed = _as_int(
        real_time_status.get("completed_urls")
        if real_time_status.get("completed_urls") is not None
        else real_time_status.get("pages_completed"),
        0,
    )
    if total > 0:
        real_time_status["total_urls"] = total
        real_time_status["completed_urls"] = max(0, min(completed, total))
        real_time_status["pages_completed"] = real_time_status["completed_urls"]
        real_time_status["progress_percentage"] = calculate_scan_progress_percentage(
            total_pages=total,
            completed_pages=real_time_status["completed_urls"],
            current_page_total_interactions=_as_int(
                real_time_status.get("current_page_total_interactions"), 0
            ),
            current_page_completed_interactions=_as_int(
                real_time_status.get("current_page_completed_interactions"), 0
            ),
        )


def _copy_if_missing(
    dest: MutableMapping[str, Any],
    src: Mapping[str, Any],
    key: str,
    *,
    aliases: tuple[str, ...] = (),
) -> None:
    if dest.get(key) is not None:
        return
    for candidate in (key, *aliases):
        if src.get(candidate) is None:
            continue
        dest[key] = src[candidate]
        return


class ScanProgressTracker:
    """Thread-safe live progress for Page Scan / CDP page collection."""

    def __init__(
        self,
        *,
        audit_id: int,
        audit_session_id: str,
        total_pages: int,
        scan_type: Optional[str] = None,
        min_flush_interval_s: float = 1.0,
    ) -> None:
        self.audit_id = int(audit_id or 0)
        self.audit_session_id = str(audit_session_id or "")
        self.total_pages = max(1, _as_int(total_pages, 1))
        self.scan_type = scan_type
        self.min_flush_interval_s = max(0.2, float(min_flush_interval_s))
        self._lock = threading.Lock()
        self.completed_pages = 0
        self.passed_scenarios = 0
        self.failed_scenarios = 0
        self.total_scenarios = 0
        self._inflight: Dict[str, Dict[str, int]] = {}
        self._last_flush_at = 0.0

    def start(self, current_activity: Optional[str] = None) -> None:
        self._flush(force=True, current_activity=current_activity)

    def update_page_interactions(
        self,
        page_url: str,
        *,
        page_index: int = 0,
        total_interactions: int = 0,
        completed_interactions: int = 0,
        current_activity: Optional[str] = None,
    ) -> None:
        url = str(page_url or "").strip()
        if not url:
            return
        with self._lock:
            self._inflight[url] = {
                "page_index": max(0, _as_int(page_index, 0)),
                "total": max(0, _as_int(total_interactions, 0)),
                "completed": max(0, _as_int(completed_interactions, 0)),
            }
        self._flush(force=False, current_activity=current_activity)

    def complete_page(
        self,
        page_url: str,
        *,
        scenario_count: int = 0,
        passed_count: int = 0,
        failed_count: int = 0,
        current_activity: Optional[str] = None,
        increment_completed: bool = True,
    ) -> None:
        url = str(page_url or "").strip()
        with self._lock:
            if url:
                self._inflight.pop(url, None)
            if increment_completed:
                self.completed_pages = min(self.total_pages, self.completed_pages + 1)
            self.total_scenarios += max(0, _as_int(scenario_count, 0))
            self.passed_scenarios += max(0, _as_int(passed_count, 0))
            self.failed_scenarios += max(0, _as_int(failed_count, 0))
        self._flush(force=True, current_activity=current_activity)

    def callback_for_page(self, page_url: str, page_index: int) -> Callable[[Mapping[str, Any]], None]:
        def _on_progress(payload: Mapping[str, Any]) -> None:
            data = dict(payload or {})
            self.update_page_interactions(
                page_url,
                page_index=page_index,
                total_interactions=_as_int(data.get("current_page_total_interactions"), 0),
                completed_interactions=_as_int(
                    data.get("current_page_completed_interactions"), 0
                ),
                current_activity=str(data.get("current_activity") or "") or None,
            )

        return _on_progress

    def snapshot_fields(self, current_activity: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            inflight = list(self._inflight.values())
            completed = self.completed_pages
            passed = self.passed_scenarios
            failed = self.failed_scenarios
            total_scenarios = self.total_scenarios
        fractions = []
        current_total = 0
        current_done = 0
        current_page = completed + 1 if completed < self.total_pages else completed
        for row in inflight:
            total = max(0, int(row.get("total") or 0))
            done = max(0, int(row.get("completed") or 0))
            if total > 0:
                fractions.append(min(1.0, done / float(total)))
                current_total += total
                current_done += done
            if int(row.get("page_index") or 0) > 0:
                current_page = int(row["page_index"])
        return build_scan_progress_fields(
            total_pages=self.total_pages,
            completed_pages=completed,
            current_page=current_page,
            current_page_total_interactions=current_total,
            current_page_completed_interactions=current_done,
            total_scenarios=total_scenarios,
            passed_scenarios=passed,
            failed_scenarios=failed,
            current_activity=current_activity,
            inflight_page_fractions=fractions or None,
        )

    def _flush(self, *, force: bool, current_activity: Optional[str] = None) -> None:
        now = time.monotonic()
        if not force and (now - self._last_flush_at) < self.min_flush_interval_s:
            return
        fields = self.snapshot_fields(current_activity=current_activity)
        self._last_flush_at = now
        try:
            from core.audit.coverage.stamp import stamp_live_progress_counters

            stamp_live_progress_counters(
                audit_id=self.audit_id,
                audit_session_id=self.audit_session_id,
                total_urls=int(fields["total_urls"]),
                completed_urls=int(fields["completed_urls"]),
                current_activity=str(fields.get("current_activity") or "") or None,
                scan_type=self.scan_type,
                current_url_index=int(fields.get("current_url_index") or 0),
                current_page_total_interactions=int(
                    fields.get("current_page_total_interactions") or 0
                ),
                current_page_completed_interactions=int(
                    fields.get("current_page_completed_interactions") or 0
                ),
                total_scenarios=int(fields.get("total_scenarios") or 0),
                passed_scenarios=int(fields.get("passed_scenarios") or 0),
                failed_scenarios=int(fields.get("failed_scenarios") or 0),
                progress_percentage=int(fields.get("progress_percentage") or 0),
            )
        except Exception as exc:
            logger.debug("scan progress stamp skipped: %s", exc)
