"""Load the raw rows the operations dashboard projector needs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import func, or_
from sqlmodel import Session, desc, select

from core.configuration.catalog import STATUS_CONNECTED
from core.interaction_management.defaults import TIER_1_INTERACTION_KEYS
from core.ops_dashboard.assembler import SCAN_RUNNING_STATUSES, _as_dict, _as_utc
from db.query import app_integration_queries as integration_q
from models import (
    AnalyticsPresenceAuditDB,
    AnalyticsPresenceScenarioDB,
    AuditScheduleDB,
    DeployRequestDB,
    ProjectDB,
)


def _aware(value: Optional[datetime]) -> datetime:
    return _as_utc(value) or datetime.now(timezone.utc)


def _audit_dict(audit: AnalyticsPresenceAuditDB) -> Dict[str, Any]:
    return {
        "id": audit.id,
        "project_id": audit.project_id,
        "session_id": audit.audit_session_id,
        "url": audit.url,
        "overall_status": audit.overall_status,
        "health_score": audit.health_score,
        "total_scenarios": audit.total_scenarios,
        "passed_scenarios": audit.passed_scenarios,
        "failed_scenarios": audit.failed_scenarios,
        "warning_scenarios": audit.warning_scenarios,
        "created_date": audit.created_date,
        "evidence_summary": _as_dict(audit.evidence_summary),
        "technical_details": _as_dict(audit.technical_details),
        "performance_metrics": _as_dict(audit.performance_metrics),
    }


def _site_dict(project: ProjectDB) -> Dict[str, Any]:
    return {
        "id": project.id,
        "name": project.project_name or project.title,
        "title": project.title,
        "created_at": project.created_date,
        "detected_tools": project.project_detected_tools,
        "analytics_tool": project.project_analytics_tool,
        "domain": project.project_domain_url,
    }


def _schedule_dict(row: AuditScheduleDB) -> Dict[str, Any]:
    return {
        "id": row.id,
        "project_id": row.project_id,
        "scan_type": row.scan_type,
        "audit_depth": row.audit_depth,
        "schedule_type": row.schedule_type,
        "interval_days": row.interval_days,
        "next_run_at": row.next_run_at,
        "last_run_at": row.last_run_at,
        "last_status": row.last_status,
        "is_active": bool(row.is_active),
    }


def _payload_summary(payload: Any) -> Dict[str, Any]:
    data = _as_dict(payload)
    row_keys = data.get("row_keys") or data.get("scenario_ids") or []
    if not isinstance(row_keys, list):
        row_keys = []
    categories = data.get("categories") or []
    if not isinstance(categories, list):
        categories = []
    return {
        "row_count": len(row_keys) or int(data.get("row_count") or 0),
        "row_keys": row_keys,
        "categories": categories,
        "heal_url": data.get("heal_url") or data.get("url"),
    }


def _request_dict(row: DeployRequestDB, project_title: str = "") -> Dict[str, Any]:
    return {
        "id": row.id,
        "project_id": row.project_id,
        "status": row.status,
        "action": row.action,
        "deployment_type": row.deployment_type,
        "payload": _as_dict(row.payload),
        "payload_summary": _payload_summary(row.payload),
        "run_status": row.run_status,
        "run_completed_at": row.run_completed_at,
        "updated_at": row.updated_at,
        "created_at": row.created_at,
        "requested_by_email": row.requested_by_email,
        "requested_by_role": row.requested_by_role,
        "project_title": project_title,
    }


def list_active_sites(db: Session, *, owner: Optional[str] = None) -> List[Dict[str, Any]]:
    statement = select(ProjectDB).where(ProjectDB.is_active == True)  # noqa: E712
    if owner:
        statement = statement.where(ProjectDB.owner == owner)
    statement = statement.order_by(desc(ProjectDB.created_date))
    return [_site_dict(row) for row in db.exec(statement).all()]


def _latest_audit_ids(db: Session, project_ids: Sequence[int]) -> List[int]:
    if not project_ids:
        return []
    statement = (
        select(
            AnalyticsPresenceAuditDB.project_id,
            func.max(AnalyticsPresenceAuditDB.id),
        )
        .where(AnalyticsPresenceAuditDB.project_id.in_(list(project_ids)))
        .group_by(AnalyticsPresenceAuditDB.project_id)
    )
    return [int(audit_id) for _, audit_id in db.exec(statement).all() if audit_id]


def list_audits_by_ids(db: Session, audit_ids: Sequence[int]) -> List[Dict[str, Any]]:
    if not audit_ids:
        return []
    statement = select(AnalyticsPresenceAuditDB).where(
        AnalyticsPresenceAuditDB.id.in_(list(audit_ids))
    )
    return [_audit_dict(row) for row in db.exec(statement).all()]


def list_audits_since(
    db: Session,
    *,
    project_ids: Sequence[int],
    since: datetime,
    until: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    if not project_ids:
        return []
    statement = select(AnalyticsPresenceAuditDB).where(
        AnalyticsPresenceAuditDB.project_id.in_(list(project_ids)),
        AnalyticsPresenceAuditDB.created_date >= since,
    )
    if until is not None:
        statement = statement.where(AnalyticsPresenceAuditDB.created_date < until)
    return [_audit_dict(row) for row in db.exec(statement).all()]


def list_running_audits(db: Session, *, project_ids: Sequence[int]) -> List[Dict[str, Any]]:
    if not project_ids:
        return []
    rows = db.exec(
        select(AnalyticsPresenceAuditDB)
        .where(
            AnalyticsPresenceAuditDB.project_id.in_(list(project_ids)),
            func.upper(AnalyticsPresenceAuditDB.overall_status).in_(
                tuple(SCAN_RUNNING_STATUSES)
            ),
        )
        .order_by(desc(AnalyticsPresenceAuditDB.created_date))
        .limit(20)
    ).all()
    return [_audit_dict(row) for row in rows]


def list_tier1_scenarios(
    db: Session,
    *,
    audit_ids: Sequence[int],
) -> List[Dict[str, Any]]:
    if not audit_ids:
        return []
    statement = (
        select(
            AnalyticsPresenceScenarioDB,
            AnalyticsPresenceAuditDB.project_id,
        )
        .join(
            AnalyticsPresenceAuditDB,
            AnalyticsPresenceScenarioDB.audit_id == AnalyticsPresenceAuditDB.id,
        )
        .where(AnalyticsPresenceScenarioDB.audit_id.in_(list(audit_ids)))
    )
    rows: List[Dict[str, Any]] = []
    for scenario, project_id in db.exec(statement).all():
        key = str(scenario.interaction_filter_key or "").strip()
        rows.append(
            {
                "project_id": project_id,
                "status": scenario.status,
                "filter_key": key,
                "title": scenario.scenario_title,
                "is_tier1": key in TIER_1_INTERACTION_KEYS,
            }
        )
    tier1 = [row for row in rows if row["is_tier1"]]
    return tier1 or rows


def list_active_schedules(db: Session, *, project_ids: Sequence[int]) -> List[Dict[str, Any]]:
    if not project_ids:
        return []
    statement = select(AuditScheduleDB).where(
        AuditScheduleDB.project_id.in_(list(project_ids)),
        AuditScheduleDB.is_active == True,  # noqa: E712
    )
    return [_schedule_dict(row) for row in db.exec(statement).all()]


def list_recent_deploy_requests(
    db: Session,
    *,
    project_ids: Sequence[int],
    since: datetime,
) -> List[Dict[str, Any]]:
    if not project_ids:
        return []
    statement = select(DeployRequestDB).where(
        DeployRequestDB.project_id.in_(list(project_ids)),
        or_(
            DeployRequestDB.status == "pending",
            DeployRequestDB.run_completed_at >= since,
            DeployRequestDB.updated_at >= since,
        ),
    )
    out: List[Dict[str, Any]] = []
    for row in db.exec(statement).all():
        status = str(row.status or "").strip().lower()
        completed = _as_utc(row.run_completed_at or row.updated_at)
        keep_pending = status == "pending"
        keep_recent = completed is not None and completed >= _aware(since)
        if not keep_pending and not keep_recent:
            continue
        out.append(_request_dict(row, titles.get(int(row.project_id or 0), "")))
    return out


def load_platform_connections(db: Session) -> Dict[str, Any]:
    platforms: Dict[str, Any] = {}
    for key in ("gtm", "adobe_launch", "adobe_experience_platform"):
        row = integration_q.get_connection(db, key)
        connected = bool(row and str(row.status or "").lower() == STATUS_CONNECTED)
        platforms[key] = {
            "integration": key,
            "connected": connected,
            "status": (row.status if row else "disconnected"),
            "last_synced_at": getattr(row, "last_synced_at", None) if row else None,
        }
    return {"platforms": platforms}


def load_ops_dashboard_inputs(
    db: Session,
    *,
    owner: Optional[str],
    now: datetime,
    window_days: int,
) -> Dict[str, Any]:
    current = _aware(now)
    window_start = current - timedelta(days=window_days)
    previous_start = current - timedelta(days=window_days * 2)

    sites = list_active_sites(db, owner=owner)
    project_ids = [int(site["id"]) for site in sites if site.get("id") is not None]
    latest_ids = _latest_audit_ids(db, project_ids)
    latest_audits = list_audits_by_ids(db, latest_ids)
    title_by_id = {int(site["id"]): str(site.get("name") or "") for site in sites}

    requests = list_recent_deploy_requests(db, project_ids=project_ids, since=window_start)
    for row in requests:
        row["project_title"] = title_by_id.get(int(row.get("project_id") or 0), "")

    return {
        "sites": sites,
        "latest_audits": latest_audits,
        "window_audits": list_audits_since(
            db, project_ids=project_ids, since=window_start
        ),
        "previous_audits": list_audits_since(
            db,
            project_ids=project_ids,
            since=previous_start,
            until=window_start,
        ),
        "running_audits": list_running_audits(db, project_ids=project_ids),
        "scenario_rows": list_tier1_scenarios(db, audit_ids=latest_ids),
        "schedules": list_active_schedules(db, project_ids=project_ids),
        "deploy_requests": requests,
        "connections": load_platform_connections(db),
    }
