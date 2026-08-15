"""Deep/Page finish spine: aggregate → ExactValidation → gate → persist → WS.

Phase 07: every finish path leaves a terminal Website Audit Results row and
emits structured ``result_persisted`` / ``terminal_failure_persisted`` logs.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy.orm.attributes import flag_modified
from sqlmodel import select

from core.audit.aggregation.audit_aggregator import aggregate_runtime_audit_result
from core.audit.coverage.completeness_gate import (
    evaluate_deep_scan_gate,
    evaluate_page_scan_gate,
)
from core.audit.coverage.stamp import apply_classic_page_count_fields
from core.audit.issue_counting import normalize_audit_url
from core.audit.scan_types import SCAN_TYPE_DEEP, SCAN_TYPE_PAGE
from core.audit.scoring import (
    calculate_layered_validation_scores,
    calculate_weighted_health_score,
    count_scenario_statuses,
    overall_status_from_weighted_score,
)
from database import get_db_session
from models import AnalyticsPresenceAuditDB

logger = logging.getLogger(__name__)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _optional_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _trace_from_audit(
    audit: Any,
    *,
    status: Optional[str] = None,
    error: Optional[str] = None,
    schedule_id: Optional[int] = None,
    scan_type: Optional[str] = None,
    platform: Optional[str] = None,
    trigger: Optional[str] = None,
) -> Dict[str, Any]:
    """Build Phase 01 correlation context from an audit row + overrides."""
    from core.jobs.audit_enqueue_contract import build_audit_trace_context

    tech = dict(getattr(audit, "technical_details", None) or {})
    platforms = tech.get("platforms") or []
    resolved_platform = platform
    if not resolved_platform and isinstance(platforms, list) and platforms:
        resolved_platform = str(platforms[0] or "").strip() or None
    if not resolved_platform:
        resolved_platform = str(
            tech.get("audit_type") or getattr(audit, "audit_type", "") or ""
        ).strip() or None
    return build_audit_trace_context(
        project_id=_optional_int(getattr(audit, "project_id", None)),
        schedule_id=_optional_int(schedule_id if schedule_id is not None else tech.get("schedule_id")),
        audit_session_id=str(getattr(audit, "audit_session_id", "") or "") or None,
        audit_id=_optional_int(getattr(audit, "id", None)),
        platform=resolved_platform,
        scan_type=scan_type or (str(tech.get("scan_type") or "").strip() or None),
        trigger=trigger or (str(tech.get("enqueue_trigger") or "").strip() or None),
        operation="update",
        status=status
        or str(getattr(audit, "overall_status", "") or "").strip()
        or None,
        result_id=_optional_int(getattr(audit, "id", None)),
        error=error,
        database_operation="UPDATE",
        completed_at=_utc_now_iso(),
    )


def log_result_persisted(
    audit: Any,
    *,
    status: Optional[str] = None,
    error: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Emit ``result_persisted`` after a terminal Website Audit Results UPDATE."""
    from core.jobs.audit_enqueue_contract import log_audit_trace

    trace = _trace_from_audit(
        audit,
        status=status or str(getattr(audit, "overall_status", "") or "") or None,
        error=error,
    )
    counts = {
        "total_scenarios": int(getattr(audit, "total_scenarios", 0) or 0),
        "passed_scenarios": int(getattr(audit, "passed_scenarios", 0) or 0),
        "failed_scenarios": int(getattr(audit, "failed_scenarios", 0) or 0),
        "warning_scenarios": int(getattr(audit, "warning_scenarios", 0) or 0),
        "health_score": int(getattr(audit, "health_score", 0) or 0),
    }
    payload = {**trace, **counts}
    if extra:
        payload.update({k: v for k, v in extra.items() if v is not None})
    log_audit_trace("result_persisted", payload)


def log_partial_failure_summary(
    *,
    audit_id: int,
    audit_session_id: str,
    failed_page_count: int,
    schedule_id: Optional[int] = None,
    continued: bool = True,
) -> None:
    """Emit ``partial_failure_summary`` when some pages failed but scan continued."""
    from core.jobs.audit_enqueue_contract import (
        build_audit_trace_context,
        log_audit_trace,
    )

    if int(failed_page_count or 0) <= 0:
        return
    trace = build_audit_trace_context(
        schedule_id=schedule_id,
        audit_session_id=audit_session_id,
        audit_id=audit_id,
        result_id=audit_id,
        operation="update",
        status="partial",
        database_operation="UPDATE",
        completed_at=_utc_now_iso(),
    )
    log_audit_trace(
        "partial_failure_summary",
        {
            **trace,
            "failed_page_count": int(failed_page_count),
            "continued": bool(continued),
        },
    )


def maybe_writeback_schedule_on_terminal(
    *,
    audit: Any = None,
    audit_id: Optional[int] = None,
    audit_session_id: str = "",
    overall_status: str = "",
    schedule_id: Optional[int] = None,
) -> bool:
    """Phase 05 hook: write schedule ``last_status`` after terminal persist.

    Prefer a single helper owned by Phase 05 when present; never raise.
    """
    resolved_schedule_id = schedule_id
    if resolved_schedule_id is None and audit is not None:
        tech = dict(getattr(audit, "technical_details", None) or {})
        resolved_schedule_id = _optional_int(tech.get("schedule_id"))
    if resolved_schedule_id is None:
        return False
    status = str(
        overall_status
        or (getattr(audit, "overall_status", None) if audit is not None else "")
        or ""
    ).strip()
    session_id = str(
        audit_session_id
        or (getattr(audit, "audit_session_id", None) if audit is not None else "")
        or ""
    )
    result_id = _optional_int(
        audit_id or (getattr(audit, "id", None) if audit is not None else None)
    )
    try:
        from core.audit.schedule_lifecycle import writeback_schedule_on_terminal

        return bool(
            writeback_schedule_on_terminal(
                schedule_id=int(resolved_schedule_id),
                audit_session_id=session_id,
                overall_status=status,
                audit_id=result_id,
                audit=audit,
            )
        )
    except ImportError:
        return False
    except Exception as exc:
        logger.debug(
            "schedule writeback skipped schedule_id=%s session=%s: %s",
            resolved_schedule_id,
            session_id,
            exc,
        )
        return False


