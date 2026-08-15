"""Shared Celery enqueue for Tag / Page / Deep (manual, run-now, scheduled).

When ``AUDIT_DEEP_DURABLE_ORCHESTRATION`` is on, all three scan types enter the
same Redis → worker path. FastAPI / Beat only create the audit row and call
``enqueue_scan_work`` — they do not run CDP or Tag Scan in-process.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)

TRIGGER_MANUAL = "manual"
TRIGGER_SCHEDULED = "scheduled"
TRIGGER_RUN_NOW = "run_now"


def enqueue_scan_work(
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    *,
    schedule_id: Optional[int] = None,
    trigger: str = TRIGGER_MANUAL,
) -> Optional[Dict[str, Any]]:
    """Enqueue Tag/Page/Deep on Celery when durable orchestration is enabled.

    Returns a result dict with ``celery_task_id`` / ``scan_type``, or ``None``
    when durable is off or ``scan_type`` is not a router scan (legacy path).
    """
    from core.audit.scan_types import (
        SCAN_TYPE_DEEP,
        SCAN_TYPE_PAGE,
        SCAN_TYPE_TAG,
        resolve_scan_type,
    )
    from core.jobs.audit_task_config import durable_orchestration_enabled

    if not durable_orchestration_enabled():
        return None

    scan_type = resolve_scan_type(request)
    if scan_type not in {SCAN_TYPE_TAG, SCAN_TYPE_PAGE, SCAN_TYPE_DEEP}:
        return None

    if scan_type == SCAN_TYPE_TAG:
        return _enqueue_tag_scan(
            request,
            audit_session_id,
            audit_id,
            schedule_id=schedule_id,
            trigger=trigger,
        )
    if scan_type == SCAN_TYPE_PAGE:
        return _enqueue_page_scan(
            request,
            audit_session_id,
            audit_id,
            schedule_id=schedule_id,
            trigger=trigger,
        )
    return _enqueue_deep_scan(
        request,
        audit_session_id,
        audit_id,
        schedule_id=schedule_id,
        trigger=trigger,
    )


def _platforms_and_scope(
    request: AnalyticsPresenceAuditRequest,
) -> tuple[List[str], Optional[List[str]]]:
    from core.platform.ids import PLATFORM_LAUNCH, coerce_canonical_platforms

    platforms = coerce_canonical_platforms(
        audit_type=getattr(request, "audit_type", None) or PLATFORM_LAUNCH
    ) or [PLATFORM_LAUNCH]
    scope = list(getattr(request, "interaction_scope", None) or []) or None
    return platforms, scope


def _log_enqueue_crawl_event(
    *,
    audit_session_id: str,
    audit_id: int,
    platforms: List[str],
    message: str,
    level: str = "info",
    data: Optional[Dict[str, Any]] = None,
    project_id: Optional[int] = None,
) -> None:
    """Write an enqueue breadcrumb into logs/main/<platform>_crawl/."""
    try:
        from core.audit.deep_scan.durable_crawl_log import (
            log_durable_event,
            make_durable_audit_logger,
        )

        crawl_log = make_durable_audit_logger(
            audit_session_id,
            platforms=platforms,
            project_id=project_id,
            audit_id=int(audit_id or 0),
        )
        log_durable_event(
            crawl_log,
            message,
            level=level,
            data=data or {},
        )
    except Exception as exc:
        logger.debug("enqueue crawl breadcrumb skipped: %s", exc)


def _preflight_or_block_enqueue(
    *,
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    platforms: List[str],
    trigger: str,
    scan_type: str,
) -> Optional[Dict[str, Any]]:
    """Return a result dict when Celery enqueue must be skipped/blocked; else None."""
    from core.jobs.audit_worker_health import check_enqueue_preflight

    preflight = check_enqueue_preflight(scan_type=scan_type)
    if preflight.get("ok"):
        _log_enqueue_crawl_event(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            platforms=platforms,
            message=(
                f"Tag/Page/Deep enqueue preflight ok "
                f"scan_type={scan_type} trigger={trigger}"
            ),
            data={
                "phase": "enqueue_preflight_ok",
                "scan_type": scan_type,
                "trigger": trigger,
                "broker_url": preflight.get("broker_url"),
                "known_workers": preflight.get("known_workers") or [],
                "foreign_workers": preflight.get("foreign_workers") or [],
                "has_page_worker": preflight.get("has_page_worker"),
                "page_consumers": preflight.get("page_consumers") or [],
            },
            project_id=int(getattr(request, "project_id", 0) or 0) or None,
        )
        return None

    reason = str(preflight.get("reason") or "enqueue_preflight_failed")

    # Beat / sweep often runs ON audit-control; Celery inspect can miss "self"
    # and report no_audit_control_worker. Proceed so scheduled Page/Tag/Deep
    # stay on the same durable queue path as Manual Diagnose.
    if (
        trigger == TRIGGER_SCHEDULED
        and reason.startswith("no_audit_control_worker")
        and preflight.get("broker_reachable")
        and not (preflight.get("foreign_workers") or preflight.get("foreign_on_orchestrator"))
    ):
        logger.warning(
            "Scheduled enqueue proceeding despite control-worker inspect miss "
            "session=%s scan_type=%s reason=%s",
            audit_session_id,
            scan_type,
            reason,
        )
        _log_enqueue_crawl_event(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            platforms=platforms,
            message=(
                f"Scheduled enqueue proceeding despite preflight: {reason}"
            ),
            level="warning",
            data={
                "phase": "enqueue_preflight_scheduled_bypass",
                "scan_type": scan_type,
                "trigger": trigger,
                "reason": reason,
                "broker_url": preflight.get("broker_url"),
                "known_workers": preflight.get("known_workers") or [],
            },
            project_id=int(getattr(request, "project_id", 0) or 0) or None,
        )
        return None

    logger.warning(
        "Celery enqueue blocked session=%s scan_type=%s trigger=%s reason=%s",
        audit_session_id,
        scan_type,
        trigger,
        reason,
    )
    _log_enqueue_crawl_event(
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        platforms=platforms,
        message=f"Celery enqueue blocked: {reason}",
        level="error",
        data={
            "phase": "enqueue_preflight_blocked",
            "scan_type": scan_type,
            "trigger": trigger,
            "reason": reason,
            "broker_url": preflight.get("broker_url"),
            "known_workers": preflight.get("known_workers") or [],
            "foreign_workers": preflight.get("foreign_workers") or [],
            "has_page_worker": preflight.get("has_page_worker"),
            "page_consumers": preflight.get("page_consumers") or [],
        },
        project_id=int(getattr(request, "project_id", 0) or 0) or None,
    )

    # Caller may fall back to in-process for Tag / durable-off. Page Scan
    # scheduled path must not fall back (see scheduler._start_scheduled_audit).
    return {
        "ok": False,
        "blocked": False,
        "skip_celery": True,
        "reason": reason,
        "scan_type": scan_type,
        "preflight": preflight,
    }


def _stamp_enqueue_meta(
    *,
    audit_id: int,
    audit_session_id: str,
    schedule_id: Optional[int],
    celery_task_id: Optional[str],
    scan_type: str,
    platforms: List[str],
    trigger: str,
    mode: str,
) -> None:
    """Persist durable + trigger metadata for UI / stuck recovery."""
    try:
        from core.audit.scheduler import _stamp_schedule_trigger_meta

        _stamp_schedule_trigger_meta(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            schedule_id=schedule_id,
            celery_task_id=celery_task_id,
            mode=mode,
            platforms=platforms,
            audit_type=platforms[0] if platforms else None,
        )
    except Exception as stamp_exc:
        logger.debug("enqueue stamp skipped session=%s: %s", audit_session_id, stamp_exc)

    try:
        from sqlalchemy.orm.attributes import flag_modified
        from sqlmodel import select

        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                ).first()
            if audit is None:
                return
            tech = dict(audit.technical_details or {})
            tech["durable_orchestration"] = True
            tech["scan_type"] = scan_type
            tech["enqueue_trigger"] = trigger
            if celery_task_id:
                tech["celery_task_id"] = celery_task_id
            audit.technical_details = tech
            flag_modified(audit, "technical_details")
            session.add(audit)
            session.commit()
    except Exception as tech_exc:
        logger.debug(
            "enqueue technical_details stamp skipped session=%s: %s",
            audit_session_id,
            tech_exc,
        )


def _log_hop_enqueue(
    *,
    audit_session_id: str,
    audit_id: int,
    schedule_id: Optional[int],
    celery_task_id: Optional[str],
    scan_type: str,
    platforms: list,
    trigger: str,
    page_count: Optional[int] = None,
) -> None:
    """Structured hop_enqueue after a successful Celery .delay()."""
    try:
        from core.jobs.audit_worker_trace import HOP_ENQUEUE, log_pipeline_hop

        extras: Dict[str, Any] = {"queue": "audit-orchestrator"}
        if page_count is not None:
            extras["page_count"] = int(page_count)
        log_pipeline_hop(
            HOP_ENQUEUE,
            audit_session_id=audit_session_id,
            audit_id=int(audit_id),
            task_id=celery_task_id,
            schedule_id=schedule_id,
            platforms=platforms,
            scan_type=scan_type,
            trigger=trigger,
            status="queued",
            execution_source="Celery",
            extras=extras,
        )
    except Exception as exc:
        logger.debug("hop_enqueue log skipped: %s", exc)


def _enqueue_tag_scan(
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    *,
    schedule_id: Optional[int],
    trigger: str,
) -> Dict[str, Any]:
    from core.audit.scan_types import SCAN_TYPE_TAG, resolve_target_url
    from core.jobs.audit_tasks import orchestrate_tag_scan_task

    platforms, scope = _platforms_and_scope(request)
    blocked = _preflight_or_block_enqueue(
        request=request,
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        platforms=platforms,
        trigger=trigger,
        scan_type=SCAN_TYPE_TAG,
    )
    if blocked is not None:
        return blocked
    entry_url = resolve_target_url(request)
    async_result = orchestrate_tag_scan_task.delay(
        audit_session_id,
        audit_id,
        entry_url,
        platforms=platforms,
        interaction_scope=scope,
        project_id=int(getattr(request, "project_id", 0) or 0) or None,
        show_infrastructure_issues=bool(
            getattr(request, "show_infrastructure_issues", False)
        ),
    )
    task_id = getattr(async_result, "id", None)
    task_id_str = str(task_id) if task_id else ""
    _stamp_enqueue_meta(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        schedule_id=schedule_id,
        celery_task_id=task_id_str or None,
        scan_type=SCAN_TYPE_TAG,
        platforms=platforms,
        trigger=trigger,
        mode="celery_tag",
    )
    logger.info(
        "Tag Scan durable enqueue session=%s task_id=%s platform=%s trigger=%s",
        audit_session_id,
        task_id_str or None,
        platforms[0],
        trigger,
    )
    if task_id_str:
        _log_hop_enqueue(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            schedule_id=schedule_id,
            celery_task_id=task_id_str,
            scan_type=SCAN_TYPE_TAG,
            platforms=platforms,
            trigger=trigger,
        )
    _log_enqueue_crawl_event(
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        platforms=platforms,
        message=(
            f"Tag Scan durable enqueued task_id={task_id_str or None} "
            f"platform={platforms[0]} entry={entry_url}"
        ),
        data={
            "phase": "enqueue_tag_scan",
            "celery_task_id": task_id_str or None,
            "platform": platforms[0],
            "entry_url": entry_url,
            "trigger": trigger,
            "queue": "audit-orchestrator",
        },
        project_id=int(getattr(request, "project_id", 0) or 0) or None,
    )
    # Empty task id must not be treated as success (unowned RUNNING audits).
    ok = bool(task_id_str)
    return {
        "ok": ok,
        "scan_type": SCAN_TYPE_TAG,
        "celery_task_id": task_id_str or None,
        "durable_orchestration": True,
        "trigger": trigger,
        **({} if ok else {"reason": "empty_celery_task_id"}),
    }


def _enqueue_page_scan(
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    *,
    schedule_id: Optional[int],
    trigger: str,
) -> Dict[str, Any]:
    from core.audit.scan_types import SCAN_TYPE_PAGE, resolve_page_scan_urls, resolve_target_url
    from core.jobs.audit_tasks import orchestrate_page_scan_task

    platforms, scope = _platforms_and_scope(request)
    blocked = _preflight_or_block_enqueue(
        request=request,
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        platforms=platforms,
        trigger=trigger,
        scan_type=SCAN_TYPE_PAGE,
    )
    if blocked is not None:
        return blocked
    entry_url = resolve_target_url(request)
    urls = resolve_page_scan_urls(request) or [entry_url]
    async_result = orchestrate_page_scan_task.delay(
        audit_session_id,
        audit_id,
        urls,
        platforms=platforms,
        interaction_scope=scope,
    )
    task_id = getattr(async_result, "id", None)
    task_id_str = str(task_id) if task_id else ""
    _stamp_enqueue_meta(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        schedule_id=schedule_id,
        celery_task_id=task_id_str or None,
        scan_type=SCAN_TYPE_PAGE,
        platforms=platforms,
        trigger=trigger,
        mode="celery_page",
    )
    try:
        from core.audit.page_scan.service import PageScanService

        PageScanService._stamp_page_scan_meta(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            requested_urls=urls,
            target_url=entry_url,
            platforms=platforms,
            audit_type=platforms[0],
        )
    except Exception as stamp_exc:
        logger.debug("Page scan stamp skipped: %s", stamp_exc)

    logger.info(
        "Page Scan durable enqueue session=%s task_id=%s platform=%s "
        "pages=%s trigger=%s",
        audit_session_id,
        task_id_str or None,
        platforms[0],
        len(urls),
        trigger,
    )
    if task_id_str:
        _log_hop_enqueue(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            schedule_id=schedule_id,
            celery_task_id=task_id_str,
            scan_type=SCAN_TYPE_PAGE,
            platforms=platforms,
            trigger=trigger,
            page_count=len(urls),
        )
    ok = bool(task_id_str)
    return {
        "ok": ok,
        "scan_type": SCAN_TYPE_PAGE,
        "celery_task_id": task_id_str or None,
        "durable_orchestration": True,
        "page_count": len(urls),
        "trigger": trigger,
        **({} if ok else {"reason": "empty_celery_task_id"}),
    }


def _enqueue_deep_scan(
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    *,
    schedule_id: Optional[int],
    trigger: str,
) -> Dict[str, Any]:
    from core.audit.depth_limits import normalize_audit_depth, resolve_deep_scan_page_cap
    from core.audit.scan_types import SCAN_TYPE_DEEP, resolve_target_url
    from core.jobs.audit_tasks import orchestrate_deep_scan_task

    platforms, scope = _platforms_and_scope(request)
    blocked = _preflight_or_block_enqueue(
        request=request,
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        platforms=platforms,
        trigger=trigger,
        scan_type=SCAN_TYPE_DEEP,
    )
    if blocked is not None:
        return blocked
    entry_url = resolve_target_url(request)

    # Manual Diagnose may pass an exclusive URL list; schedules always defer
    # discovery (urls=None) so deep never collapses to a one-page run.
    from core.audit.deep_scan.service import explicit_request_urls

    if trigger == TRIGGER_SCHEDULED:
        urls = None
        inventory_seeds = [
            str(u).strip()
            for u in (getattr(request, "urls", None) or [])
            if str(u).strip()
        ] or None
    else:
        urls = explicit_request_urls(request)
        inventory_seeds = None

    req_depth = normalize_audit_depth(getattr(request, "audit_depth", None) or "all")
    audit_depth = "all" if req_depth == "single" else req_depth
    async_result = orchestrate_deep_scan_task.delay(
        audit_session_id,
        audit_id,
        entry_url,
        urls=urls,
        inventory_seeds=inventory_seeds,
        platforms=platforms,
        interaction_scope=scope,
        journeys=list(getattr(request, "journeys", None) or []) or None,
        requested_page_target=resolve_deep_scan_page_cap(audit_depth=audit_depth),
    )
    task_id = getattr(async_result, "id", None)
    task_id_str = str(task_id) if task_id else ""
    _stamp_enqueue_meta(
        audit_id=audit_id,
        audit_session_id=audit_session_id,
        schedule_id=schedule_id,
        celery_task_id=task_id_str or None,
        scan_type=SCAN_TYPE_DEEP,
        platforms=platforms,
        trigger=trigger,
        mode="celery_deep",
    )
    logger.info(
        "Deep Scan durable enqueue session=%s task_id=%s platform=%s "
        "deferred_discovery=%s trigger=%s",
        audit_session_id,
        task_id_str or None,
        platforms[0],
        urls is None,
        trigger,
    )
    if task_id_str:
        _log_hop_enqueue(
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            schedule_id=schedule_id,
            celery_task_id=task_id_str,
            scan_type=SCAN_TYPE_DEEP,
            platforms=platforms,
            trigger=trigger,
        )
    ok = bool(task_id_str)
    return {
        "ok": ok,
        "scan_type": SCAN_TYPE_DEEP,
        "celery_task_id": task_id_str or None,
        "durable_orchestration": True,
        "discovery_deferred_to_celery": urls is None,
        "trigger": trigger,
        **({} if ok else {"reason": "empty_celery_task_id"}),
    }
