"""Stuck-audit recovery for durable Deep/Page scans (manual + scheduled).

Scheduled zero-progress recovery remains in ``audit_tasks`` for schedule
reactivation. This module fails-loud durable runs that never progressed
(e.g. Redis accepts enqueue but no workers consume).

Phase 1: recovery is **phase-aware** — a healthy ``DISCOVERING`` Deep Scan
must not be cancelled by the short schedule stuck timer (default 420s) while
CDP discovery may legitimately run up to the discovery budget (~900s).

Phase 08: structured recovery logs, Run Now eligibility, aggregate redispatch
when pages exist but the parent stays ``RUNNING``, and retry caps.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Longer than schedule stuck (420s): durable discovery may legitimately take longer.
# Actual default/clamp lives in audit_task_config.durable_stuck_threshold_seconds.

# Phases where zero scenarios is expected / healthy for durable Deep Scan.
_DISCOVERY_PHASES = frozenset({"CREATED", "DISCOVERING"})
_PAGE_WORK_PHASES = frozenset({"QUEUING_PAGES", "SCANNING_PAGES"})
_ACTIVE_PHASES = _DISCOVERY_PHASES | _PAGE_WORK_PHASES | frozenset({"AGGREGATING", "VERIFYING"})

# --- Phase 08 skip / action reason codes (stable for tests + ops) ---
SKIP_NOT_SCHEDULE_LINKED = "not_schedule_linked"
SKIP_MISSING_SCHEDULE_ID = "missing_schedule_id"
SKIP_SCHEDULE_NOT_FOUND = "schedule_not_found"
SKIP_RETRY_CAP = "retry_cap_exhausted"
SKIP_TOO_YOUNG = "below_stuck_threshold"
SKIP_PHASE_PROTECTED = "phase_protected"
SKIP_NOT_DURABLE = "not_durable"
SKIP_ALREADY_RECOVERED = "already_recovered"
SKIP_ACTIVE_PROGRESS = "active_progress"
SKIP_PAGE_WORK_PHASE = "page_work_phase"
SKIP_LEDGER_HAS_PAGES = "ledger_has_pages"
SKIP_HEARTBEAT_FRESH = "discovery_heartbeat_fresh"
SKIP_NOT_DRAINED = "ledger_not_drained"
SKIP_NO_PAGE_PROGRESS = "no_page_progress"
SKIP_MAX_BATCH = "max_recoveries_reached"

ACTION_CANCEL = "cancel"
ACTION_AGGREGATE_REDISPATCH = "aggregate_redispatch"
ACTION_TERMINAL_FAIL = "terminal_fail"
ACTION_REACTIVATE_SCHEDULE = "reactivate_schedule"
ACTION_DISCOVERY_REDISPATCH = "discovery_redispatch"

_SCHEDULE_LINKED_TRIGGERS = frozenset({"scheduled", "run_now"})


def is_schedule_linked_for_recovery(tech: Optional[Dict[str, Any]]) -> Tuple[bool, str]:
    """True when audit stamps qualify for schedule/Run Now stuck recovery.

    Phase 05 stamps Run Now as ``scheduled=True`` + ``schedule_id`` +
    ``enqueue_trigger=run_now``. Accept either the scheduled flag or an
    explicit schedule-linked trigger so recovery stays robust.
    """
    details = dict(tech or {})
    schedule_id = details.get("schedule_id")
    if schedule_id is None or str(schedule_id).strip() == "":
        return False, SKIP_MISSING_SCHEDULE_ID
    trigger = str(details.get("enqueue_trigger") or "").strip().lower()
    if details.get("scheduled") in (True, 1, "1", "true", "True"):
        return True, "scheduled_stamp"
    if trigger in _SCHEDULE_LINKED_TRIGGERS:
        return True, f"enqueue_trigger:{trigger}"
    return False, SKIP_NOT_SCHEDULE_LINKED


def _recovery_trace(
    *,
    audit_session_id: Optional[str] = None,
    audit_id: Optional[int] = None,
    schedule_id: Optional[Any] = None,
    reason: Optional[str] = None,
    action: Optional[str] = None,
    status: Optional[str] = None,
    error: Optional[str] = None,
    execution_source: str = "scheduler",
    trigger: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    from core.jobs.audit_enqueue_contract import build_audit_trace_context

    sid = None
    if schedule_id is not None:
        try:
            sid = int(schedule_id)
        except (TypeError, ValueError):
            sid = None
    trace = build_audit_trace_context(
        schedule_id=sid,
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        result_id=audit_id,
        trigger=trigger,
        execution_source=execution_source,
        operation="update",
        status=status,
        error=error,
        database_operation="UPDATE" if action else None,
    )
    if reason:
        trace["reason"] = reason
    if action:
        trace["action"] = action
    if extra:
        for key, value in extra.items():
            if value is not None:
                trace[key] = value
    return trace


def log_recovery_scan(
    *,
    candidates_count: int,
    execution_source: str = "scheduler",
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    from core.jobs.audit_enqueue_contract import log_audit_trace

    log_audit_trace(
        "recovery_scan",
        _recovery_trace(
            execution_source=execution_source,
            status="scanning",
            extra={"candidates_count": int(candidates_count), **(extra or {})},
        ),
    )


def log_recovery_skip(
    *,
    audit_session_id: str,
    reason: str,
    schedule_id: Optional[Any] = None,
    audit_id: Optional[int] = None,
    execution_source: str = "scheduler",
    trigger: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    from core.jobs.audit_enqueue_contract import log_audit_trace

    log_audit_trace(
        "recovery_skip",
        _recovery_trace(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            schedule_id=schedule_id,
            reason=reason,
            status="skipped",
            execution_source=execution_source,
            trigger=trigger,
            extra=extra,
        ),
    )


def log_recovery_action(
    *,
    audit_session_id: str,
    action: str,
    status: str,
    schedule_id: Optional[Any] = None,
    audit_id: Optional[int] = None,
    reason: Optional[str] = None,
    execution_source: str = "scheduler",
    trigger: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    from core.jobs.audit_enqueue_contract import log_audit_trace

    log_audit_trace(
        "recovery_action",
        _recovery_trace(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            schedule_id=schedule_id,
            action=action,
            reason=reason,
            status=status,
            execution_source=execution_source,
            trigger=trigger,
            extra=extra,
        ),
        level=logging.WARNING,
    )


def log_recovery_exhausted(
    *,
    audit_session_id: str,
    error: str,
    result_id: Optional[int] = None,
    schedule_id: Optional[Any] = None,
    execution_source: str = "scheduler",
    trigger: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    from core.jobs.audit_enqueue_contract import log_audit_trace

    log_audit_trace(
        "recovery_exhausted",
        _recovery_trace(
            audit_session_id=audit_session_id,
            audit_id=result_id,
            schedule_id=schedule_id,
            action=ACTION_TERMINAL_FAIL,
            status="FAIL",
            error=error,
            execution_source=execution_source,
            trigger=trigger,
            extra=extra,
        ),
        level=logging.ERROR,
    )


def aggregate_redispatch_max() -> int:
    return max(1, int(os.getenv("AUDIT_AGGREGATE_REDISPATCH_MAX", "2")))


def aggregate_stuck_threshold_seconds() -> int:
    """Age before drained RUNNING audits get aggregate redispatch / terminal fail."""
    raw = os.getenv("AUDIT_AGGREGATE_STUCK_SECONDS")
    if raw is not None and str(raw).strip():
        return max(60, int(raw))
    try:
        from core.jobs.audit_task_config import schedule_stuck_threshold_seconds

        return int(schedule_stuck_threshold_seconds())
    except Exception:
        return 420


def utc_age_seconds(created: Any, now: datetime) -> Optional[float]:
    """Return age in seconds for a created_date, or None if unusable."""
    if created is None:
        return None
    try:
        if getattr(created, "tzinfo", None) is None:
            created_utc = created.replace(tzinfo=timezone.utc)
        else:
            created_utc = created.astimezone(timezone.utc)
        return max(0.0, (now - created_utc).total_seconds())
    except Exception:
        return None


def durable_stuck_threshold_seconds() -> int:
    """Delegate to aligned config (floor 1800, never below discovering stuck)."""
    from core.jobs.audit_task_config import (
        durable_stuck_threshold_seconds as _aligned_durable_stuck,
    )

    return int(_aligned_durable_stuck())


def _is_durable_tech(tech: Dict[str, Any]) -> bool:
    return bool(tech.get("durable_orchestration"))


def _already_recovered(tech: Dict[str, Any]) -> bool:
    return bool(tech.get("stuck_recovered"))


def _is_deep_scan_tech(tech: Dict[str, Any]) -> bool:
    scan_type = str(tech.get("scan_type") or "").strip().lower()
    if scan_type == "deep_scan":
        return True
    # Durable Deep Scan often defers URL discovery to Celery.
    if tech.get("discovery_deferred_to_celery") or tech.get(
        "discovery_source"
    ) in {
        "pending_celery_discovery",
        "pending_discovery",
        "cdp_bfs",
    }:
        return True
    return False


def _load_deep_scan_phase_from_redis(session_id: str) -> Optional[str]:
    try:
        from core.jobs.audit_task_config import make_redis_client

        client = make_redis_client()
        if client is None:
            return None
        raw = client.get(f"xdr:deep_state:{session_id}")
        if not raw:
            return None
        import json

        text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
        data = json.loads(text)
        state = str(data.get("state") or "").strip().upper()
        return state or None
    except Exception:
        return None


def resolve_durable_phase(
    session_id: str,
    tech: Optional[Dict[str, Any]] = None,
    evidence: Optional[Dict[str, Any]] = None,
) -> str:
    """Best-effort current Deep Scan phase for recovery decisions.

    Preference: Redis snapshot → in-memory state machine → tech/evidence hints.
    Returns ``UNKNOWN`` when no signal is available.
    """
    sid = str(session_id or "").strip()
    tech = dict(tech or {})
    evidence = dict(evidence or {})

    for candidate in (
        str(tech.get("durable_phase") or "").strip().upper(),
        str(evidence.get("durable_phase") or "").strip().upper(),
        str(tech.get("deep_scan_state") or "").strip().upper(),
    ):
        if candidate in _ACTIVE_PHASES or candidate in {
            "COMPLETED",
            "PARTIAL",
            "FAILED",
            "CANCELLED",
        }:
            return candidate

    if sid:
        redis_state = _load_deep_scan_phase_from_redis(sid)
        if redis_state:
            return redis_state
        try:
            from core.audit.deep_scan.state_machine import get_state_machine

            mem_state = str(get_state_machine(sid).state or "").strip().upper()
            if mem_state and mem_state != "CREATED":
                return mem_state
            # CREATED is the default for a cold in-memory machine on another
            # worker — only trust it when Redis/tech also imply early phase.
            if mem_state == "CREATED" and (
                tech.get("discovery_deferred_to_celery")
                or evidence.get("discovery_in_progress")
                or tech.get("discovery_in_progress")
            ):
                return "DISCOVERING"
        except Exception:
            pass

    if evidence.get("discovery_in_progress") or tech.get("discovery_in_progress"):
        return "DISCOVERING"
    activity = str(
        evidence.get("current_activity") or tech.get("current_activity") or ""
    ).lower()
    if "discover" in activity:
        return "DISCOVERING"
    if tech.get("discovery_deferred_to_celery") and not tech.get(
        "discovery_completed"
    ):
        return "DISCOVERING"
    return "UNKNOWN"


def _ledger_progress_counts(session_id: str) -> Dict[str, int]:
    empty = {
        "page_count": 0,
        "queued": 0,
        "leased": 0,
        "completed": 0,
        "failed": 0,
        "deferred": 0,
    }
    try:
        from core.audit.deep_scan.durable_status import ledger_counts_from_snapshot
        from core.audit.deep_scan.page_ledger import get_page_ledger

        return ledger_counts_from_snapshot(get_page_ledger(session_id).snapshot())
    except Exception:
        return empty


def audit_shows_active_progress(
    session_id: str,
    *,
    tech: Optional[Dict[str, Any]] = None,
    evidence: Optional[Dict[str, Any]] = None,
    discovery_heartbeat_max_age_s: float = 180.0,
) -> Tuple[bool, str]:
    """True when the audit is still making progress in its current phase."""
    sid = str(session_id or "").strip()
    tech = dict(tech or {})
    evidence = dict(evidence or {})
    phase = resolve_durable_phase(sid, tech, evidence)

    if sid and _discovery_heartbeat_fresh(
        sid, max_age_s=float(discovery_heartbeat_max_age_s)
    ):
        return True, "discovery_heartbeat_fresh"

    if evidence.get("discovery_in_progress") or tech.get("discovery_in_progress"):
        # Require a fresh heartbeat when Redis is available; if heartbeat cannot
        # be read, still treat explicit discovery_in_progress as active for the
        # short schedule timer (caller also applies discovery budget window).
        if sid and _discovery_heartbeat_fresh(sid, max_age_s=300.0):
            return True, "discovery_in_progress_heartbeat"
        if sid and _load_deep_scan_phase_from_redis(sid) is None:
            # No Redis visibility — trust the stamp for schedule protection.
            return True, "discovery_in_progress_stamped"

    counts = _ledger_progress_counts(sid) if sid else {}
    if int(counts.get("leased") or 0) > 0:
        return True, "pages_leased"
    if int(counts.get("queued") or 0) > 0:
        return True, "pages_queued"
    if int(counts.get("deferred") or 0) > 0:
        return True, "pages_deferred"
    if int(counts.get("completed") or 0) > 0:
        return True, "pages_completed"
    if int(counts.get("page_count") or 0) > 0 and phase in _PAGE_WORK_PHASES:
        return True, "pages_enqueued"

    discovered = evidence.get("discovered_urls") or tech.get("discovered_urls")
    if isinstance(discovered, (list, tuple)) and len(discovered) > 1:
        if phase in _DISCOVERY_PHASES or evidence.get("discovery_in_progress"):
            return True, "discovered_urls_growing"

    return False, "no_progress"


def should_skip_stuck_cancel_for_durable(
    session_id: str,
    *,
    tech: Optional[Dict[str, Any]] = None,
    evidence: Optional[Dict[str, Any]] = None,
    age_s: Optional[float] = None,
    schedule_threshold_s: Optional[int] = None,
) -> Tuple[bool, str]:
    """Whether schedule/durable zero-scenario cancel must be skipped.

    Protects healthy Deep Scan discovery from the short schedule stuck timer.
    """
    tech = dict(tech or {})
    evidence = dict(evidence or {})
    if not _is_durable_tech(tech):
        return False, "not_durable"

    phase = resolve_durable_phase(session_id, tech, evidence)
    active, progress_reason = audit_shows_active_progress(
        session_id, tech=tech, evidence=evidence
    )
    if active:
        return True, progress_reason

    try:
        from core.jobs.audit_task_config import (
            discovering_stuck_threshold_seconds,
            resolve_stamped_discovery_budget_s,
        )

        stamped = resolve_stamped_discovery_budget_s(tech, evidence)
        disc_threshold = int(
            discovering_stuck_threshold_seconds(discovery_budget_s=stamped)
        )
    except Exception:
        disc_threshold = 1080

    # Deep Scan / discovery phases: schedule 420s must never win over discovery.
    if _is_deep_scan_tech(tech) or phase in _DISCOVERY_PHASES:
        if age_s is not None and float(age_s) < float(disc_threshold):
            return True, f"within_discovery_budget_window:{disc_threshold}"
        # Past discovering threshold with no progress → leave to discovering
        # recovery (redispatch / fail-loud), not schedule cancel.
        if phase in _DISCOVERY_PHASES or tech.get("discovery_deferred_to_celery"):
            return True, "defer_to_discovering_recovery"

    # Pages already on the ledger — zero scenarios may still be transient.
    counts = _ledger_progress_counts(session_id)
    if int(counts.get("page_count") or 0) > 0:
        return True, "ledger_has_pages"

    _ = schedule_threshold_s  # reserved for future adaptive thresholds
    return False, "not_protected"


def _mark_durable_stuck_failed(
    audit: Any, *, age_s: float, reason: str
) -> None:
    """Mutate audit row to terminal FAILED with operator-visible error."""
    tech = dict(audit.technical_details or {})
    tech["stuck_recovered"] = True
    tech["stuck_age_seconds"] = int(age_s)
    tech["stuck_recovery_reason"] = reason
    tech["error_message"] = (
        "Durable audit stuck with no progress — check Celery workers and Redis "
        f"broker (age={int(age_s)}s, reason={reason})"
    )
    audit.technical_details = tech
    audit.overall_status = "FAILED"
    evidence = dict(audit.evidence_summary or {})
    evidence["current_activity"] = "Audit failed — stuck with no progress"
    evidence["stuck_recovered"] = True
    audit.evidence_summary = evidence


def recover_stuck_durable_audits_sync() -> Dict[str, Any]:
    """Fail durable RUNNING audits that never produced scenarios past threshold.

    Targets manual durable Deep/Page scans (and any durable run) when workers
    are down or the wrong Redis DB is used. Skips audits already recovered.
    Never deletes Website Audit Results rows.
    """
    from sqlmodel import Session, select

    from database import engine
    from models import AnalyticsPresenceAuditDB, utc_now
    from core.jobs.audit_task_config import (
        durable_orchestration_enabled,
        set_cancel_requested,
    )

    if not durable_orchestration_enabled():
        return {
            "ok": False,
            "reason": "durable_orchestration_disabled",
            "recovered_count": 0,
            "recovered": [],
            "skipped_count": 0,
        }

    threshold_s = durable_stuck_threshold_seconds()
    max_recoveries = int(os.getenv("AUDIT_DURABLE_STUCK_AUDIT_MAX_RECOVERIES", "5"))
    now = utc_now()
    recovered: List[str] = []
    skipped: List[str] = []
    execution_source = "Celery"

    with Session(engine) as session:
        stmt = (
            select(AnalyticsPresenceAuditDB)
            .where(
                AnalyticsPresenceAuditDB.overall_status == "RUNNING",
                AnalyticsPresenceAuditDB.total_scenarios == 0,
            )
            .order_by(AnalyticsPresenceAuditDB.created_date.asc())
            .limit(30)
        )
        candidates = session.exec(stmt).all()
        log_recovery_scan(
            candidates_count=len(candidates),
            execution_source=execution_source,
            extra={"recovery_kind": "durable_zero_scenarios"},
        )

        for audit in candidates:
            if len(recovered) >= max_recoveries:
                log_recovery_skip(
                    audit_session_id=str(audit.audit_session_id or ""),
                    reason=SKIP_MAX_BATCH,
                    audit_id=getattr(audit, "id", None),
                    execution_source=execution_source,
                )
                break

            session_id = str(audit.audit_session_id or "")
            tech = dict(audit.technical_details or {})
            trigger = str(tech.get("enqueue_trigger") or "").strip() or None
            schedule_id = tech.get("schedule_id")
            audit_id = getattr(audit, "id", None)

            if not _is_durable_tech(tech):
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_NOT_DURABLE,
                    schedule_id=schedule_id,
                    audit_id=audit_id,
                    execution_source=execution_source,
                    trigger=trigger,
                )
                skipped.append(session_id)
                continue
            if _already_recovered(tech):
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_ALREADY_RECOVERED,
                    schedule_id=schedule_id,
                    audit_id=audit_id,
                    execution_source=execution_source,
                    trigger=trigger,
                )
                skipped.append(session_id)
                continue

            age_s = utc_age_seconds(getattr(audit, "created_date", None), now)
            if age_s is None or age_s < threshold_s:
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_TOO_YOUNG,
                    schedule_id=schedule_id,
                    audit_id=audit_id,
                    execution_source=execution_source,
                    trigger=trigger,
                    extra={"age_s": int(age_s) if age_s is not None else None},
                )
                skipped.append(session_id)
                continue

            evidence = dict(getattr(audit, "evidence_summary", None) or {})
            skip, skip_reason = should_skip_stuck_cancel_for_durable(
                session_id,
                tech=tech,
                evidence=evidence,
                age_s=age_s,
            )
            if skip:
                mapped = (
                    SKIP_PHASE_PROTECTED
                    if skip_reason.startswith("within_discovery")
                    or skip_reason == "defer_to_discovering_recovery"
                    else SKIP_ACTIVE_PROGRESS
                )
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=mapped,
                    schedule_id=schedule_id,
                    audit_id=audit_id,
                    execution_source=execution_source,
                    trigger=trigger,
                    extra={"detail": skip_reason, "age_s": int(age_s)},
                )
                skipped.append(session_id)
                continue

            try:
                set_cancel_requested(session_id, ttl_seconds=3600)
            except Exception as cancel_exc:
                logger.warning(
                    "durable stuck recovery cancel key failed session=%s: %s",
                    session_id,
                    cancel_exc,
                )

            fail_reason = "durable_running_zero_scenarios_timeout"
            _mark_durable_stuck_failed(audit, age_s=age_s, reason=fail_reason)
            session.add(audit)
            session.commit()
            try:
                from core.audit.aggregation.runtime_finish import (
                    after_terminal_persist,
                )

                after_terminal_persist(
                    audit,
                    event="terminal_failure_persisted",
                    status="FAILED",
                    error=fail_reason,
                    phase="durable_stuck_recovery",
                )
            except Exception as writeback_exc:
                logger.debug(
                    "durable stuck writeback skipped session=%s: %s",
                    session_id,
                    writeback_exc,
                )
            recovered.append(session_id)
            log_recovery_action(
                audit_session_id=session_id,
                action=ACTION_TERMINAL_FAIL,
                status="FAILED",
                schedule_id=schedule_id,
                audit_id=audit_id,
                reason=fail_reason,
                execution_source=execution_source,
                trigger=trigger,
                extra={"age_s": int(age_s)},
            )
            log_recovery_exhausted(
                audit_session_id=session_id,
                error=fail_reason,
                result_id=audit_id,
                schedule_id=schedule_id,
                execution_source=execution_source,
                trigger=trigger,
            )

    return {
        "ok": True,
        "threshold_s": threshold_s,
        "recovered_count": len(recovered),
        "recovered": recovered,
        "skipped_count": len(skipped),
    }


def _discovery_heartbeat_fresh(session_id: str, *, max_age_s: float = 120.0) -> bool:
    """True when Redis discovery heartbeat was updated recently (crawl still alive)."""
    try:
        from core.jobs.audit_task_config import make_redis_client

        client = make_redis_client()
        if client is None:
            return False
        raw = client.get(f"xdr:deep_discovery_hb:{session_id}")
        if not raw:
            return False
        text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
        ts = float(str(text).split(":", 1)[0])
        import time as _time

        return (_time.time() - ts) <= float(max_age_s)
    except Exception:
        return False


def _stamp_discovery_redispatch(audit: Any, *, count: int) -> None:
    tech = dict(audit.technical_details or {})
    tech["discovery_redispatch_count"] = int(count)
    tech["discovery_redispatch_at"] = datetime.now(timezone.utc).isoformat()
    audit.technical_details = tech


def recover_stuck_discovering_audits_sync() -> Dict[str, Any]:
    """Redispatch or fail durable audits stuck in discovery with an empty ledger.

    First recovery: re-queue ``audit.discover_urls`` with ``force_sitemap_fallback``.
    Second pass past threshold: fail-loud (same as zero-scenario stuck recovery).
    """
    from sqlmodel import Session, select

    from core.audit.deep_scan.page_ledger import get_page_ledger
    from core.jobs.audit_task_config import (
        discovering_stuck_threshold_seconds,
        durable_orchestration_enabled,
        set_cancel_requested,
    )
    from database import engine
    from models import AnalyticsPresenceAuditDB, utc_now

    if not durable_orchestration_enabled():
        return {
            "ok": False,
            "reason": "durable_orchestration_disabled",
            "redispatched_count": 0,
            "failed_count": 0,
            "skipped_count": 0,
        }

    threshold_s = discovering_stuck_threshold_seconds()
    max_actions = int(os.getenv("AUDIT_DISCOVERING_STUCK_MAX_RECOVERIES", "5"))
    now = utc_now()
    redispatched: List[str] = []
    failed: List[str] = []
    skipped: List[str] = []

    with Session(engine) as session:
        stmt = (
            select(AnalyticsPresenceAuditDB)
            .where(
                AnalyticsPresenceAuditDB.overall_status == "RUNNING",
                AnalyticsPresenceAuditDB.total_scenarios == 0,
            )
            .order_by(AnalyticsPresenceAuditDB.created_date.asc())
            .limit(30)
        )
        candidates = session.exec(stmt).all()

        for audit in candidates:
            if len(redispatched) + len(failed) >= max_actions:
                break

            session_id = str(audit.audit_session_id or "")
            tech = dict(audit.technical_details or {})
            if not _is_durable_tech(tech):
                skipped.append(session_id)
                continue
            if _already_recovered(tech):
                skipped.append(session_id)
                continue

            evidence = dict(getattr(audit, "evidence_summary", None) or {})
            from core.jobs.audit_task_config import resolve_stamped_discovery_budget_s

            stamped_budget = resolve_stamped_discovery_budget_s(tech, evidence)
            audit_threshold_s = discovering_stuck_threshold_seconds(
                discovery_budget_s=stamped_budget
            )

            age_s = utc_age_seconds(getattr(audit, "created_date", None), now)
            if age_s is None or age_s < audit_threshold_s:
                skipped.append(session_id)
                continue

            phase = resolve_durable_phase(session_id, tech, evidence)
            # Page work already started — discovering recovery must not cancel.
            if phase in _PAGE_WORK_PHASES | frozenset({"AGGREGATING", "VERIFYING"}):
                skipped.append(session_id)
                continue

            try:
                ledger = get_page_ledger(session_id)
                if int(ledger.snapshot().page_count or 0) > 0:
                    skipped.append(session_id)
                    continue
            except Exception:
                pass

            if _discovery_heartbeat_fresh(session_id, max_age_s=180.0):
                skipped.append(session_id)
                continue

            # Fresh discovery_in_progress without heartbeat (Redis down): still
            # protect until discovering threshold; past threshold allow redispatch.
            if evidence.get("discovery_in_progress") or tech.get(
                "discovery_in_progress"
            ):
                if _discovery_heartbeat_fresh(session_id, max_age_s=300.0):
                    skipped.append(session_id)
                    continue

            prior = int(tech.get("discovery_redispatch_count") or 0)
            entry_url = str(
                tech.get("entry_url") or tech.get("initial_url") or ""
            ).strip()
            trigger = str(tech.get("enqueue_trigger") or "").strip() or None
            schedule_id = tech.get("schedule_id")
            audit_id = getattr(audit, "id", None)
            if prior < 1 and entry_url:
                try:
                    from core.jobs.audit_celery_app import audit_celery_app
                    from core.platform.ids import coerce_canonical_platforms

                    platforms = coerce_canonical_platforms(
                        tech.get("platforms"),
                        audit_type=tech.get("audit_type"),
                    )
                    scope = tech.get("interaction_scope")
                    if not isinstance(scope, list):
                        scope = None
                    seeds = tech.get("inventory_seeds") or None
                    target = tech.get("requested_page_target")
                    audit_celery_app.send_task(
                        "audit.discover_urls",
                        args=[session_id, entry_url],
                        kwargs={
                            "inventory_seeds": list(seeds)
                            if isinstance(seeds, list)
                            else None,
                            "audit_id": int(getattr(audit, "id", 0) or 0),
                            "platforms": platforms or None,
                            "interaction_scope": scope,
                            "requested_page_target": int(target)
                            if target is not None
                            else None,
                            "force_sitemap_fallback": True,
                        },
                        queue="audit-discovery",
                    )
                    _stamp_discovery_redispatch(audit, count=prior + 1)
                    session.add(audit)
                    session.commit()
                    redispatched.append(session_id)
                    log_recovery_action(
                        audit_session_id=session_id,
                        action=ACTION_DISCOVERY_REDISPATCH,
                        status="RUNNING",
                        schedule_id=schedule_id,
                        audit_id=audit_id,
                        reason="discovering_zero_pages_redispatch",
                        execution_source="Celery",
                        trigger=trigger,
                        extra={"age_s": int(age_s), "redispatch_count": prior + 1},
                    )
                    continue
                except Exception as redispatch_exc:
                    logger.warning(
                        "discovering stuck redispatch failed session=%s: %s",
                        session_id,
                        redispatch_exc,
                    )

            try:
                set_cancel_requested(session_id, ttl_seconds=3600)
            except Exception as cancel_exc:
                logger.warning(
                    "discovering stuck cancel key failed session=%s: %s",
                    session_id,
                    cancel_exc,
                )
            fail_reason = "discovering_zero_pages_timeout"
            _mark_durable_stuck_failed(
                audit,
                age_s=age_s,
                reason=fail_reason,
            )
            session.add(audit)
            session.commit()
            failed.append(session_id)
            log_recovery_action(
                audit_session_id=session_id,
                action=ACTION_TERMINAL_FAIL,
                status="FAILED",
                schedule_id=schedule_id,
                audit_id=audit_id,
                reason=fail_reason,
                execution_source="Celery",
                trigger=trigger,
                extra={"age_s": int(age_s)},
            )
            log_recovery_exhausted(
                audit_session_id=session_id,
                error=fail_reason,
                result_id=audit_id,
                schedule_id=schedule_id,
                execution_source="Celery",
                trigger=trigger,
            )

    return {
        "ok": True,
        "threshold_s": threshold_s,
        "redispatched_count": len(redispatched),
        "redispatched": redispatched,
        "failed_count": len(failed),
        "failed": failed,
        "skipped_count": len(skipped),
    }


def _audit_has_page_progress(
    session_id: str,
    *,
    tech: Dict[str, Any],
    total_scenarios: int = 0,
) -> Tuple[bool, str]:
    """True when page work produced durable evidence (ledger or DB counts)."""
    if int(total_scenarios or 0) > 0:
        return True, "total_scenarios"
    collections = tech.get("page_collections")
    if isinstance(collections, dict) and collections:
        return True, "page_collections"
    if tech.get("page_collections_storage") == "audit_page_collections":
        return True, "page_collections_storage"
    counts = _ledger_progress_counts(session_id)
    completed = int(counts.get("completed") or 0)
    failed = int(counts.get("failed") or 0)
    page_count = int(counts.get("page_count") or 0)
    if completed + failed > 0:
        return True, "ledger_terminal_pages"
    if page_count > 0 and int(counts.get("queued") or 0) == 0 and int(
        counts.get("leased") or 0
    ) == 0:
        return True, "ledger_pages_idle"
    return False, SKIP_NO_PAGE_PROGRESS


def _stamp_aggregate_redispatch(audit: Any, *, count: int) -> None:
    tech = dict(audit.technical_details or {})
    tech["aggregate_redispatch_count"] = int(count)
    tech["aggregate_redispatch_at"] = datetime.now(timezone.utc).isoformat()
    audit.technical_details = tech


def recover_stuck_awaiting_aggregate_sync() -> Dict[str, Any]:
    """Redispatch aggregate or terminal-fail when pages exist but parent is RUNNING.

    Covers the Phase 08 gap: page workers finished (ledger drained / scenarios
    present) but ``audit.aggregate_scan`` never completed. Caps redispatches;
    never deletes Website Audit Results.
    """
    from sqlmodel import Session, select

    from core.jobs.audit_task_config import durable_orchestration_enabled
    from database import engine
    from models import AnalyticsPresenceAuditDB, utc_now

    if not durable_orchestration_enabled():
        return {
            "ok": False,
            "reason": "durable_orchestration_disabled",
            "redispatched_count": 0,
            "failed_count": 0,
            "skipped_count": 0,
        }

    threshold_s = aggregate_stuck_threshold_seconds()
    max_redispatch = aggregate_redispatch_max()
    max_actions = int(os.getenv("AUDIT_AGGREGATE_STUCK_MAX_RECOVERIES", "5"))
    now = utc_now()
    redispatched: List[str] = []
    failed: List[str] = []
    skipped: List[str] = []
    execution_source = "Celery"

    with Session(engine) as session:
        stmt = (
            select(AnalyticsPresenceAuditDB)
            .where(AnalyticsPresenceAuditDB.overall_status == "RUNNING")
            .order_by(AnalyticsPresenceAuditDB.created_date.asc())
            .limit(30)
        )
        candidates = session.exec(stmt).all()
        log_recovery_scan(
            candidates_count=len(candidates),
            execution_source=execution_source,
            extra={"recovery_kind": "awaiting_aggregate"},
        )

        for audit in candidates:
            if len(redispatched) + len(failed) >= max_actions:
                break

            session_id = str(audit.audit_session_id or "")
            tech = dict(audit.technical_details or {})
            trigger = str(tech.get("enqueue_trigger") or "").strip() or None
            schedule_id = tech.get("schedule_id")
            audit_id = int(getattr(audit, "id", 0) or 0)

            if not _is_durable_tech(tech):
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_NOT_DURABLE,
                    schedule_id=schedule_id,
                    audit_id=audit_id or None,
                    execution_source=execution_source,
                    trigger=trigger,
                )
                skipped.append(session_id)
                continue
            if _already_recovered(tech):
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_ALREADY_RECOVERED,
                    schedule_id=schedule_id,
                    audit_id=audit_id or None,
                    execution_source=execution_source,
                    trigger=trigger,
                )
                skipped.append(session_id)
                continue

            age_s = utc_age_seconds(getattr(audit, "created_date", None), now)
            if age_s is None or age_s < threshold_s:
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_TOO_YOUNG,
                    schedule_id=schedule_id,
                    audit_id=audit_id or None,
                    execution_source=execution_source,
                    trigger=trigger,
                    extra={"age_s": int(age_s) if age_s is not None else None},
                )
                skipped.append(session_id)
                continue

            evidence = dict(getattr(audit, "evidence_summary", None) or {})
            phase = resolve_durable_phase(session_id, tech, evidence)
            if phase in _DISCOVERY_PHASES:
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_PHASE_PROTECTED,
                    schedule_id=schedule_id,
                    audit_id=audit_id or None,
                    execution_source=execution_source,
                    trigger=trigger,
                    extra={"detail": phase},
                )
                skipped.append(session_id)
                continue

            has_pages, page_reason = _audit_has_page_progress(
                session_id,
                tech=tech,
                total_scenarios=int(getattr(audit, "total_scenarios", 0) or 0),
            )
            if not has_pages:
                log_recovery_skip(
                    audit_session_id=session_id,
                    reason=SKIP_NO_PAGE_PROGRESS,
                    schedule_id=schedule_id,
                    audit_id=audit_id or None,
                    execution_source=execution_source,
                    trigger=trigger,
                )
                skipped.append(session_id)
                continue

            try:
                from core.audit.deep_scan.page_ledger import get_page_ledger

                ledger = get_page_ledger(session_id, require_redis=False)
                if not ledger.is_drain_complete():
                    # Still scanning — leave to page redispatch / discovering recovery.
                    log_recovery_skip(
                        audit_session_id=session_id,
                        reason=SKIP_NOT_DRAINED,
                        schedule_id=schedule_id,
                        audit_id=audit_id or None,
                        execution_source=execution_source,
                        trigger=trigger,
                        extra={"page_signal": page_reason},
                    )
                    skipped.append(session_id)
                    continue
            except Exception as ledger_exc:
                logger.debug(
                    "aggregate stuck ledger check failed session=%s: %s",
                    session_id,
                    ledger_exc,
                )

            prior = int(tech.get("aggregate_redispatch_count") or 0)
            if prior < max_redispatch and audit_id:
                try:
                    from core.jobs.audit_watchdog import maybe_dispatch_aggregate

                    result = maybe_dispatch_aggregate(
                        audit_session_id=session_id,
                        audit_id=audit_id,
                        force=prior > 0,
                    )
                    if result.get("dispatched") or result.get("reason") == "promoted_deferred":
                        _stamp_aggregate_redispatch(audit, count=prior + 1)
                        session.add(audit)
                        session.commit()
                        redispatched.append(session_id)
                        log_recovery_action(
                            audit_session_id=session_id,
                            action=ACTION_AGGREGATE_REDISPATCH,
                            status="RUNNING",
                            schedule_id=schedule_id,
                            audit_id=audit_id,
                            reason="running_with_pages_no_aggregate",
                            execution_source=execution_source,
                            trigger=trigger,
                            extra={
                                "age_s": int(age_s),
                                "redispatch_count": prior + 1,
                                "page_signal": page_reason,
                                "dispatch_reason": result.get("reason"),
                            },
                        )
                        continue
                except Exception as redispatch_exc:
                    logger.warning(
                        "aggregate stuck redispatch failed session=%s: %s",
                        session_id,
                        redispatch_exc,
                    )

            fail_reason = "aggregate_redispatch_exhausted"
            try:
                from core.audit.aggregation.runtime_finish import (
                    persist_terminal_audit_failure,
                )
                from core.jobs.audit_task_config import set_cancel_requested

                try:
                    set_cancel_requested(session_id, ttl_seconds=3600)
                except Exception:
                    pass

                tech["stuck_recovered"] = True
                tech["stuck_recovery_reason"] = fail_reason
                tech["aggregate_redispatch_count"] = prior
                audit.technical_details = tech
                session.add(audit)
                session.commit()

                persist_terminal_audit_failure(
                    audit_id=audit_id,
                    audit_session_id=session_id,
                    reason=(
                        "Stuck RUNNING with page data but aggregate never finished "
                        f"(redispatches={prior}, age={int(age_s)}s)"
                    ),
                    phase="aggregate_stuck_recovery",
                    schedule_id=int(schedule_id) if schedule_id is not None else None,
                    extra_technical={
                        "stuck_recovered": True,
                        "stuck_recovery_reason": fail_reason,
                        "aggregate_redispatch_count": prior,
                    },
                    recommendations=[
                        "Audit recovered as failed: pages collected but aggregate stuck."
                    ],
                )
                failed.append(session_id)
                log_recovery_action(
                    audit_session_id=session_id,
                    action=ACTION_TERMINAL_FAIL,
                    status="FAILED",
                    schedule_id=schedule_id,
                    audit_id=audit_id or None,
                    reason=fail_reason,
                    execution_source=execution_source,
                    trigger=trigger,
                    extra={"age_s": int(age_s), "redispatch_count": prior},
                )
                log_recovery_exhausted(
                    audit_session_id=session_id,
                    error=fail_reason,
                    result_id=audit_id or None,
                    schedule_id=schedule_id,
                    execution_source=execution_source,
                    trigger=trigger,
                )
            except Exception as terminal_exc:
                logger.warning(
                    "aggregate stuck terminal fail failed session=%s: %s",
                    session_id,
                    terminal_exc,
                )
                skipped.append(session_id)

    return {
        "ok": True,
        "threshold_s": threshold_s,
        "redispatched_count": len(redispatched),
        "redispatched": redispatched,
        "failed_count": len(failed),
        "failed": failed,
        "skipped_count": len(skipped),
        "max_redispatch": max_redispatch,
    }