def after_terminal_persist(
    audit: Any,
    *,
    event: str = "result_persisted",
    status: Optional[str] = None,
    error: Optional[str] = None,
    phase: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Shared post-commit logging + schedule writeback for terminal writes."""
    from core.jobs.audit_enqueue_contract import log_audit_trace

    resolved_status = status or str(getattr(audit, "overall_status", "") or "") or None
    if event == "terminal_failure_persisted":
        # Phase 01/07 contract uses status=FAIL in logs for crash/enqueue fails.
        trace = _trace_from_audit(
            audit,
            status="FAIL",
            error=error,
        )
        if phase:
            trace["phase"] = phase
        log_audit_trace(
            "terminal_failure_persisted",
            trace,
            level=logging.WARNING,
        )
    else:
        log_result_persisted(
            audit,
            status=resolved_status,
            error=error,
            extra=extra,
        )
    maybe_writeback_schedule_on_terminal(
        audit=audit,
        overall_status=str(resolved_status or ""),
    )


def resolve_terminal_overall_status(
    *,
    completeness_status: str,
    health_score: int,
) -> str:
    """Map finish-gate + health score to a terminal product overall_status.

    Page/Deep finish must leave RUNNING so the dashboard stops treating the
    audit as in-progress. Failed completeness stays FAIL; otherwise use the
    existing weighted-score bands (COMPLETED / WARN / FAIL).
    """
    if str(completeness_status or "").strip().lower() == "failed":
        return "FAIL"
    return overall_status_from_weighted_score(int(health_score or 0))


def apply_terminal_audit_fields(
    audit: Any,
    *,
    scenarios: Sequence[Mapping[str, Any]],
    completeness_status: str,
) -> Dict[str, Any]:
    """Stamp terminal status/health/counts on an audit row (preserves CANCELLED)."""
    current = str(getattr(audit, "overall_status", "") or "").strip().upper()
    if current == "CANCELLED":
        return {
            "overall_status": "CANCELLED",
            "health_score": int(getattr(audit, "health_score", 0) or 0),
            "skipped": True,
        }

    scenario_list = [dict(row) for row in (scenarios or []) if isinstance(row, Mapping)]
    weighted = calculate_weighted_health_score(scenario_list)
    layered = calculate_layered_validation_scores(scenario_list)
    # Keep PRD weighted health as the persisted health_score (backward compatible).
    # Presence / accuracy / coverage are stamped alongside for the redesigned report.
    health_score = int(weighted.get("health_score", 0) or 0)
    counts = count_scenario_statuses(scenario_list)
    overall_status = resolve_terminal_overall_status(
        completeness_status=completeness_status,
        health_score=health_score,
    )

    audit.overall_status = overall_status
    audit.health_score = health_score
    audit.total_scenarios = int(counts["total"])
    audit.passed_scenarios = int(counts["passed"])
    audit.failed_scenarios = int(counts["failed"])
    audit.warning_scenarios = int(counts["warning"])

    recommendations = list(getattr(audit, "recommendations", None) or [])
    if not recommendations or recommendations == ["Audit in progress..."]:
        if overall_status == "FAIL":
            audit.recommendations = ["Audit completed with failures."]
        elif overall_status == "WARN":
            audit.recommendations = ["Audit completed with warnings."]
        else:
            audit.recommendations = ["Audit completed successfully."]

    category_breakdown = weighted.get("category_scores") or {}
    technical = dict(getattr(audit, "technical_details", None) or {})
    if isinstance(category_breakdown, dict) and category_breakdown:
        technical["category_breakdown"] = category_breakdown
    technical["validation_layers"] = {
        "presence_score": layered.get("presence_score"),
        "accuracy_score": layered.get("accuracy_score"),
        "coverage_score": layered.get("coverage_score"),
        "page_score": layered.get("page_score"),
        "executed": layered.get("executed"),
        "not_applicable": layered.get("not_applicable"),
        "weighted_health_score": health_score,
    }
    audit.technical_details = technical

    evidence = dict(getattr(audit, "evidence_summary", None) or {})
    from core.audit.scoring import category_scores_to_percentage_map

    if isinstance(category_breakdown, dict) and category_breakdown:
        evidence["category_scores"] = category_scores_to_percentage_map(category_breakdown)
    evidence["presence_score"] = layered.get("presence_score")
    evidence["accuracy_score"] = layered.get("accuracy_score")
    evidence["coverage_score"] = layered.get("coverage_score")
    evidence["page_score"] = layered.get("page_score")
    evidence["validation_layers"] = technical["validation_layers"]
    audit.evidence_summary = evidence

    from models.base import utc_now
    from core.audit.website_menu_results import stamp_audit_duration

    setattr(audit, "last_progress_at", utc_now())
    stamp_audit_duration(audit, scenarios=scenario_list)

    return {
        "overall_status": overall_status,
        "health_score": health_score,
        "presence_score": layered.get("presence_score"),
        "accuracy_score": layered.get("accuracy_score"),
        "coverage_score": layered.get("coverage_score"),
        "page_score": layered.get("page_score"),
        "total_scenarios": int(counts["total"]),
        "skipped": False,
    }


def persist_terminal_audit_failure(
    *,
    audit_id: int = 0,
    audit_session_id: str = "",
    reason: str,
    phase: str,
    scan_type: Optional[str] = None,
    audit_type: Optional[str] = None,
    schedule_id: Optional[int] = None,
    scheduled: Optional[bool] = None,
    recommendations: Optional[List[str]] = None,
    extra_technical: Optional[Dict[str, Any]] = None,
) -> bool:
    """Persist a terminal FAILED audit row for Website Audit Results.

    Shared by enqueue failures, ScanRouter crashes, aggregate fail-closed, and
    watchdog aborts so every scan leaves a durable, queryable result.
    """
    if not audit_id and not audit_session_id:
        return False
    try:
        with get_db_session() as session:
            audit = None
            if audit_id:
                audit = session.get(AnalyticsPresenceAuditDB, int(audit_id))
            if audit is None and audit_session_id:
                audit = session.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                ).first()
            if audit is None:
                return False

            current = str(getattr(audit, "overall_status", "") or "").strip().upper()
            if current in {"CANCELLED", "CANCELED", "COMPLETED", "FAILED", "FAIL", "WARN"}:
                # Already terminal — still attempt schedule writeback once.
                maybe_writeback_schedule_on_terminal(
                    audit=audit,
                    overall_status=current,
                )
                return True

            technical = dict(audit.technical_details or {})
            if scheduled is not None:
                technical["scheduled"] = bool(scheduled)
            if schedule_id is not None:
                technical["schedule_id"] = int(schedule_id)
            if scan_type:
                technical["scan_type"] = str(scan_type)
            if audit_type:
                from core.platform.ids import normalize_platform_id

                platform = normalize_platform_id(audit_type)
                technical["audit_type"] = platform
                technical["platforms"] = [platform]
            technical["background_failure"] = {
                "phase": str(phase or "unknown"),
                "reason": str(reason or "unknown")[:1000],
                "scan_type": scan_type,
            }
            if extra_technical:
                for key, value in extra_technical.items():
                    if value is not None:
                        technical[key] = value
            audit.technical_details = technical
            flag_modified(audit, "technical_details")
            audit.overall_status = "FAILED"
            if recommendations:
                audit.recommendations = list(recommendations)
            elif not list(getattr(audit, "recommendations", None) or []):
                audit.recommendations = [
                    f"Audit failed: {str(reason or phase)[:500]}"
                ]
            session.add(audit)
            session.commit()
            after_terminal_persist(
                audit,
                event="terminal_failure_persisted",
                status="FAILED",
                error=str(reason or phase)[:1000],
                phase=str(phase or "unknown"),
            )
            return True
    except Exception as exc:
        logger.warning(
            "persist_terminal_audit_failure failed session=%s: %s",
            audit_session_id or audit_id,
            exc,
        )
        return False


def persist_best_effort_terminal_result(
    *,
    audit_id: int,
    audit_session_id: str,
    scan_type: str = SCAN_TYPE_DEEP,
    failure_reason: str = "",
) -> Dict[str, Any]:
    """Terminalize an audit from page collections / live scenarios after finish errors.

    Ensures Website Audit Results always get a stored result even when ExactValidation
    or the full verification spine fails after pages were collected.
    """
    with get_db_session() as session:
        audit = None
        if audit_id:
            audit = session.get(AnalyticsPresenceAuditDB, int(audit_id))
        if audit is None and audit_session_id:
            audit = session.exec(
                select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                )
            ).first()
        if audit is None:
            return {"ok": False, "reason": "audit_not_found"}

        current = str(getattr(audit, "overall_status", "") or "").strip().upper()
        if current in {"CANCELLED", "CANCELED"}:
            return {"ok": True, "skipped": True, "overall_status": current}

        data = build_audit_data_from_row(audit, session=session)
        scenarios = list(data.get("scenario_results") or [])
        completeness = "partial" if scenarios else "failed"
        if failure_reason:
            technical = dict(getattr(audit, "technical_details", None) or {})
            technical["verification_spine_fallback"] = {
                "reason": str(failure_reason)[:1000],
                "phase": "best_effort_terminal",
            }
            audit.technical_details = technical
            flag_modified(audit, "technical_details")

        terminal = apply_terminal_audit_fields(
            audit,
            scenarios=scenarios,
            completeness_status=completeness,
        )
        if not terminal.get("skipped"):
            try:
                persist_finish_scenario_rows(
                    session,
                    audit_id=int(audit.id),
                    scenarios=scenarios,
                )
            except Exception as scenario_exc:
                logger.warning(
                    "best-effort scenario persist failed session=%s: %s",
                    audit_session_id,
                    scenario_exc,
                )
        evidence = dict(getattr(audit, "evidence_summary", None) or {})
        evidence["scan_type"] = scan_type
        evidence["completeness_status"] = completeness
        evidence.pop("live_partial", None)
        audit.evidence_summary = evidence
        flag_modified(audit, "evidence_summary")
        technical = dict(getattr(audit, "technical_details", None) or {})
        technical["scan_type"] = scan_type
        technical.pop("live_partial", None)
        audit.technical_details = technical
        flag_modified(audit, "technical_details")
        session.add(audit)
        session.commit()
        if not terminal.get("skipped"):
            after_terminal_persist(
                audit,
                status=str(terminal.get("overall_status") or ""),
                error=str(failure_reason or "")[:500] or None,
                extra={"fallback": True},
            )
        return {
            "ok": True,
            "overall_status": terminal.get("overall_status"),
            "health_score": terminal.get("health_score"),
            "total_scenarios": terminal.get("total_scenarios"),
            "completeness_status": completeness,
            "fallback": True,
        }


def _scenario_db_row(
    audit_id: int,
    scenario_data: Mapping[str, Any],
    *,
    index: int = 0,
    fallback_source_url: str = "",
) -> Any:
    """Build one AnalyticsPresenceScenarioDB from an engine scenario dict."""
    from core.audit.prescriptive_audit_fields import prepare_scenario_db_kwargs
    from models import AnalyticsPresenceScenarioDB

    kwargs = prepare_scenario_db_kwargs(
        dict(scenario_data),
        fallback_source_url=fallback_source_url,
    )
    scenario_id = str(
        kwargs.get("scenario_id")
        or scenario_data.get("id")
        or f"scenario_{index + 1}"
    )[:100]
    title = str(
        kwargs.get("scenario_title")
        or scenario_data.get("title")
        or scenario_id
    )[:255]
    status = str(kwargs.get("status") or "UNKNOWN")[:20]
    source_url = str(kwargs.get("source_url") or "").strip()[:500] or None
    filter_key = kwargs.get("interaction_filter_key")
    if filter_key is not None:
        filter_key = str(filter_key)[:32] or None
    category = kwargs.get("category")
    if category is not None:
        category = str(category)[:128] or None
    return AnalyticsPresenceScenarioDB(
        audit_id=audit_id,
        scenario_id=scenario_id,
        scenario_title=title,
        status=status,
        evidence=kwargs.get("evidence"),
        details=kwargs.get("details"),
        recommendation=kwargs.get("recommendation"),
        source_url=source_url,
        interaction_filter_key=filter_key,
        category=category,
        ui_details=kwargs.get("ui_details"),
        element_metadata=kwargs.get("element_metadata"),
    )


def persist_finish_scenario_rows(
    session: Any,
    *,
    audit_id: int,
    scenarios: Sequence[Mapping[str, Any]],
) -> int:
    """Replace AnalyticsPresenceScenarioDB rows from finish payload (idempotent).

    Prescriptive fields (``expected_contract``, ``gap_code``, etc.) live on the
    scenario dict top level from CDP; fold them into ``element_metadata`` so the
    results UI can render Technical Fix for non–page-view/scroll interactions.
    """
    from sqlmodel import select

    from models import AnalyticsPresenceScenarioDB

    scenario_list = [dict(row) for row in (scenarios or []) if isinstance(row, Mapping)]
    existing = session.exec(
        select(AnalyticsPresenceScenarioDB).where(
            AnalyticsPresenceScenarioDB.audit_id == audit_id
        )
    ).all()
    for row in existing:
        session.delete(row)

    written = 0
    for index, scenario_data in enumerate(scenario_list):
        session.add(_scenario_db_row(audit_id, scenario_data, index=index))
        written += 1
    return written


def persist_live_scenario_rows(
    session: Any,
    *,
    audit_id: int,
    scenarios: Sequence[Mapping[str, Any]],
    delete_source_urls: Optional[Sequence[str]] = None,
    fallback_source_url: str = "",
) -> int:
    """Upsert one URL's scenario rows mid-run (shared live helper).

    Deletes prior rows for ``delete_source_urls`` then inserts via
    ``prepare_scenario_db_kwargs``. Used by in-process orchestrator live persist
    and durable ``scan_page_task`` (T15).
    """
    from models import AnalyticsPresenceScenarioDB

    urls = [str(u).strip() for u in (delete_source_urls or []) if str(u).strip()]
    if urls:
        session.query(AnalyticsPresenceScenarioDB).filter(
            AnalyticsPresenceScenarioDB.audit_id == audit_id,
            AnalyticsPresenceScenarioDB.source_url.in_(urls),
        ).delete(synchronize_session=False)

    written = 0
    for index, scenario_data in enumerate(scenarios or []):
        if not isinstance(scenario_data, Mapping):
            continue
        session.add(
            _scenario_db_row(
                audit_id,
                scenario_data,
                index=index,
                fallback_source_url=fallback_source_url,
            )
        )
        written += 1
    return written


def _live_source_url_variants(raw: str) -> List[str]:
    """Normalized URL variants for live delete scope."""
    variants: set[str] = set()
    text = str(raw or "").strip()
    if text:
        variants.add(text)
    normalized = normalize_audit_url(text) if text else ""
    if normalized and normalized != "/":
        variants.add(normalized)
        parts = urlsplit(normalized)
        host = parts.netloc
        if host.startswith("www."):
            variants.add(urlunsplit((parts.scheme, host[4:], parts.path, "", "")))
        elif host:
            variants.add(urlunsplit((parts.scheme, f"www.{host}", parts.path, "", "")))
    return [v for v in variants if v]


def persist_one_url_live(
    *,
    audit_id: int,
    audit_session_id: str,
    source_url: str,
    scenarios: Sequence[Mapping[str, Any]],
    completed_urls: int,
    total_urls: int,
) -> int:
    """Persist one URL live + stamp RUNNING live_partial counters."""
    if not audit_id and not audit_session_id:
        return 0
    total_n = max(0, int(total_urls or 0))
    completed_n = max(0, int(completed_urls or 0))
    fallback = normalize_audit_url(source_url) if source_url else ""
    if fallback == "/":
        fallback = str(source_url or "").strip()
    normalized_rows: List[Dict[str, Any]] = []
    for scenario_data in scenarios or []:
        if not isinstance(scenario_data, Mapping):
            continue
        row = dict(scenario_data)
        row_url = str(row.get("source_url") or source_url or "").strip()
        if row_url:
            norm = normalize_audit_url(row_url)
            row["source_url"] = norm if norm != "/" else row_url
        normalized_rows.append(row)

    with get_db_session() as live_db:
        audit = None
        if audit_id:
            audit = live_db.get(AnalyticsPresenceAuditDB, int(audit_id))
        if audit is None and audit_session_id:
            audit = live_db.exec(
                select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                )
            ).first()
        if audit is None:
            return 0
        status = str(audit.overall_status or "").upper()
        if status in {"CANCELLED", "FAILED"}:
            return 0

        written = persist_live_scenario_rows(
            live_db,
            audit_id=int(audit.id),
            scenarios=normalized_rows,
            delete_source_urls=_live_source_url_variants(source_url),
            fallback_source_url=fallback,
        )
        live_db.flush()

        audit.overall_status = "RUNNING"
        live_es = dict(audit.evidence_summary or {})
        prev_total = int(live_es.get("total_urls") or 0)
        if prev_total > total_n:
            total_n = prev_total
        prev_completed = int(live_es.get("completed_urls") or 0)
        completed_n = max(prev_completed, completed_n)
        live_es["live_partial"] = True
        live_es["completed_urls"] = completed_n
        live_es["total_urls"] = max(total_n, 1) if total_n <= 0 else total_n
        apply_classic_page_count_fields(
            live_es,
            declared=int(live_es["total_urls"]),
            checked=completed_n,
        )
        audit.evidence_summary = live_es
        flag_modified(audit, "evidence_summary")

        live_td = dict(audit.technical_details or {})
        live_td["live_partial"] = True
        live_td["multi_url_analysis"] = int(live_es["total_urls"]) > 1
        if source_url:
            requested = list(live_td.get("requested_urls") or [])
            existing_norm = {
                normalize_audit_url(u)
                for u in requested
                if isinstance(u, str) and u
            }
            src_norm = normalize_audit_url(source_url)
            if src_norm not in existing_norm and source_url not in requested:
                requested.append(source_url)
                live_td["requested_urls"] = requested
        audit.technical_details = live_td
        flag_modified(audit, "technical_details")
        live_db.add(audit)
        live_db.commit()
        return written


def map_engine_validation_to_contract(ev_result: Mapping[str, Any]) -> Dict[str, Any]:
    """Map runtime EV adapter output to Tag-Scan-compatible contract statuses."""
    ran = bool(ev_result.get("exact_validation_run"))
    engine_status = str(ev_result.get("status") or "").strip().lower()
    reason = str(ev_result.get("reason") or "").strip()

    if not ran:
        # Lock / singleflight denial or skip — do not mark as global validation failure.
        return {
            "validation_status": "not_run",
            "exact_validation_run": False,
            "exact_validation_pass": None,
            "reason": reason or "validation_not_run",
        }

    if engine_status in {"passed", "no_issues", "valid"}:
        return {
            "validation_status": "no_issues",
            "exact_validation_run": True,
            "exact_validation_pass": True,
            "reason": reason,
        }

    if engine_status in {"failed", "issues_found", "invalid"}:
        # Engine ran: treat page-level EV failures as issues_found (not completeness crash).
        # Only escalate to validation_status=failed when the adapter marks a hard error.
        hard_fail = reason in {
            "validation_engine_error",
            "validation_exception",
        } or bool(ev_result.get("hard_fail"))
        if hard_fail:
            return {
                "validation_status": "failed",
                "exact_validation_run": True,
                "exact_validation_pass": False,
                "reason": reason or "validation_failed",
            }
        return {
            "validation_status": "issues_found",
            "exact_validation_run": True,
            "exact_validation_pass": False,
            "reason": reason or "validation_issues_found",
        }

    return {
        "validation_status": "not_run",
        "exact_validation_run": False,
        "exact_validation_pass": None,
        "reason": reason or f"unknown_engine_status:{engine_status}",
    }


def _scenario_rows_as_dicts(rows: Any) -> List[Dict[str, Any]]:
    """Normalize ORM relationship rows or plain dicts into aggregator/EV dicts.

    ``AnalyticsPresenceAuditDB.scenario_results`` is a Relationship of
    ``AnalyticsPresenceScenarioDB`` instances — never assign plain dicts to it.
    """
    from core.audit.prescriptive_audit_fields import enrich_scenario_api_dict

    out: List[Dict[str, Any]] = []
    for row in rows or []:
        if isinstance(row, Mapping):
            out.append(enrich_scenario_api_dict(dict(row)))
            continue
        source_url = str(getattr(row, "source_url", None) or "")
        out.append(
            enrich_scenario_api_dict(
                {
                    "scenario_id": getattr(row, "scenario_id", None),
                    "title": getattr(row, "scenario_title", None),
                    "scenario_title": getattr(row, "scenario_title", None),
                    "status": getattr(row, "status", None),
                    "page_url": source_url,
                    "url": source_url,
                    "source_url": source_url,
                    "interaction_filter_key": getattr(row, "interaction_filter_key", None),
                    "details": getattr(row, "details", None),
                    "evidence": getattr(row, "evidence", None),
                    "recommendation": getattr(row, "recommendation", None),
                    "element_metadata": getattr(row, "element_metadata", None),
                    "category": getattr(row, "category", None),
                    "ui_details": getattr(row, "ui_details", None),
                }
            )
        )
    return out


def build_audit_data_from_row(audit: Any, session: Any = None) -> Dict[str, Any]:
    """Assemble aggregator/EV input from an AnalyticsPresenceAuditDB-like row.

    Pass ``session`` when the caller already holds a DB session. Opening a nested
    ``get_db_session()`` while another session is open is unsafe on MySQL hosts
    with a short ``wait_timeout`` (often 60s): the nested checkout can raise
    ``OperationalError``, which previously was swallowed and left finish with
    zero scenarios even though ``audit_page_collections`` rows existed.
    """
    technical = dict(getattr(audit, "technical_details", None) or {})
    evidence = dict(getattr(audit, "evidence_summary", None) or {})
    scenarios = _scenario_rows_as_dicts(getattr(audit, "scenario_results", None) or [])
    discovered = list(
        technical.get("discovered_interactions")
        or evidence.get("discovered_interactions")
        or []
    )

    # Phase 12: prefer per-page collection rows; fall back to legacy JSON blob.
    try:
        from core.audit.page_collections import (
            aggregate_inventory_from_rows,
            aggregate_scenarios_from_rows,
            list_page_collections,
            page_collections_as_legacy_dict,
        )

        audit_id = getattr(audit, "id", None)
        session_id = getattr(audit, "audit_session_id", None)

        def _load_rows(db_session: Any) -> list:
            return list_page_collections(
                db_session,
                audit_id=int(audit_id) if audit_id else None,
                audit_session_id=str(session_id) if session_id else None,
            )

        if session is not None:
            rows = _load_rows(session)
        else:
            from database import get_db_session

            with get_db_session() as owned_session:
                rows = _load_rows(owned_session)

        if rows:
            if not scenarios:
                scenarios = aggregate_scenarios_from_rows(rows)
            if not discovered:
                discovered = aggregate_inventory_from_rows(rows)
            # Expose legacy-shaped view for callers that still read page_collections.
            if not technical.get("page_collections"):
                technical["page_collections"] = page_collections_as_legacy_dict(rows)
    except Exception as exc:
        logger.warning("page collection read fallback skipped: %s", exc)

    if not scenarios:
        collections = technical.get("page_collections") or {}
        if isinstance(collections, dict):
            for entry in collections.values():
                if isinstance(entry, dict):
                    scenarios.extend(list(entry.get("scenarios") or []))
    if not discovered and isinstance(technical.get("page_collections"), dict):
        for entry in (technical.get("page_collections") or {}).values():
            if isinstance(entry, dict):
                discovered.extend(list(entry.get("inventory") or []))
    journeys = list(technical.get("journeys") or [])
    return {
        "scenario_results": scenarios,
        "discovered_interactions": discovered,
        "journey_results": journeys,
        "requested_urls": list(technical.get("requested_urls") or []),
        "successful_urls": list(technical.get("successful_urls") or []),
        "failed_urls": list(technical.get("failed_urls") or []),
        "technical_details": technical,
        "evidence_summary": evidence,
        "project_id": getattr(audit, "project_id", None),
        "audit_session_id": getattr(audit, "audit_session_id", None),
        "overall_status": getattr(audit, "overall_status", None),
        "health_score": getattr(audit, "health_score", None),
    }


def merge_page_collection_into_audit_data(
    audit_data: Dict[str, Any],
    *,
    url: str,
    scenarios: Optional[List[Dict[str, Any]]] = None,
    inventory: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Append one durable page collection into the audit payload (idempotent merge)."""
    result = dict(audit_data or {})
    technical = dict(result.get("technical_details") or {})
    collections = dict(technical.get("page_collections") or {})
    collections[str(url)] = {
        "url": url,
        "scenarios": list(scenarios or []),
        "inventory": list(inventory or []),
    }
    technical["page_collections"] = collections

    all_scenarios: List[Dict[str, Any]] = []
    all_inventory: List[Dict[str, Any]] = []
    for entry in collections.values():
        if not isinstance(entry, dict):
            continue
        all_scenarios.extend(list(entry.get("scenarios") or []))
        all_inventory.extend(list(entry.get("inventory") or []))
    result["scenario_results"] = all_scenarios
    result["discovered_interactions"] = all_inventory
    technical["discovered_interactions"] = all_inventory
    successful = list(technical.get("successful_urls") or [])
    if url and url not in successful:
        successful.append(url)
    technical["successful_urls"] = successful
    requested = list(technical.get("requested_urls") or [])
    if url and url not in requested:
        requested.append(url)
    technical["requested_urls"] = requested
    result["technical_details"] = technical
    return result


def _load_audit_for_finish(
    session: Any,
    *,
    audit_id: int,
    audit_session_id: str,
) -> Any:
    from sqlmodel import select

    from models import AnalyticsPresenceAuditDB

    audit = session.get(AnalyticsPresenceAuditDB, audit_id)
    if audit is None:
        audit = session.exec(
            select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
            )
        ).first()
    return audit


def _prepare_finish_audit_data(
    audit: Any,
    audit_data: Optional[Mapping[str, Any]],
    *,
    session: Any = None,
) -> Dict[str, Any]:
    data = dict(audit_data or build_audit_data_from_row(audit, session=session))
    if not data.get("requested_urls"):
        technical = dict(getattr(audit, "technical_details", None) or {})
        data["requested_urls"] = list(technical.get("requested_urls") or [])
        data["successful_urls"] = list(technical.get("successful_urls") or [])
        data["failed_urls"] = list(technical.get("failed_urls") or [])
        data["technical_details"] = technical
        data["evidence_summary"] = dict(getattr(audit, "evidence_summary", None) or {})
        if not data.get("scenario_results"):
            data["scenario_results"] = _scenario_rows_as_dicts(
                getattr(audit, "scenario_results", None) or []
            )

    # Enrich URL lists from technical when durable pages only wrote page_collections.
    technical = dict(data.get("technical_details") or {})
    if technical.get("page_collections") and not data.get("successful_urls"):
        data["successful_urls"] = [
            str(k)
            for k, v in (technical.get("page_collections") or {}).items()
            if isinstance(v, dict)
        ]
    return data


async def finish_runtime_verification(
    *,
    audit_id: int,
    audit_session_id: str,
    scan_type: str,
    project_id: int,
    audit_data: Optional[Mapping[str, Any]] = None,
    run_ev: bool = True,
    emit_websocket: bool = True,
    frontier_empty: bool = True,
    inventory_truncated: Optional[bool] = None,
    discovery_max_pages: Optional[int] = None,
) -> Dict[str, Any]:
    """Run aggregator → EV → gate → persist; emit audit_completed once after gate.

    DB sessions are short-lived and never held across ExactValidation await.
    MySQL ``wait_timeout`` on some hosts is 60s; holding a pooled connection idle
    that long causes ``OperationalError`` on the subsequent commit and previously
    left audits terminal with zero ``analytics_presence_scenarios`` rows.
    """
    from sqlalchemy.orm.attributes import flag_modified

    from database import get_db_session

    # --- Phase A: load audit + page collections (no await while session open) ---
    with get_db_session() as session:
        audit = _load_audit_for_finish(
            session, audit_id=audit_id, audit_session_id=audit_session_id
        )
        if audit is None:
            return {"ok": False, "reason": "audit_not_found"}
        data = _prepare_finish_audit_data(audit, audit_data, session=session)
        resolved_audit_id = int(audit.id)
        prior_evidence = dict(getattr(audit, "evidence_summary", None) or {})
        prior_technical = dict(getattr(audit, "technical_details", None) or {})
        prior_recon = dict(prior_technical.get("inventory_reconciliation") or {})

    if inventory_truncated is None:
        inventory_truncated = bool(
            prior_evidence.get("inventory_truncated")
            or prior_technical.get("inventory_truncated")
            or prior_recon.get("inventory_truncated")
        )
    if discovery_max_pages is None:
        raw_cap = (
            prior_evidence.get("discovery_max_pages")
            or prior_technical.get("discovery_max_pages")
            or prior_recon.get("discovery_max_pages")
        )
        discovery_max_pages = int(raw_cap) if raw_cap is not None else None
    requested_page_target = (
        prior_evidence.get("requested_page_target")
        or prior_technical.get("requested_page_target")
        or prior_recon.get("requested_page_target")
    )
    deadline_exceeded = bool(
        prior_evidence.get("deadline_exceeded")
        or prior_technical.get("deadline_exceeded")
        or prior_recon.get("deadline_exceeded")
    )
    discovery_status = str(
        prior_evidence.get("discovery_status")
        or prior_technical.get("discovery_status")
        or prior_recon.get("discovery_status")
        or ("partial" if inventory_truncated or deadline_exceeded else "")
    ).strip().lower()

    ev_mapped = {
        "validation_status": "not_run",
        "exact_validation_run": False,
        "exact_validation_pass": None,
        "reason": "validation_skipped",
    }
    ev_raw: Dict[str, Any] = {}
    has_evidence = bool(data.get("scenario_results") or data.get("discovered_interactions"))

    # Phase 6: skip ExactValidation while mandatory work is non-terminal.
    from core.audit.aggregation.audit_aggregator import mandatory_work_is_non_terminal

    skip_ev_non_terminal = mandatory_work_is_non_terminal(
        discovered_interactions=data.get("discovered_interactions") or (),
        scenario_results=data.get("scenario_results") or (),
        journey_results=data.get("journey_results") or (),
    )
    if skip_ev_non_terminal:
        ev_mapped = {
            "validation_status": "not_run",
            "exact_validation_run": False,
            "exact_validation_pass": None,
            "reason": "mandatory_work_non_terminal",
        }
    elif run_ev and has_evidence and int(project_id or 0) > 0:
        try:
            from core.audit.aggregation.exact_validation_adapter import (
                run_exact_validation_from_runtime,
            )

            # --- Phase B: ExactValidation without a held DB connection ---
            ev_raw = await run_exact_validation_from_runtime(
                project_id=int(project_id),
                audit_data=data,
            )
            ev_mapped = map_engine_validation_to_contract(ev_raw)
        except Exception as exc:
            logger.warning(
                "ExactValidation failed for session=%s: %s",
                audit_session_id,
                exc,
            )
            ev_mapped = {
                "validation_status": "failed",
                "exact_validation_run": True,
                "exact_validation_pass": False,
                "reason": "validation_exception",
            }
            ev_raw = {"status": "failed", "hard_fail": True, "error": str(exc)[:300]}
    elif run_ev and not has_evidence:
        ev_mapped = {
            "validation_status": "not_run",
            "exact_validation_run": False,
            "exact_validation_pass": None,
            "reason": "no_runtime_evidence",
        }

    aggregated = aggregate_runtime_audit_result(
        data,
        scan_type=scan_type,
        validation_status=str(ev_mapped["validation_status"]),
        exact_validation_run=bool(ev_mapped["exact_validation_run"]),
        validation_summary={
            "exact_validation_pass": ev_mapped.get("exact_validation_pass"),
            "reason": ev_mapped.get("reason"),
            "engine": dict(ev_raw) if ev_raw else {},
        },
    )

    coverage = dict(
        (aggregated.get("evidence_summary") or {}).get("coverage_summary")
        or (aggregated.get("technical_details") or {}).get("coverage_summary")
        or {}
    )
    coverage["validation_status"] = ev_mapped["validation_status"]
    coverage["exact_validation_run"] = bool(ev_mapped["exact_validation_run"])
    coverage["exact_validation_pass"] = ev_mapped.get("exact_validation_pass")
    if scan_type == SCAN_TYPE_DEEP:
        coverage["frontier_empty"] = bool(frontier_empty)
        coverage["bfs_frontier_empty"] = bool(frontier_empty)
        coverage["inventory_truncated"] = bool(inventory_truncated or deadline_exceeded)
        coverage["deadline_exceeded"] = bool(deadline_exceeded)
        if discovery_status:
            coverage["discovery_status"] = discovery_status
        if discovery_max_pages is not None:
            coverage["discovery_max_pages"] = int(discovery_max_pages)
        if requested_page_target is not None:
            coverage["requested_page_target"] = int(requested_page_target)

    # Journeys completed convenience field (G-066).
    journeys = list(data.get("journey_results") or [])
    coverage["journeys_completed"] = sum(
        1
        for row in journeys
        if isinstance(row, dict)
        and str(row.get("state") or row.get("status") or "").lower() == "completed"
    )

    if scan_type == SCAN_TYPE_DEEP:
        gate = evaluate_deep_scan_gate(coverage)
    elif scan_type == SCAN_TYPE_PAGE:
        gate = evaluate_page_scan_gate(coverage)
    else:
        gate = {
            "status": "partial",
            "reason_code": "unsupported_scan_type",
            "user_message": "Unsupported scan type for verification gate.",
            "technical_details": {},
        }

    completeness_status = str(gate.get("status") or coverage.get("completeness_status") or "partial")
    coverage["completeness_status"] = completeness_status
    coverage["completeness_gate"] = {
        "reason_code": gate.get("reason_code"),
        "user_message": gate.get("user_message"),
        "technical_details": gate.get("technical_details") or {},
    }

    technical_out = dict(aggregated.get("technical_details") or {})
    technical_out["scan_type"] = scan_type
    technical_out["coverage_summary"] = coverage
    technical_out["validation_summary"] = dict(
        technical_out.get("validation_summary") or {}
    )
    technical_out["verification_spine"] = {
        "aggregator": True,
        "exact_validation": bool(ev_mapped["exact_validation_run"]),
        "gate_status": completeness_status,
        "gate_reason": gate.get("reason_code"),
    }

    evidence_out = dict(aggregated.get("evidence_summary") or {})
    evidence_out["scan_type"] = scan_type
    evidence_out["coverage_summary"] = coverage
    evidence_out["completeness_status"] = completeness_status
    evidence_out["validation_status"] = ev_mapped["validation_status"]
    evidence_out["exact_validation_run"] = bool(ev_mapped["exact_validation_run"])
    evidence_out["exact_validation_pass"] = ev_mapped.get("exact_validation_pass")
    if scan_type == SCAN_TYPE_DEEP:
        evidence_out["inventory_truncated"] = bool(inventory_truncated or deadline_exceeded)
        evidence_out["bfs_frontier_empty"] = bool(frontier_empty)
        evidence_out["deadline_exceeded"] = bool(deadline_exceeded)
        if discovery_status:
            evidence_out["discovery_status"] = discovery_status
        if discovery_max_pages is not None:
            evidence_out["discovery_max_pages"] = int(discovery_max_pages)
        if requested_page_target is not None:
            evidence_out["requested_page_target"] = int(requested_page_target)
        if bool(inventory_truncated or deadline_exceeded):
            evidence_out["deep_scan_disclaimer"] = (
                "Inventory capped — audited declared pages only, not the whole site."
            )
            technical_out["inventory_truncated"] = True
            technical_out["deadline_exceeded"] = bool(deadline_exceeded)
            if discovery_max_pages is not None:
                technical_out["discovery_max_pages"] = int(discovery_max_pages)
    from core.audit.coverage.stamp import apply_classic_page_count_fields

    declared_pages = int(coverage.get("urls_declared") or 0) or len(
        list(technical_out.get("requested_urls") or [])
    )
    apply_classic_page_count_fields(
        evidence_out,
        declared=declared_pages,
        checked=int(coverage.get("urls_checked") or coverage.get("urls_completed") or 0),
        failed=int(coverage.get("urls_failed") or 0),
    )
    # Clear both mirrors — sticky technical live_partial remaps FAIL→RUNNING in
    # build_weighted_audit_snapshot / dashboard polling after the scan finished.
    evidence_out.pop("live_partial", None)
    technical_out.pop("live_partial", None)

    for key in (
        "interaction_scope_mode",
        "interaction_scope_tier_keys",
        "interaction_scope_by_tier",
        "interaction_scope",
    ):
        if technical_out.get(key) is None and prior_technical.get(key) is not None:
            technical_out[key] = prior_technical[key]

    scenario_rows = list(data.get("scenario_results") or [])

    # --- Phase C: persist terminal fields + scenario rows on a fresh session ---
    with get_db_session() as session:
        audit = _load_audit_for_finish(
            session, audit_id=resolved_audit_id, audit_session_id=audit_session_id
        )
        if audit is None:
            return {"ok": False, "reason": "audit_not_found"}

        # Do NOT assign dicts to audit.scenario_results — that attribute is a SQLAlchemy
        # Relationship[AnalyticsPresenceScenarioDB]. Persist durable rows via
        # persist_finish_scenario_rows below; page_collections remain the EV source.
        audit.technical_details = technical_out
        flag_modified(audit, "technical_details")
        audit.evidence_summary = evidence_out
        flag_modified(audit, "evidence_summary")

        terminal = apply_terminal_audit_fields(
            audit,
            scenarios=scenario_rows,
            completeness_status=completeness_status,
        )
        # Re-apply after terminal helper may have merged category fields onto the row.
        if getattr(audit, "technical_details", None):
            flag_modified(audit, "technical_details")
        if getattr(audit, "evidence_summary", None):
            flag_modified(audit, "evidence_summary")

        if not terminal.get("skipped"):
            try:
                persist_finish_scenario_rows(
                    session,
                    audit_id=int(audit.id),
                    scenarios=scenario_rows,
                )
            except Exception as scenario_exc:
                logger.warning(
                    "Failed to persist finish scenario rows for %s: %s",
                    audit_session_id,
                    scenario_exc,
                )

        session.add(audit)
        session.commit()

        if not terminal.get("skipped"):
            after_terminal_persist(
                audit,
                status=str(terminal.get("overall_status") or ""),
                extra={
                    "completeness_status": completeness_status,
                    "validation_status": ev_mapped["validation_status"],
                },
            )

        payload = {
            "ok": True,
            "audit_session_id": audit_session_id,
            "audit_id": int(audit.id),
            "scan_type": scan_type,
            "completeness_status": completeness_status,
            "validation_status": ev_mapped["validation_status"],
            "exact_validation_run": bool(ev_mapped["exact_validation_run"]),
            "exact_validation_pass": ev_mapped.get("exact_validation_pass"),
            "overall_status": terminal.get("overall_status"),
            "health_score": terminal.get("health_score"),
            "gate": gate,
            "coverage_summary": coverage,
        }

    if emit_websocket:
        _emit_audit_completed_once(audit_session_id, payload)

    return payload


def run_finish_runtime_verification(**kwargs: Any) -> Dict[str, Any]:
    """Sync wrapper for Celery / sync service callers."""
    import asyncio

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        # Nested event loop (rare): schedule and wait via new loop in thread.
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(lambda: asyncio.run(finish_runtime_verification(**kwargs))).result()
    return asyncio.run(finish_runtime_verification(**kwargs))


def _emit_audit_completed_once(audit_session_id: str, payload: Mapping[str, Any]) -> None:
    """Emit a single audit_completed WebSocket/progress event after the gate."""
    message = {
        "type": "audit_completed",
        "payload": {
            "audit_session_id": audit_session_id,
            "completeness_status": payload.get("completeness_status"),
            "validation_status": payload.get("validation_status"),
            "exact_validation_run": payload.get("exact_validation_run"),
            "exact_validation_pass": payload.get("exact_validation_pass"),
            "coverage_summary": payload.get("coverage_summary") or {},
            "gate": payload.get("gate") or {},
            "phase": "runtime_verification",
        },
    }
    try:
        from core.realtime.websocket_manager import websocket_manager

        websocket_manager.notify_broadcast(audit_session_id, message)
    except Exception as exc:
        logger.debug("WebSocket audit_completed emit skipped: %s", exc)
    try:
        from core.realtime.audit_progress_bridge import publish_progress_event

        publish_progress_event(
            audit_session_id,
            {
                "event": "audit_completed",
                "type": "audit_completed",
                "payload": message["payload"],
            },
        )
    except Exception as exc:
        logger.debug("Progress bridge audit_completed emit skipped: %s", exc)
