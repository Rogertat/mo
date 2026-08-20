from fastapi import APIRouter, Depends, HTTPException, Query, Request, Body
from fastapi.responses import Response
from sqlmodel import Session, select, desc, delete, SQLModel
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Dict, Any, Union, Tuple
from sqlalchemy import func, text, union_all
from sqlalchemy.orm import load_only
from db.engine import get_db, get_db_readonly, engine
import asyncio
import sys
import os
import platform
from models import (
    ProjectDB, GoalDB, KpiCategoryDB, KpiDB, TypeDB, 
    MetricDB, DimensionDB, EvarDB, PropertyDB, EventDB, 
    UserDB, ActivityLogDB, IntegrationSettingDB, KpiStructuredDetailsDB, Industry, AutotagConfigureDB, ProjectCompleteDetailsDB, 
    AuditDB, AuditLogDB, AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB, AutotagDB, AuditSessionLogDB, AuditScheduleDB,
    utc_now
)
from models.project_schemas import ProjectCreate, ProjectUpdate
from models.industry_schemas import Platform, Environment, AnalyticsTool, IndustryResponse, IndustryCreateRequest
from models.user_schemas import (
    User, UserCreate, UserLogin, UserUpdate, UserStatusUpdate, BulkDeleteUsersRequest, TokenResponse,
)
from models.event_schemas import EventCreate, EventUpdate
from models.mapping_schemas import CategoryCreate, CategoryUpdate
from models.audit_schemas import (
    AuditCreate, AuditUpdate, AuditLogCreate, AuditLogUpdate,
    AuditScheduleCreate, AuditScheduleUpdate,
)
from models.analytics_presence_schemas import (
    AnalyticsPresenceAudit, AnalyticsPresenceScenario, AnalyticsPresenceAuditRequest, AnalyticsPresenceAuditResponse, AnalyticsPresenceAuditSummary,
    PlatformAuditSlot, MultiPlatformAuditResponse, AuditGroupLookupResponse,
    DetectLaunchersRequest, DetectLaunchersResponse,
)
from middleware.auth import create_user, authenticate_user, get_password_hash, verify_password
from middleware.jwt_auth import create_access_token, get_current_user
from core.governance.activity_log import log_activity
from core.governance.deploy_authz import (
    assert_project_read_access,
    assert_viewer_url_allowed,
    deny_viewer_write,
    require_admin,
    require_audit_operator,
)
from core.audit.orchestrator import AuditOrchestrator
from core.audit.audit_thread_runner import run_audit_in_thread
from core.audit.scan_types import (
    resolve_scan_type,
    SCAN_TYPE_DEEP,
    SCAN_TYPE_PAGE,
    SCAN_TYPE_TAG,
)
from core.audit.diagnosis_capabilities import get_diagnosis_capabilities
from core.audit.page_collections import load_discovered_interactions_for_audit
from core.audit.scan_router import ScanRouter
from core.contract.goals import get_goals_manager
from core.interaction.discovery.discovery_engine import summarize_discoveries
from core.audit.manual_presence_run import (
    insert_running_presence_audit,
    log_api_scan_received,
    validate_manual_run,
)
from core.audit.schedule_lifecycle import (
    audit_looks_like_engine_crash as _audit_looks_like_engine_crash,
    normalize_schedule_audit_status as _normalize_schedule_audit_status,
    resolve_presence_run_link,
    writeback_schedule_terminal_status,
)
from core.jobs.audit_task_config import durable_orchestration_enabled
from core.jobs.audit_enqueue_contract import (
    build_audit_trace_context,
    enqueue_or_persist_failure,
    log_audit_trace,
)
from core.jobs.enqueue_scan import TRIGGER_MANUAL, TRIGGER_RUN_NOW
from core.celery_audit_consumer import handle, handle_multiple_urls
import json
import traceback
import logging
import uuid
from core.browser.web_proxy_settings import WEB_PROXY_SETTING_KEY
from core.constants.discovery import DEFAULT_DISCOVERY_MODE
import re
import random
import smtplib
import ssl
from email.message import EmailMessage

from env_defaults import env_smtp_settings

logger = logging.getLogger(__name__)

_signup_otp_store: Dict[str, Dict[str, Any]] = {}
_login_otp_store: Dict[str, Dict[str, Any]] = {}
_must_change_password_users: Dict[int, bool] = {}

from core.constants.messages import (
    DATE_FORMAT,
    DOMAIN_REGEX,
    EMAIL_REGEX,
    EVENT_NOT_FOUND,
    GOAL_NOT_FOUND,
    KPI_CATEGORY_NOT_FOUND,
    KPI_NOT_FOUND,
    PROJECT_NOT_FOUND,
)
from core.governance.project import (
    format_project_dict,
    update_project_fields,
)


STATUS_YET_TO_START = "Yet to start"
STATUS_IN_PROGRESS = "In Progress"
STATUS_IN_PROGRESS_UPPER = "IN PROGRESS"
MSG_VALID_EMAIL_IS_REQUIRED = "Valid email is required"
MSG_USER_NOT_FOUND = "User not found"
MSG_USER_IS_INACTIVE = "User is inactive"
MSG_SIGNUP_REQUEST_ADMIN_FLOW_HAS_BEEN_DECOMMISSIONED = "Signup request admin flow has been decommissioned"
MSG_EMAIL_ALREADY_REGISTERED = "Email already registered"
MSG_AUDIT_NOT_FOUND = "Audit not found"
MSG_PROJECT_NOT_FOUND = "Project not found"
MSG_AUDIT_LOG_NOT_FOUND = "Audit log not found"

def _purge_deploy_requests_for_project(db: Session, project_id: int) -> None:
    """Remove deploy approval rows before deleting autotag_configure (FK deploy_requests.config_id)."""
    # FK is on config_id -> autotag_configure.id; join covers mismatched deploy_requests.project_id.
    db.execute(
        text(
            """
            DELETE dr FROM deploy_requests dr
            INNER JOIN autotag_configure ac ON dr.config_id = ac.id
            WHERE ac.project_id = :project_id
            """
        ),
        {"project_id": project_id},
    )
    db.execute(
        text("DELETE FROM deploy_requests WHERE project_id = :project_id"),
        {"project_id": project_id},
    )
    db.flush()


def _purge_heal_rollback_history_for_project(db: Session, project_id: int) -> None:
    """Remove project-scoped heal/rollback history before deleting the project."""
    try:
        db.execute(
            text("DELETE FROM project_heal_rollback_history WHERE project_id = :project_id"),
            {"project_id": project_id},
        )
        db.flush()
    except Exception:
        logger.warning(
            "Heal/rollback history purge skipped for project_id=%s (table may not exist yet)",
            project_id,
            exc_info=True,
        )


_RUNNING_PRESENCE_AUDIT_STATUSES = (
    "RUNNING",
    "IN_PROGRESS",
    STATUS_IN_PROGRESS_UPPER,
    "QUEUED",
    "STARTED",
    "PENDING",
)


def _cancel_running_presence_audits_for_project(db: Session, project_id: int) -> int:
    """Signal in-flight diagnosis runs to stop before project audit rows are removed.

    Must run before hard-deleting AnalyticsPresenceAuditDB rows: the orchestrator
    honors the in-memory cancel flag (and briefly a CANCELLED status). Deleting
    without cancelling leaves Playwright work running with no durable stop signal.
    """
    running_audits = db.exec(
        select(AnalyticsPresenceAuditDB).where(
            AnalyticsPresenceAuditDB.project_id == project_id,
            AnalyticsPresenceAuditDB.overall_status.in_(_RUNNING_PRESENCE_AUDIT_STATUSES),
        )
    ).all()
    cancelled = 0
    for audit in running_audits:
        session_id = getattr(audit, "audit_session_id", None)
        if session_id:
            try:
                AuditOrchestrator.cancel_audit(session_id)
            except Exception as exc:
                logger.warning(
                    "Failed to signal cancellation for audit_session_id=%s while deleting project_id=%s: %s",
                    session_id,
                    project_id,
                    exc,
                )
        audit.overall_status = "CANCELLED"
        audit.recommendations = ["Audit was cancelled because the project was deleted"]
        db.add(audit)
        cancelled += 1
    if cancelled:
        db.flush()
    return cancelled

DISALLOWED_FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoomail.com",
    "yahoo.com",
    "ymail.com",
    "outlook.com",
    "hotmail.com",
    "live.com",
    "protonmail.com",
    "gmx.com",
    "zohomail.com",
}


def _is_admin(user: Optional[UserDB]) -> bool:
    return str(getattr(user, "role", "")).strip().lower() == "admin"


def _is_editor(user: Optional[UserDB]) -> bool:
    return str(getattr(user, "role", "")).strip().lower() == "editor"


def _is_viewer(user: Optional[UserDB]) -> bool:
    return str(getattr(user, "role", "")).strip().lower() == "viewer"


def _is_domain_restricted(user: Optional[UserDB]) -> bool:
    """Demo/viewer accounts are locked to their signup domain; editors are not."""
    return _is_viewer(user)


def _is_allowed_organization_email(email: str) -> bool:
    normalized_email = str(email or "").strip().lower()
    if "@" not in normalized_email:
        return False
    domain = normalized_email.rsplit("@", 1)[1]
    if not domain:
        return False
    for blocked_domain in DISALLOWED_FREE_EMAIL_DOMAINS:
        if domain == blocked_domain or domain.endswith(f".{blocked_domain}"):
            return False
    return True


def _generate_temp_password(length: int = 12) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789@#$"
    return "".join(random.choice(alphabet) for _ in range(length))


def _send_email(to_email: str, subject: str, body: str) -> None:
    cfg = env_smtp_settings()
    smtp_host = str(cfg["host"])
    smtp_port = int(cfg["port"])
    smtp_username = str(cfg["username"])
    smtp_password = str(cfg["password"])
    from_email = str(cfg["from_email"])
    from_name = str(cfg["from_name"])

    if not smtp_host or not smtp_username or not smtp_password or not from_email:
        raise HTTPException(status_code=500, detail="SMTP is not configured")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{from_name} <{from_email}>"
    msg["To"] = to_email
    msg.set_content(body)

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL(smtp_host, smtp_port, context=context) as server:
        server.login(smtp_username, smtp_password)
        server.send_message(msg)


router = APIRouter()

# Best-effort schema check to avoid 500s in local dev when new tables were added.
_activity_schema_checked = False
_integration_schema_checked = False
_analytics_presence_index_checked = False
_audit_schedule_schema_checked = False
_signup_request_schema_checked = False
_user_domain_schema_checked = False

def _ensure_activity_schema(db: Session) -> None:
    global _activity_schema_checked
    if _activity_schema_checked:
        return
    try:
        from sqlalchemy import inspect
        insp = inspect(db.get_bind())
        tables = set(insp.get_table_names())
        if "activity_logs" not in tables:
            # Create missing tables (includes activity_logs).
            SQLModel.metadata.create_all(engine)
    except Exception as e:
        logger.warning(f"[activity] schema check failed: {e}")
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        _activity_schema_checked = True


def _ensure_integration_schema(db: Session, *, force: bool = False) -> None:
    global _integration_schema_checked
    if _integration_schema_checked and not force:
        return
    try:
        from sqlalchemy import inspect
        bind = db.get_bind()
        insp = inspect(bind)
        tables = set(insp.get_table_names())
        if "integration_settings" not in tables:
            SQLModel.metadata.create_all(engine)
        else:
            cols_info = insp.get_columns("integration_settings")
            cols = {c.get("name") for c in cols_info}
            if "proxy_entries" not in cols:
                db.exec(text("ALTER TABLE integration_settings ADD COLUMN proxy_entries TEXT NULL"))
                db.commit()
            else:
                # Fix old schema where proxy_entries might be VARCHAR(255), which is too small.
                proxy_col = next((c for c in cols_info if c.get("name") == "proxy_entries"), None)
                proxy_type = str(proxy_col.get("type", "")).lower() if proxy_col else ""
                dialect_name = str(getattr(bind.dialect, "name", "")).lower()
                if ("char" in proxy_type) and dialect_name.startswith("mysql"):
                    db.exec(text("ALTER TABLE integration_settings MODIFY COLUMN proxy_entries LONGTEXT NULL"))
                    db.commit()
            if "settings_json" not in cols:
                # Add a generic JSON column for future settings.
                dialect_name = str(getattr(bind.dialect, "name", "")).lower()
                if dialect_name.startswith("mysql"):
                    db.exec(text("ALTER TABLE integration_settings ADD COLUMN settings_json JSON NULL"))
                else:
                    # SQLite accepts arbitrary type names, but JSON isn't a real type.
                    # Use TEXT for portability; SQLAlchemy will map JSON <-> text where possible.
                    db.exec(text("ALTER TABLE integration_settings ADD COLUMN settings_json TEXT NULL"))
                db.commit()
    except Exception as e:
        logger.warning(f"[integration-settings] schema check failed: {e}")
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        _integration_schema_checked = True


def _ensure_audit_schedule_schema(db: Session, *, force: bool = False) -> None:
    """Best-effort schema check for audit controller schedules table."""
    global _audit_schedule_schema_checked
    if _audit_schedule_schema_checked and not force:
        return
    try:
        from sqlalchemy import inspect
        insp = inspect(db.get_bind())
        tables = set(insp.get_table_names())
        if "audit_schedules" not in tables:
            SQLModel.metadata.create_all(engine)
        else:
            cols = {c.get("name") for c in insp.get_columns("audit_schedules")}
            if "target_urls_json" not in cols:
                db.exec(text("ALTER TABLE audit_schedules ADD COLUMN target_urls_json JSON NULL"))
                db.commit()
            if "scan_type" not in cols:
                db.exec(text("ALTER TABLE audit_schedules ADD COLUMN scan_type VARCHAR(50) NULL"))
                db.commit()
            if "last_audit_session_id" not in cols:
                db.exec(
                    text("ALTER TABLE audit_schedules ADD COLUMN last_audit_session_id VARCHAR(100) NULL")
                )
                db.commit()
            if "interaction_scope" not in cols:
                db.exec(text("ALTER TABLE audit_schedules ADD COLUMN interaction_scope JSON NULL"))
                db.commit()
    except Exception as e:
        logger.warning(f"[audit-schedules] schema check failed: {e}")
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        _audit_schedule_schema_checked = True


_AUDIT_STATUS_CANCELLED = frozenset({"CANCELLED", "CANCELED"})
_AUDIT_STATUS_BUSINESS_DONE = frozenset(
    {
        "PASS",
        "WARN",
        "FAIL",
        "FAILED",
        "POOR",
        "EXCELLENT",
        "GOOD",
        "FAIR",
        "CRITICAL",
        "COMPLETED",
        "UNKNOWN",
    }
)


def apply_realtime_overall_status(
    real_time_status: Dict[str, Any], overall_status: Optional[str]
) -> str:
    """Map DB overall_status onto the pollable /status payload.

    Returns the normalized realtime ``status`` value applied.
    CANCELLED must not fall through to RUNNING — the UI polls for terminal.
    """
    status_value = str(overall_status or "").strip().upper()
    if status_value in _AUDIT_STATUS_CANCELLED:
        real_time_status["status"] = "CANCELLED"
        real_time_status["progress_percentage"] = 100
        real_time_status["current_activity"] = "Audit cancelled"
        return "CANCELLED"
    if status_value in _AUDIT_STATUS_BUSINESS_DONE:
        real_time_status["status"] = "COMPLETED"
        real_time_status["progress_percentage"] = 100
        real_time_status["current_activity"] = "Audit completed"
        return "COMPLETED"
    real_time_status["status"] = "RUNNING"
    return "RUNNING"


def _schedule_status_detail(status: str, audit: Any = None) -> Optional[str]:
    """Short UI-facing explanation for schedule status badges."""
    normalized = str(status or "").strip().lower()
    if normalized in {"failed", "error"}:
        if audit is not None:
            tech = getattr(audit, "technical_details", None) or {}
            if isinstance(tech, dict):
                bg = tech.get("background_failure")
                if isinstance(bg, dict) and bg.get("message"):
                    return f"Scheduler/engine crash: {str(bg.get('message'))[:120]}"
                if tech.get("stuck_recovered"):
                    return "Run stalled and was recovered as failed"
                if tech.get("cancelled_during_run"):
                    return "Run was cancelled before finishing"
        return "Scheduler/engine crash — no usable audit result"
    return None


_SCHEDULE_RUNNING_LIKE = frozenset({"triggered", "manual_triggered", "running"})


def _resolve_schedule_active_flag(
    include_inactive: bool,
    status: str,
) -> Optional[bool]:
    """Map list query params to ``is_active`` filter (None = no filter)."""
    status_filter = (status or "all").lower()
    if status_filter == "active":
        return True
    if status_filter == "inactive":
        return False
    if not include_inactive:
        return True
    return None


def _schedule_list_role(user: UserDB) -> str:
    if _is_admin(user):
        return "admin"
    if _is_viewer(user):
        return "viewer"
    return "editor"


def _schedule_owner_email_filter(current_user: UserDB) -> Optional[str]:
    """Editors are scoped to their email; admin/viewer see all schedules."""
    role = _schedule_list_role(current_user)
    if role in {"admin", "viewer"}:
        return None
    return str(getattr(current_user, "email", "") or "").strip().lower() or None


def _project_names_for_schedule_ids(
    db: Session,
    project_ids: List[int],
) -> Dict[int, str]:
    from db.query.project_queries import list_projects_by_ids

    names: Dict[int, str] = {}
    for project in list_projects_by_ids(db, project_ids):
        names[int(project.id)] = str(
            getattr(project, "title", None)
            or getattr(project, "project_name", None)
            or f"Project {project.id}"
        )
    return names


def _empty_schedule_status(status: str) -> Dict[str, Any]:
    return {
        "status": status,
        "detail": _schedule_status_detail(status, None),
        "total_scenarios": None,
        "failed_scenarios": None,
    }


def _audit_scenario_counts(audit: Any) -> Dict[str, Optional[int]]:
    if audit is None:
        return {"total_scenarios": None, "failed_scenarios": None}
    return {
        "total_scenarios": int(getattr(audit, "total_scenarios", 0) or 0),
        "failed_scenarios": int(getattr(audit, "failed_scenarios", 0) or 0),
    }


def _reconcile_schedule_statuses(
    db: Session,
    schedules: List[Any],
) -> Dict[int, Dict[str, Any]]:
    """Resolve in-flight schedules via batched session-id lookup (list-path).

    Only ``triggered`` / ``manual_triggered`` / ``running`` rows are reconciled.
    Terminal statuses trust stored ``last_status`` (no N+1 audit queries).

    Returns ``{schedule_id: {status, detail, total_scenarios, failed_scenarios}}``.
    """
    from db.query.audit_queries import list_audits_by_session_ids

    resolved: Dict[int, Dict[str, Any]] = {}
    candidates: List[Tuple[Any, str, str]] = []

    for schedule in schedules:
        current_status = str(
            getattr(schedule, "last_status", None) or "scheduled"
        ).strip().lower() or "scheduled"
        session_id = str(getattr(schedule, "last_audit_session_id", None) or "").strip()
        if current_status in _SCHEDULE_RUNNING_LIKE and session_id:
            candidates.append((schedule, current_status, session_id))
        else:
            resolved[int(schedule.id)] = _empty_schedule_status(current_status)

    audits_by_sid = list_audits_by_session_ids(
        db, [sid for _, _, sid in candidates]
    )
    schedules_updated = False

    for schedule, current_status, session_id in candidates:
        latest_audit = audits_by_sid.get(session_id)
        resolved_status = current_status
        if latest_audit is not None:
            normalized = _normalize_schedule_audit_status(
                latest_audit.overall_status,
                latest_audit,
            )
            if normalized:
                resolved_status = normalized
                if current_status != normalized:
                    schedule.last_status = normalized
                    schedule.updated_date = utc_now()
                    db.add(schedule)
                    schedules_updated = True

        entry = _empty_schedule_status(resolved_status)
        entry["detail"] = _schedule_status_detail(resolved_status, latest_audit)
        entry.update(_audit_scenario_counts(latest_audit))
        resolved[int(schedule.id)] = entry

    if schedules_updated:
        db.commit()

    if candidates:
        logger.info(
            "AUDIT_SCHEDULES_RECONCILE candidates=%s session_hits=%s updated=%s",
            len(candidates),
            sum(1 for _, _, sid in candidates if sid in audits_by_sid),
            int(schedules_updated),
        )
    return resolved


def _serialize_schedule_list_item(
    schedule: Any,
    *,
    resolved: Dict[int, Dict[str, Any]],
    project_name: Optional[str] = None,
) -> Dict[str, Any]:
    meta = resolved.get(int(schedule.id), {})
    row: Dict[str, Any] = {
        "id": schedule.id,
        "project_id": schedule.project_id,
        "target_url": schedule.target_url,
        "target_urls": schedule.target_urls_json or [],
        "audit_type": schedule.audit_type,
        "audit_depth": schedule.audit_depth,
        "scan_type": getattr(schedule, "scan_type", None),
        "interaction_scope": getattr(schedule, "interaction_scope", None) or [],
        "schedule_type": schedule.schedule_type,
        "run_at": schedule.run_at.isoformat() if schedule.run_at else None,
        "interval_days": schedule.interval_days,
        "next_run_at": schedule.next_run_at.isoformat() if schedule.next_run_at else None,
        "last_run_at": schedule.last_run_at.isoformat() if schedule.last_run_at else None,
        "last_status": meta.get("status") or schedule.last_status,
        "last_status_detail": meta.get("detail"),
        "last_total_scenarios": meta.get("total_scenarios"),
        "last_failed_scenarios": meta.get("failed_scenarios"),
        "last_audit_session_id": getattr(schedule, "last_audit_session_id", None),
        "is_active": schedule.is_active,
        "created_date": schedule.created_date.isoformat(),
        "updated_date": schedule.updated_date.isoformat() if schedule.updated_date else None,
    }
    if project_name is not None:
        row["project_name"] = project_name
    return row


_SCHEDULE_RUNNING_AUDIT_STATUSES = (
    "RUNNING",
    "IN_PROGRESS",
    STATUS_IN_PROGRESS_UPPER,
    "QUEUED",
    "STARTED",
    "PENDING",
)


def _cancel_running_audit_for_stopped_schedule(
    db: Session, schedule: AuditScheduleDB
) -> Optional[AnalyticsPresenceAuditDB]:
    """Cancel a linked RUNNING audit when soft-deactivating a schedule.

    Never deletes ``analytics_presence_audits`` rows — history is preserved.
    """
    running_audit = None
    running_set = {s.upper() for s in _SCHEDULE_RUNNING_AUDIT_STATUSES}

    linked_session_id = str(getattr(schedule, "last_audit_session_id", None) or "").strip()
    if linked_session_id:
        linked_audit = db.exec(
            select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id == linked_session_id
            )
        ).first()
        if linked_audit is not None:
            linked_status = str(linked_audit.overall_status or "").strip().upper()
            if linked_status in running_set:
                running_audit = linked_audit

    if running_audit is None:
        running_audit = db.exec(
            select(AnalyticsPresenceAuditDB)
            .where(
                AnalyticsPresenceAuditDB.project_id == schedule.project_id,
                AnalyticsPresenceAuditDB.url == schedule.target_url,
                AnalyticsPresenceAuditDB.overall_status.in_(_SCHEDULE_RUNNING_AUDIT_STATUSES),
            )
            .order_by(desc(AnalyticsPresenceAuditDB.created_date))
            .limit(1)
        ).first()

    # Fallback when URL normalization differs between schedule target and audit url.
    if running_audit is None:
        running_audit = db.exec(
            select(AnalyticsPresenceAuditDB)
            .where(
                AnalyticsPresenceAuditDB.project_id == schedule.project_id,
                AnalyticsPresenceAuditDB.overall_status.in_(_SCHEDULE_RUNNING_AUDIT_STATUSES),
            )
            .order_by(desc(AnalyticsPresenceAuditDB.created_date))
            .limit(1)
        ).first()

    if running_audit is None:
        return None

    try:
        AuditOrchestrator.cancel_audit(running_audit.audit_session_id)
    except Exception as exc:
        logger.warning(
            "Failed to signal cancellation for audit_session_id=%s while stopping schedule_id=%s: %s",
            running_audit.audit_session_id,
            schedule.id,
            exc,
        )
    running_audit.overall_status = "CANCELLED"
    running_audit.recommendations = ["Audit was cancelled by schedule stop action"]
    db.add(running_audit)
    return running_audit


def _schedule_snapshot_for_diff(schedule: AuditScheduleDB) -> Dict[str, Any]:
    from core.audit.schedule_crud import serialize_schedule_detail

    return serialize_schedule_detail(schedule)


def _ensure_signup_request_schema(db: Session, *, force: bool = False) -> None:
    global _signup_request_schema_checked
    if _signup_request_schema_checked and not force:
        return
    try:
        from sqlalchemy import inspect
        insp = inspect(db.get_bind())
        tables = set(insp.get_table_names())
        if "signup_requests" not in tables:
            SQLModel.metadata.create_all(engine)
    except Exception as e:
        logger.warning(f"[signup-requests] schema check failed: {e}")
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        _signup_request_schema_checked = True


def _ensure_user_domain_schema(db: Session, *, force: bool = False) -> None:
    global _user_domain_schema_checked
    if _user_domain_schema_checked and not force:
        return
    try:
        from sqlalchemy import inspect
        insp = inspect(db.get_bind())
        tables = set(insp.get_table_names())
        if "users" not in tables:
            SQLModel.metadata.create_all(engine)
        else:
            cols = {c.get("name") for c in insp.get_columns("users")}
            if "allowed_domain" not in cols:
                db.exec(text("ALTER TABLE users ADD COLUMN allowed_domain VARCHAR(255) NULL"))
                db.commit()
    except Exception as e:
        logger.warning(f"[users.allowed_domain] schema check failed: {e}")
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        _user_domain_schema_checked = True


def _normalize_domain_like_input(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    s = str(value).strip().lower()
    if not s:
        return None
    if s.startswith("http://"):
        s = s[7:]
    elif s.startswith("https://"):
        s = s[8:]
    if s.startswith("www."):
        s = s[4:]
    s = s.split("#")[0].split("?")[0].split("/")[0].strip()
    return s or None


def _ensure_analytics_presence_indexes(db: Session, *, force: bool = False) -> None:
    """
    Best-effort index check for dashboard audit listing performance.
    Prevents MySQL sort-buffer errors on large analytics_presence_audits tables.
    Also ensures Phase 12 ``audit_page_collections`` exists (additive).
    """
    global _analytics_presence_index_checked
    if _analytics_presence_index_checked and not force:
        return
    try:
        from core.audit.page_collections import ensure_audit_page_collections_table

        ensure_audit_page_collections_table(engine=db.get_bind())
    except Exception as ensure_err:
        logger.warning(
            "[analytics-presence] audit_page_collections ensure failed: %s",
            ensure_err,
        )
    try:
        from sqlalchemy import inspect

        bind = db.get_bind()
        insp = inspect(bind)
        tables = set(insp.get_table_names())
        if "analytics_presence_audits" not in tables:
            _analytics_presence_index_checked = True
            return

        indexes = insp.get_indexes("analytics_presence_audits") or []
        names = {idx.get("name") for idx in indexes}
        if "idx_apa_project_created_id" not in names:
            db.exec(
                text(
                    "CREATE INDEX idx_apa_project_created_id "
                    "ON analytics_presence_audits (project_id, created_date, id)"
                )
            )
            db.commit()
            logger.info("[analytics-presence] created index idx_apa_project_created_id")
    except Exception as e:
        # Never fail request flow for best-effort index creation.
        logger.warning(f"[analytics-presence] index check failed: {e}")
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        _analytics_presence_index_checked = True


def _scenario_rows_by_audit_id_for_scoped_audits(
    db: Session,
    audits: List[AnalyticsPresenceAuditDB],
) -> Dict[int, List[AnalyticsPresenceScenarioDB]]:
    """Batch-load scenario rows for audits that have a narrowed interaction scope."""
    from collections import defaultdict
    from core.audit.scoring import audit_interaction_scope

    scoped_audit_ids = [
        audit.id
        for audit in audits
        if audit.id is not None and audit_interaction_scope(audit)
    ]
    scenarios_by_audit_id: Dict[int, List[AnalyticsPresenceScenarioDB]] = defaultdict(list)
    if not scoped_audit_ids:
        return scenarios_by_audit_id

    scoped_rows = list(
        db.exec(
            select(AnalyticsPresenceScenarioDB).where(
                AnalyticsPresenceScenarioDB.audit_id.in_(scoped_audit_ids)
            )
        ).all()
    )
    for row in scoped_rows:
        if row.audit_id is not None:
            scenarios_by_audit_id[row.audit_id].append(row)
    return scenarios_by_audit_id


def _serialize_analytics_presence_audit_summary(
    audit: AnalyticsPresenceAuditDB,
    scenario_rows: Optional[List[Any]] = None,
) -> Dict[str, Any]:
    """Serialize audit list rows returned by dashboard and per-project endpoints."""
    from core.audit.scoring import audit_interaction_scope, build_weighted_audit_snapshot
    from core.platform.ids import ensure_platform_fields_on_technical_details

    created = audit.created_date
    interaction_scope = audit_interaction_scope(audit)

    if interaction_scope is not None and scenario_rows is not None:
        snapshot = build_weighted_audit_snapshot(audit, scenario_rows)
        return {
            "id": audit.id,
            "audit_session_id": audit.audit_session_id,
            "audit_group_id": audit.audit_group_id,
            "url": audit.url,
            "overall_status": snapshot["overall_status"],
            "health_score": snapshot["health_score"],
            "total_scenarios": snapshot["total_scenarios"],
            "passed_scenarios": snapshot["passed_scenarios"],
            "failed_scenarios": snapshot["failed_scenarios"],
            "warning_scenarios": snapshot["warning_scenarios"],
            "created_date": created.isoformat() if created else None,
            "recommendations": audit.recommendations or [],
            "technical_details": snapshot["technical_details"],
            "interaction_scope": interaction_scope,
        }

    return {
        "id": audit.id,
        "audit_session_id": audit.audit_session_id,
        "audit_group_id": audit.audit_group_id,
        "url": audit.url,
        "overall_status": audit.overall_status,
        "health_score": audit.health_score,
        "total_scenarios": audit.total_scenarios,
        "passed_scenarios": audit.passed_scenarios,
        "failed_scenarios": audit.failed_scenarios,
        "warning_scenarios": audit.warning_scenarios,
        "created_date": created.isoformat() if created else None,
        "recommendations": audit.recommendations or [],
        "technical_details": ensure_platform_fields_on_technical_details(
            audit.technical_details or {}
        ),
        "interaction_scope": interaction_scope,
    }


def _analytics_presence_audit_list_options():
    """Load list-view columns only; evidence_summary is excluded (large JSON blob)."""
    return load_only(
        AnalyticsPresenceAuditDB.id,
        AnalyticsPresenceAuditDB.project_id,
        AnalyticsPresenceAuditDB.audit_session_id,
        AnalyticsPresenceAuditDB.audit_group_id,
        AnalyticsPresenceAuditDB.url,
        AnalyticsPresenceAuditDB.overall_status,
        AnalyticsPresenceAuditDB.health_score,
        AnalyticsPresenceAuditDB.total_scenarios,
        AnalyticsPresenceAuditDB.passed_scenarios,
        AnalyticsPresenceAuditDB.failed_scenarios,
        AnalyticsPresenceAuditDB.warning_scenarios,
        AnalyticsPresenceAuditDB.created_date,
        AnalyticsPresenceAuditDB.recommendations,
        AnalyticsPresenceAuditDB.technical_details,
    )


def _analytics_presence_audit_meta_options():
    """Minimal columns for dashboard filter/summary/sort — skips large JSON blobs."""
    return load_only(
        AnalyticsPresenceAuditDB.id,
        AnalyticsPresenceAuditDB.project_id,
        AnalyticsPresenceAuditDB.audit_session_id,
        AnalyticsPresenceAuditDB.overall_status,
        AnalyticsPresenceAuditDB.health_score,
        AnalyticsPresenceAuditDB.created_date,
    )


def _analytics_presence_audit_list_statement(
    project_id: int,
    *,
    limit: int,
    offset: int = 0,
    meta_only: bool = False,
):
    statement = (
        select(AnalyticsPresenceAuditDB)
        .options(
            _analytics_presence_audit_meta_options()
            if meta_only
            else _analytics_presence_audit_list_options()
        )
        .where(AnalyticsPresenceAuditDB.project_id == project_id)
        .order_by(
            desc(AnalyticsPresenceAuditDB.created_date),
            desc(AnalyticsPresenceAuditDB.id),
        )
        .limit(limit)
    )
    if offset > 0:
        statement = statement.offset(offset)
    return statement


# Dashboard audit fetch: UNION ALL chunks use per-project LIMIT (index-friendly) without
# MySQL window-function sort-buffer blowups on large analytics_presence_audits tables.
_DASHBOARD_AUDIT_UNION_CHUNK_SIZE = 15


def _fetch_analytics_presence_audits_for_projects(
    db: Session,
    project_ids: List[int],
    per_project_limit: int,
    *,
    meta_only: bool = False,
) -> Dict[int, List[AnalyticsPresenceAuditDB]]:
    if not project_ids or per_project_limit <= 0:
        return {}

    _ensure_analytics_presence_indexes(db)
    unique_ids = list(dict.fromkeys(project_ids))
    if not unique_ids:
        return {}

    audits_by_project: Dict[int, List[AnalyticsPresenceAuditDB]] = {}

    def _rows_for_project_ids(project_id_batch: List[int]) -> List[AnalyticsPresenceAuditDB]:
        if not project_id_batch:
            return []
        statements = [
            _analytics_presence_audit_list_statement(
                project_id, limit=per_project_limit, meta_only=meta_only
            )
            for project_id in project_id_batch
        ]
        if len(statements) == 1:
            combined = statements[0]
        else:
            combined = union_all(*statements)
        return list(db.exec(combined).all())

    try:
        chunk_size = _DASHBOARD_AUDIT_UNION_CHUNK_SIZE
        for start in range(0, len(unique_ids), chunk_size):
            batch = unique_ids[start : start + chunk_size]
            for row in _rows_for_project_ids(batch):
                audits_by_project.setdefault(row.project_id, []).append(row)
        return audits_by_project
    except Exception as union_err:
        # Fallback: indexed per-project LIMIT queries (safe on MySQL sort buffer).
        logger.warning(
            "[analytics-presence] dashboard union fetch failed, falling back per-project: %s",
            union_err,
        )
        audits_by_project = {}
        for project_id in unique_ids:
            rows = db.exec(
                _analytics_presence_audit_list_statement(
                    project_id, limit=per_project_limit, meta_only=meta_only
                )
            ).all()
            if rows:
                audits_by_project[project_id] = list(rows)
        return audits_by_project


# -----------------------------------------------------------------------------
# Activity logging (global)
# -----------------------------------------------------------------------------

# Sample data for metadata (unchanged)
SAMPLE_METADATA = {
    "industries": [
        {"id": 1, "name": "Banking"},
        {"id": 2, "name": "Retail"},
        {"id": 3, "name": "Travel"},
        {"id": 4, "name": "Healthcare"},
        {"id": 5, "name": "Aviation"},
        {"id": 6, "name": "Technology"},
        {"id": 7, "name": "Other"}
    ],
    "platforms": [
        {"id": 1, "name": "iOS"},
        {"id": 2, "name": "Android"},
        {"id": 3, "name": "Web"}
    ],
    "environments": [
        {"id": 1, "name": "Dev"},
        {"id": 2, "name": "QA"},
        {"id": 3, "name": "Prod"}
    ],
    "analytics_tools": [
        {"id": 1, "name": "Adobe Analytics"},
        {"id": 2, "name": "Adobe Launch"},
        {"id": 3, "name": "Adobe DTM"},
        {"id": 4, "name": "AEP"},
        {"id": 5, "name": "Other"}
    ]
}

# Sample data for entity tables (unchanged)
SAMPLE_ENTITY_DATA = {
    "goals": [
        "Boost customer signups",
        "Increase form submissions",
        "Enhance lead conversions",
        "Improve application rates",
        "Drive user engagement",
        "Maximize lead quality",
        "Reduce form abandonment",
        "Accelerate onboarding",
        "Increase checkout completions",
        "Capture high-intent traffic"
    ],
    "kpi_categories": [
        "Conversion",
        "Acquisition",
        "Engagement",
        "Retention",
        "Performance",
        "Quality",
        "Funnel Progression",
        "Lead Management",
        "User Behavior",
        "Form Efficiency"
    ],
    "kpis": [
        "Form Completion Rate",
        "Lead Conversion Rate",
        "Click-through Rate",
        "Signup Rate",
        "Abandonment Rate",
        "Return Visitor Rate",
        "Time to Complete",
        "Field Drop-off Rate",
        "Page Interaction Rate",
        "Checkout Completion Rate"
    ],
    "type": [
        "metrics",
        "dimension"
    ],
    "metrics": [
        "Form Started",
        "Form Submitted",
        "Page View",
        "Click",
        "Field Focus",
        "Field Blur",
        "Validation Error",
        "Form Success",
        "Form Error",
        "Session Start"
    ],
    "dimension": [
        "eVar",
        "property"
    ],
    "eVar": [
        "eVar41",
        "eVar42",
        "eVar43",
        "eVar44",
        "eVar45",
        "eVar46",
        "eVar47",
        "eVar48",
        "eVar49",
        "eVar50"
    ],
    "property": [
        "Form Type",
        "Source",
        "Page Name",
        "Error Type",
        "Campaign",
        "Device Type",
        "Field Name",
        "User Type",
        "Segment",
        "Browser"
    ]
}

# Helper functions to reduce cognitive complexity
def init_projects(db: Session):
    """Initialize sample projects"""
    statement = select(ProjectDB)
    projects_exist = db.exec(statement).first()
    
    if not projects_exist:
        sample_projects = [
            ProjectDB(
                title='Aircraft Traffic Analytics',
                owner='Ganesh',
                created_date=datetime(2025, 5, 12),
                xdr_status=40,
                tagxpert_status=40,
                validate_status=0,
                project_type='analytics',
                project_name='Aircraft Traffic Analytics'
            ),
            ProjectDB(
                title='Retail Heatmap Tracker',
                owner='Ganesh',
                created_date=datetime(2025, 5, 10),
                xdr_status=40,
                tagxpert_status=40,
                validate_status=0,
                project_type='tracker',
                project_name='Retail Heatmap Tracker'
            ),
            ProjectDB(
                title='Banking App Optimization',
                owner='Ganesh',
                created_date=datetime(2025, 5, 11),
                xdr_status=60,
                tagxpert_status=60,
                validate_status=0,
                project_type='optimization',
                project_name='Banking App Optimization'
            ),
            ProjectDB(
                title='Travel Deals Dashboard',
                owner='Ganesh',
                created_date=datetime(2025, 5, 12),
                xdr_status=40,
                tagxpert_status=40,
                validate_status=0,
                project_type='dashboard',
                project_name='Travel Deals Dashboard'
            ),
            ProjectDB(
                title='Healthcare Patient Portal',
                owner='Ganesh',
                created_date=datetime(2025, 5, 9),
                xdr_status=40,
                tagxpert_status=40,
                validate_status=0,
                project_type='portal',
                project_name='Healthcare Patient Portal'
            ),
            ProjectDB(
                title='University Admissions Tracker',
                owner='Ganesh',
                created_date=datetime(2025, 5, 8),
                xdr_status=60,
                tagxpert_status=60,
                validate_status=0,
                project_type='tracker',
                project_name='University Admissions Tracker'
            )
        ]
        
        for project in sample_projects:
            db.add(project)
        db.commit()

def init_industries(db: Session):
    """Initialize sample industries"""
    statement = select(Industry)
    industries_exist = db.exec(statement).first()
    if not industries_exist:
        sample_industries = [
            "Banking",
            "Retail", 
            "Travel",
            "Healthcare",
            "Aviation",
            "Technology",
            "Other"
        ]
        
        for industry_name in sample_industries:
            industry = Industry(name=industry_name, is_active=True)
            db.add(industry)
        db.commit()

def init_entity_table(db: Session, model_class, data_key: str):
    """Generic helper to initialize entity tables"""
    statement = select(model_class)
    entities_exist = db.exec(statement).first()
    if not entities_exist:
        entities = [model_class(name=item) for item in SAMPLE_ENTITY_DATA[data_key]]
        for entity in entities:
            db.add(entity)
        db.commit()

def init_admin_user(db: Session):
    """
    Ensure a default admin user exists for local/dev usage.

    This is intentionally idempotent:
    - If the configured email already exists, do nothing.
    - Otherwise, create it.
    """
    admin_email = os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com")
    admin_password = (os.getenv("DEFAULT_ADMIN_PASSWORD") or "").strip()
    admin_name = os.getenv("DEFAULT_ADMIN_NAME", "Admin User")
    admin_role = os.getenv("DEFAULT_ADMIN_ROLE", "admin")
    if not admin_password:
        return

    existing = db.exec(select(UserDB).where(UserDB.email == admin_email)).first()
    if existing:
        # Keep it simple for local dev: ensure password matches configured default.
        # IMPORTANT: bcrypt hashes are salted; never compare hashes directly.
        try:
            password_ok = verify_password(admin_password, getattr(existing, "hashed_password", None))
        except Exception:
            password_ok = False

        if not password_ok:
            existing.hashed_password = get_password_hash(admin_password)

        # Optionally align role/name if env vars are set
        existing.role = admin_role or existing.role
        existing.name = admin_name or existing.name
        db.add(existing)
        db.commit()
        return

    admin_user = UserDB(
        name=admin_name,
        email=admin_email,
        role=admin_role,
        hashed_password=get_password_hash(admin_password)
    )
    db.add(admin_user)
    db.commit()

# Refactored init_sample_data function with reduced complexity
def init_sample_data(db: Session):
    """Initialize all sample data - refactored to reduce complexity"""
    # Initialize projects
    init_projects(db)
    
    # Initialize industries
    init_industries(db)
    
    # Initialize entity tables using helper function
    init_entity_table(db, GoalDB, "goals")
    init_entity_table(db, KpiCategoryDB, "kpi_categories")
    init_entity_table(db, KpiDB, "kpis")
    init_entity_table(db, TypeDB, "type")
    init_entity_table(db, MetricDB, "metrics")
    init_entity_table(db, DimensionDB, "dimension")
    init_entity_table(db, EvarDB, "eVar")
    init_entity_table(db, PropertyDB, "property")
    
    # Initialize admin user
    init_admin_user(db)

# Metadata endpoints
@router.get("/api/industries", response_model=Dict, tags=["Metadata"])
def get_industries(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all industries from database with optional filtering"""
    statement = select(Industry)
    statement = statement.offset(skip).limit(limit).order_by(Industry.name)
    
    # Apply pagination and ordering
    statement = statement.offset(skip).limit(limit).order_by(Industry.name)
    industries = db.exec(statement).all()
    
    # Format response to match your existing pattern
    industries_data = []
    for industry in industries:
        industries_data.append({
            "id": industry.id,
            "name": industry.name,
            "is_active": industry.is_active  # Include is_active in response
        })
    
    return {"data": industries_data}

@router.post("/api/industries", response_model=IndustryResponse, status_code=201, tags=["Metadata"])
def create_industry(
    industry_data: IndustryCreateRequest,  # Use proper Pydantic model
    db: Session = Depends(get_db)
):
    """Create a new industry in database"""
    try:
        # Check if industry already exists
        statement = select(Industry).where(Industry.name.ilike(f"%{industry_data.name}%"))
        existing_industry = db.exec(statement).first()
        
        if existing_industry:
            raise HTTPException(status_code=400, detail="Industry already exists")
        
        # Create new industry
        new_industry = Industry(
            name=industry_data.name,
            is_active=industry_data.is_active
        )
        
        db.add(new_industry)
        db.commit()
        db.refresh(new_industry)
        
        return IndustryResponse(
            id=new_industry.id,
            name=new_industry.name,
            is_active=new_industry.is_active
        )
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error creating industry: {str(e)}"
        )

@router.delete("/api/industries/{industry_id}", response_model=Dict, tags=["Metadata"])
def delete_industry(industry_id: int, db: Session = Depends(get_db)):
    """Delete an industry by ID from database"""
    try:
        # Find the industry
        industry_to_delete = db.get(Industry, industry_id)
        
        if industry_to_delete is None:
            raise HTTPException(status_code=404, detail="Industry not found")
        
        # Delete the industry
        db.delete(industry_to_delete)
        db.commit()
        
        return {"message": "Industry deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error deleting industry: {str(e)}"
        )

@router.get("/api/platforms", response_model=Dict, tags=["Metadata"])
def get_platforms():
    return {"data": SAMPLE_METADATA["platforms"]}

@router.post("/api/platforms", response_model=Platform, status_code=201, tags=["Metadata"])
def create_platform(platform: Platform):
    """Create a new platform"""
    if any(pl["name"] == platform.name for pl in SAMPLE_METADATA["platforms"]):
        raise HTTPException(status_code=400, detail="Platform already exists")
    
    new_id = len(SAMPLE_METADATA["platforms"]) + 1
    new_platform = {"id": new_id, "name": platform.name}
    SAMPLE_METADATA["platforms"].append(new_platform)
    
    return new_platform

@router.delete("/api/platforms/{platform_id}", response_model=Dict, tags=["Metadata"])
def delete_platform(platform_id: int):
    """Delete a platform by ID"""
    global SAMPLE_METADATA
    platform_to_delete = next((pl for pl in SAMPLE_METADATA["platforms"] if pl["id"] == platform_id), None)
    
    if platform_to_delete is None:
        raise HTTPException(status_code=404, detail="Platform not found")
    
    SAMPLE_METADATA["platforms"].remove(platform_to_delete)
    
    return {"message": "Platform deleted successfully"}

@router.get("/api/environments", response_model=Dict, tags=["Metadata"])
def get_environments():
    return {"data": SAMPLE_METADATA["environments"]}

@router.post("/api/environments", response_model=Environment, status_code=201, tags=["Metadata"])
def create_environment(environment: Environment):
    """Create a new environment"""
    if any(env["name"] == environment.name for env in SAMPLE_METADATA["environments"]):
        raise HTTPException(status_code=400, detail="Environment already exists")
    
    new_id = len(SAMPLE_METADATA["environments"]) + 1
    new_environment = {"id": new_id, "name": environment.name}
    SAMPLE_METADATA["environments"].append(new_environment)
    
    return new_environment

@router.delete("/api/environments/{environment_id}", response_model=Dict, tags=["Metadata"])
def delete_environment(environment_id: int):
    """Delete an environment by ID"""
    global SAMPLE_METADATA
    environment_to_delete = next((env for env in SAMPLE_METADATA["environments"] if env["id"] == environment_id), None)
    
    if environment_to_delete is None:
        raise HTTPException(status_code=404, detail="Environment not found")
    
    SAMPLE_METADATA["environments"].remove(environment_to_delete)
    
    return {"message": "Environment deleted successfully"}

@router.get("/api/analytics-tools", response_model=Dict, tags=["Metadata"])
def get_analytics_tools():
    return {"data": SAMPLE_METADATA["analytics_tools"]}

@router.post("/api/analytics-tools", response_model=AnalyticsTool, status_code=201, tags=["Metadata"])
def create_analytics_tool(analytics_tool: AnalyticsTool):
    """Create a new analytics tool"""
    if any(tool["name"] == analytics_tool.name for tool in SAMPLE_METADATA["analytics_tools"]):
        raise HTTPException(status_code=400, detail="Analytics tool already exists")
    
    new_id = len(SAMPLE_METADATA["analytics_tools"]) + 1
    new_analytics_tool = {"id": new_id, "name": analytics_tool.name}
    SAMPLE_METADATA["analytics_tools"].append(new_analytics_tool)
    
    return new_analytics_tool

@router.delete("/api/analytics-tools/{analytics_tool_id}", response_model=Dict, tags=["Metadata"])
def delete_analytics_tool(analytics_tool_id: int):
    """Delete an analytics tool by ID"""
    global SAMPLE_METADATA
    analytics_tool_to_delete = next((tool for tool in SAMPLE_METADATA["analytics_tools"] if tool["id"] == analytics_tool_id), None)
    
    if analytics_tool_to_delete is None:
        raise HTTPException(status_code=404, detail="Analytics tool not found")
    
    SAMPLE_METADATA["analytics_tools"].remove(analytics_tool_to_delete)
    
    return {"message": "Analytics tool deleted successfully"}

# Helper function to build project query with filters
def build_project_query(
    owner: Optional[str] = None,
    project_type: Optional[str] = None,
    industry: Optional[str] = None,
    platform: Optional[str] = None,
    environment: Optional[str] = None,
    analytics_tool: Optional[str] = None,
    is_active: Optional[bool] = True
):
    """Build project query with optional filters"""
    from db.query.project_queries import build_project_filter_statement

    return build_project_filter_statement(
        owner=owner,
        project_type=project_type,
        industry=industry,
        platform=platform,
        environment=environment,
        analytics_tool=analytics_tool,
        is_active=is_active,
    )


def _is_admin_user(user: UserDB) -> bool:
    """Return True when user has admin role."""
    return str(getattr(user, "role", "") or "").strip().lower() == "admin"


def _get_effective_owner_filter(requested_owner: Optional[str], current_user: UserDB) -> Optional[str]:
    """
    Resolve which owner filter should apply for project listing.
    - Admin: can use requested owner filter or view all when omitted.
    - Viewer: observes the WHOLE system read-only — never owner-filtered
      (writes are blocked by deny_viewer_write on every mutating endpoint).
    - Everyone else: always restricted to their own email.
    """
    if _is_admin_user(current_user):
        return requested_owner
    if _is_viewer(current_user):
        return None
    return str(getattr(current_user, "email", "") or "").strip() or None


def _assert_project_access(project: ProjectDB, current_user: UserDB) -> None:
    """Allow admin or project owner; otherwise reject with 403."""
    if _is_admin_user(current_user):
        return

    current_email = str(getattr(current_user, "email", "") or "").strip().lower()
    project_owner = str(getattr(project, "owner", "") or "").strip().lower()

    if not current_email or not project_owner or current_email != project_owner:
        raise HTTPException(status_code=403, detail="You do not have access to this project")

def get_industry_lookup(db: Session, projects: List[ProjectDB]) -> Dict[int, str]:
    """Get industry lookup dictionary for projects"""
    from db.query.project_queries import get_industry_lookup as _get_industry_lookup

    return _get_industry_lookup(db, projects)

# Refactored get_projects function with reduced complexity
@router.get("/api/projects", response_model=Dict, tags=["Projects"])
def get_projects(
    owner: Optional[str] = None,
    project_type: Optional[str] = Query(None, alias="type"),
    industry: Optional[str] = None,
    platform: Optional[str] = None,
    environment: Optional[str] = None,
    analytics_tool: Optional[str] = None,
    is_active: Optional[bool] = True,
    q: Optional[str] = Query(None, description="Search name, domain, tool, or platform"),
    sort: Optional[str] = Query("newest", description="newest | oldest"),
    stage: Optional[str] = Query(None, description="Filter by product stage"),
    exclude_stages: Optional[str] = Query(
        None, description="Comma-separated stages to exclude (e.g. Design)"
    ),
    include_stages: Optional[str] = Query(
        None, description="Comma-separated stages to include (e.g. Validate,Complete)"
    ),
    xdr_goal_status: Optional[str] = Query(
        None, description="Goal Defined | In Progress"
    ),
    page: Optional[int] = Query(None, ge=1),
    page_size: Optional[int] = Query(None, ge=1, le=100),
    db: Session = Depends(get_db_readonly),
    current_user: UserDB = Depends(get_current_user),
):
    """Get projects with optional filters and server-side pagination."""
    import time as _time
    from db.query.project_queries import (
        build_project_filter_statement,
        count_projects_matching,
    )
    from util.pagination import normalize_page_params, pagination_meta

    started = _time.perf_counter()
    try:
        effective_owner = _get_effective_owner_filter(owner, current_user)

        include_list = None
        if include_stages:
            include_list = [s.strip() for s in str(include_stages).split(",") if s.strip()]
        elif stage:
            include_list = [str(stage).strip()]

        exclude_list = None
        if exclude_stages:
            exclude_list = [s.strip() for s in str(exclude_stages).split(",") if s.strip()]

        statement = build_project_filter_statement(
            owner=effective_owner,
            project_type=project_type,
            industry=industry,
            platform=platform,
            environment=environment,
            analytics_tool=analytics_tool,
            is_active=is_active,
            q=q,
            exclude_stages=exclude_list,
            include_stages=include_list,
            xdr_goal_status=xdr_goal_status,
            sort=sort or "newest",
        )

        # When page/page_size omitted, preserve legacy "return all" behavior.
        paginate = page is not None or page_size is not None
        if paginate:
            page_n, size_n, offset = normalize_page_params(page, page_size)
            total_count = count_projects_matching(db, statement)
            page_statement = statement.offset(offset).limit(size_n)
            projects = list(db.exec(page_statement).all())
        else:
            projects = list(db.exec(statement).all())
            total_count = len(projects)
            page_n, size_n = 1, max(total_count, 1)

        industry_lookup = get_industry_lookup(db, projects)

        result = []
        for project in projects:
            industry_name = None
            if project.project_industry_id and project.project_industry_id in industry_lookup:
                industry_name = industry_lookup[project.project_industry_id]
            result.append(format_project_dict(project, industry_name))

        elapsed_ms = round((_time.perf_counter() - started) * 1000, 1)
        logger.info(
            "PROJECT_LIST_OK count=%s returned=%s owner_filter=%s paginate=%s duration_ms=%s",
            total_count,
            len(result),
            effective_owner or "(all)",
            paginate,
            elapsed_ms,
        )

        payload = {
            "count": total_count,
            "projects": result,
        }
        if paginate:
            payload.update(pagination_meta(total_count=total_count, page=page_n, page_size=size_n))
        return payload

    except Exception as e:
        elapsed_ms = round((_time.perf_counter() - started) * 1000, 1)
        logger.error(
            "PROJECT_LIST_FAIL duration_ms=%s error=%s",
            elapsed_ms,
            str(e),
        )
        raise HTTPException(status_code=500, detail=f"Error fetching projects: {str(e)}")

@router.get("/api/projects/{project_id}", response_model=Dict, tags=["Projects"])
def get_project(
    project_id: int,
    db: Session = Depends(get_db_readonly),
    current_user: UserDB = Depends(get_current_user),
):
    """Get a specific project by ID"""
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=PROJECT_NOT_FOUND)

    assert_project_read_access(project, current_user)

    industry_lookup = get_industry_lookup(db, [project])
    industry_name = None
    if project.project_industry_id and project.project_industry_id in industry_lookup:
        industry_name = industry_lookup[project.project_industry_id]

    return format_project_dict(project, industry_name)

@router.post("/api/projects", response_model=Dict, status_code=201, tags=["Projects"])
def create_project(
    project: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Create a new project"""
    require_audit_operator(current_user)
    # Debug logging
    logger.info("📝 Creating project - Received data:")
    logger.info(f"  project_domain_url (raw): {project.project_domain_url}")
    logger.info(f"  project_dev_url (raw): {project.project_dev_url}")
    logger.info(f"  project_qa_url (raw): {project.project_qa_url}")
    
    # Helper function to normalize URLs
    def normalize_url(url: Optional[str]) -> Optional[str]:
        if not url:
            return None
        # Handle empty strings explicitly
        if isinstance(url, str) and url.strip() == '':
            return None
        url = url.strip()
        # If after stripping it's empty, return None
        if not url:
            return None
        if url.startswith('http://'):
            url = url[7:]  # Remove 'http://'
        elif url.startswith('https://'):
            url = url[8:]  # Remove 'https://'
        # Also strip leading 'www.' to store canonical host
        if url.startswith('www.'):
            url = url[4:]
        return url
    
    # Normalize all URL fields
    domain_url = normalize_url(project.project_domain_url)
    dev_url = normalize_url(project.project_dev_url)
    qa_url = normalize_url(project.project_qa_url)

    requested_owner = str(getattr(project, "owner", "") or "").strip()
    current_user_email = str(getattr(current_user, "email", "") or "").strip()
    if _is_admin(current_user):
        owner_value = requested_owner or current_user_email
    else:
        owner_value = current_user_email
    if not owner_value:
        raise HTTPException(status_code=400, detail="Project owner could not be resolved")

    # Restrict viewer (demo) accounts to their approved domain.
    if _is_domain_restricted(current_user):
        allowed_domain = _normalize_domain_like_input(getattr(current_user, "allowed_domain", None))
        requested_domain = _normalize_domain_like_input(domain_url)
        if not allowed_domain:
            raise HTTPException(status_code=403, detail="No allowed domain configured for this user")
        if not requested_domain or (
            requested_domain != allowed_domain and not requested_domain.endswith(f".{allowed_domain}")
        ):
            raise HTTPException(
                status_code=403,
                detail=f"Only domain '{allowed_domain}' is allowed for your account",
            )

    # Viewer accounts can create only one active project.
    if _is_viewer(current_user):
        existing_user_project = db.query(ProjectDB).filter(
            func.lower(func.trim(ProjectDB.owner)) == owner_value.strip().lower(),
            ProjectDB.is_active == True
        ).first()
        if existing_user_project is not None:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Project already created for this user. "
                    "Only one project is allowed."
                ),
            )

    # Debug logging after normalization
    logger.info("📝 After normalization:")
    logger.info(f"  domain_url: {domain_url}")
    logger.info(f"  dev_url: {dev_url}")
    logger.info(f"  qa_url: {qa_url}")

    db_project = ProjectDB(
        title=project.title,
        owner=owner_value,
        xdr_status=project.xdr_status,
        tagxpert_status=project.tagxpert_status,
        project_type=project.project_type,
        project_name=project.project_name,
        project_description=project.project_description,
        project_industry=project.project_industry,
        project_platform=project.project_platform,
        project_domain_url=domain_url,
        project_dev_url=dev_url,
        project_qa_url=qa_url,
        project_environment=project.project_environment,
        project_analytics_tool=project.project_analytics_tool,
        project_detected_tools=project.project_detected_tools,
        tag_management_type=project.tag_management_type,
        project_industry_id=project.project_industry_id,
        is_active=project.is_active
    )
    
    db.add(db_project)
    db.commit()
    db.refresh(db_project)

    logger.info(
        "PROJECT_CREATE_OK id=%s owner=%s domain=%s name=%s",
        db_project.id,
        db_project.owner,
        db_project.project_domain_url,
        db_project.project_name or db_project.title,
    )

    log_activity(
        db,
        actor=current_user,
        category="project",
        action="PROJECT_CREATE",
        description=f"Created project: {db_project.project_name or db_project.title or f'Project {db_project.id}'}",
        details={
            "project_id": db_project.id,
            "name": db_project.project_name or db_project.title,
            "domain": db_project.project_domain_url,
            "platform": db_project.project_platform or db_project.project_type,
        },
    )
    
    return {
        'id': db_project.id,
        'title': db_project.title,
        'owner': db_project.owner,
        'created_date': db_project.created_date.strftime(DATE_FORMAT),
        'xdr_status': db_project.xdr_status,
        'tagxpert_status': db_project.tagxpert_status,
        'project_type': db_project.project_type,
        'project_name': db_project.project_name,
        'project_description': db_project.project_description,
        'project_industry': db_project.project_industry,
        'project_platform': db_project.project_platform,
        'project_domain_url': db_project.project_domain_url,
        'project_dev_url': db_project.project_dev_url,
        'project_qa_url': db_project.project_qa_url,
        'project_environment': db_project.project_environment,
        'project_analytics_tool': db_project.project_analytics_tool,
        'project_detected_tools': db_project.project_detected_tools,
        'tag_management_type': db_project.tag_management_type,
        "industry_id": db_project.project_industry_id,
        "industry_name": db_project.industry.name if db_project.industry else None
    }

@router.put("/api/projects/{project_id}", response_model=Dict, tags=["Projects"])
def update_project(
    project_id: int,
    project_update: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Update an existing project"""
    deny_viewer_write(current_user)
    db_project = db.get(ProjectDB, project_id)
    if db_project is None:
        raise HTTPException(status_code=404, detail=PROJECT_NOT_FOUND)
    
    # Restrict viewer accounts from changing project domain outside allowed domain.
    if _is_domain_restricted(current_user):
        try:
            payload = project_update.model_dump(exclude_unset=True)
        except Exception:
            payload = project_update.dict(exclude_unset=True)
        if "project_domain_url" in payload and payload.get("project_domain_url") is not None:
            allowed_domain = _normalize_domain_like_input(getattr(current_user, "allowed_domain", None))
            requested_domain = _normalize_domain_like_input(payload.get("project_domain_url"))
            if not allowed_domain:
                raise HTTPException(status_code=403, detail="No allowed domain configured for this user")
            if not requested_domain or (
                requested_domain != allowed_domain and not requested_domain.endswith(f".{allowed_domain}")
            ):
                raise HTTPException(
                    status_code=403,
                    detail=f"Only domain '{allowed_domain}' is allowed for your account",
                )


    # Update fields using helper function
    update_project_fields(db_project, project_update)

    # Define Goals platform picker persists via GoalsManager (project_analytics_tool).
    try:
        update_payload = project_update.model_dump(exclude_unset=True)
    except Exception:
        update_payload = project_update.dict(exclude_unset=True)
    if update_payload.get("project_analytics_tool") is not None:
        from core.contract.goals import get_goals_manager, platforms_from_analytics_tool

        inferred = platforms_from_analytics_tool(update_payload.get("project_analytics_tool"))
        if inferred:
            get_goals_manager().save_platform_selection(
                db, project_id=project_id, platforms=inferred
            )
            db.refresh(db_project)
        else:
            db.add(db_project)
            db.commit()
            db.refresh(db_project)
    else:
        db.add(db_project)
        db.commit()
        db.refresh(db_project)

    changed_fields: List[str] = []
    for k, v in update_payload.items():
        if v is not None:
            changed_fields.append(k)

    log_activity(
        db,
        actor=current_user,
        category="project",
        action="PROJECT_UPDATE",
        description=f"Updated project: {db_project.project_name or db_project.title or f'Project {db_project.id}'}",
        details={"project_id": db_project.id, "changed_fields": changed_fields},
    )
    
    return {
        'id': db_project.id,
        'title': db_project.title,
        'owner': db_project.owner,
        'created_date': db_project.created_date.strftime(DATE_FORMAT),
        'xdr_status': db_project.xdr_status,
        'tagxpert_status': db_project.tagxpert_status,
        'project_type': db_project.project_type,
        'project_name': db_project.project_name,
        'project_description': db_project.project_description,
        'project_industry': db_project.project_industry,
        'project_platform': db_project.project_platform,
        'project_domain_url': db_project.project_domain_url,
        'project_dev_url': db_project.project_dev_url,
        'project_qa_url': db_project.project_qa_url,
        'project_environment': db_project.project_environment,
        'project_analytics_tool': db_project.project_analytics_tool,
        'project_detected_tools': db_project.project_detected_tools,
        'tag_management_type': db_project.tag_management_type
    }


@router.get("/api/projects/{project_id}/platforms", response_model=Dict, tags=["Goals"])
def get_project_platforms(
    project_id: int,
    db: Session = Depends(get_db_readonly),
    current_user: UserDB = Depends(get_current_user),
):
    """Return Goals-stage platform selection for a project."""
    from core.contract.goals import get_goals_manager

    try:
        return get_goals_manager().get_platform_selection(db, project_id=project_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/api/projects/{project_id}/platforms", response_model=Dict, tags=["Goals"])
def put_project_platforms(
    project_id: int,
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Persist Define Goals platform picker (launch / gtm / aep_websdk)."""
    deny_viewer_write(current_user)
    platforms = payload.get("platforms")
    if not isinstance(platforms, list) or not platforms:
        raise HTTPException(status_code=422, detail="platforms must be a non-empty list")

    from core.contract.goals import get_goals_manager

    try:
        result = get_goals_manager().save_platform_selection(
            db, project_id=project_id, platforms=platforms
        )
    except ValueError as exc:
        detail = str(exc)
        status = 404 if "not found" in detail.lower() else 422
        raise HTTPException(status_code=status, detail=detail) from exc

    log_activity(
        db,
        actor=current_user,
        category="project",
        action="PLATFORM_SELECTION_UPDATE",
        description=f"Updated Goals platforms for project {project_id}",
        details={"project_id": project_id, "platforms": result.get("platforms")},
    )
    return result

@router.delete("/api/projects/{project_id}", response_model=Dict, tags=["Projects"])
def delete_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Soft delete a project and clean up all project-linked workflow artifacts."""
    deny_viewer_write(current_user)
    try:
        # Step 1: Check if project exists
        db_project = db.get(ProjectDB, project_id)
        if db_project is None:
            raise HTTPException(status_code=404, detail=PROJECT_NOT_FOUND)

        _assert_project_access(db_project, current_user)

        # Stop any in-flight diagnosis before removing presence-audit rows.
        cancelled_running_audits = _cancel_running_presence_audits_for_project(db, project_id)

        # Stop quick/smart scans for this project and free concurrency slots.
        cancelled_quick_scans = 0
        try:
            from core.quick_scan.concurrency import scan_concurrency
            from core.quick_scan.status_manager import scan_status_manager

            for sid in scan_status_manager.cancel_running_scans_for_project(project_id):
                scan_concurrency.release(sid)
                cancelled_quick_scans += 1
        except Exception as qs_exc:
            logger.warning(
                "Failed to cancel quick scans while deleting project_id=%s: %s",
                project_id,
                qs_exc,
            )

        # Step 2: Remove records that do not support soft delete
        db.exec(delete(KpiStructuredDetailsDB).where(KpiStructuredDetailsDB.project_id == project_id))
        _purge_deploy_requests_for_project(db, project_id)
        _purge_heal_rollback_history_for_project(db, project_id)
        db.exec(delete(AutotagConfigureDB).where(AutotagConfigureDB.project_id == project_id))
        db.exec(delete(AuditDB).where(AuditDB.project_id == project_id))
        db.exec(delete(AuditLogDB).where(AuditLogDB.project_id == project_id))
        db.exec(delete(AuditSessionLogDB).where(AuditSessionLogDB.project_id == project_id))

        # Remove analytics presence children before deleting parent audits
        analytics_audit_ids = db.exec(
            select(AnalyticsPresenceAuditDB.id).where(AnalyticsPresenceAuditDB.project_id == project_id)
        ).all()
        if analytics_audit_ids:
            from models.analytics_presence import AuditPageCollectionDB

            db.exec(
                delete(AuditPageCollectionDB).where(
                    AuditPageCollectionDB.audit_id.in_(analytics_audit_ids)
                )
            )
            db.exec(
                delete(AnalyticsPresenceScenarioDB).where(
                    AnalyticsPresenceScenarioDB.audit_id.in_(analytics_audit_ids)
                )
            )
        db.exec(delete(AnalyticsPresenceAuditDB).where(AnalyticsPresenceAuditDB.project_id == project_id))

        # Step 3: Soft delete records that support active/inactive state
        db_project.is_active = False
        project_complete_details = db.exec(
            select(ProjectCompleteDetailsDB).where(ProjectCompleteDetailsDB.project_id == project_id)
        ).all()
        for details in project_complete_details:
            details.is_active = False
            details.updated_date = utc_now()
            db.add(details)

        autotag_configs = db.exec(
            select(AutotagDB).where(AutotagDB.project_id == project_id)
        ).all()
        for autotag in autotag_configs:
            autotag.is_active = False
            autotag.updated_at = utc_now()
            db.add(autotag)

        audit_schedules = db.exec(
            select(AuditScheduleDB).where(AuditScheduleDB.project_id == project_id)
        ).all()
        for schedule in audit_schedules:
            schedule.is_active = False
            schedule.last_status = "project_deleted"
            schedule.updated_date = utc_now()
            db.add(schedule)

        db.commit()

        project_name = db_project.project_name or db_project.title or f"Project {db_project.id}"
        actor_id = getattr(current_user, "id", None)
        actor_email = getattr(current_user, "email", None)
        purge_summary = {
            "project_id": project_id,
            "project_name": project_name,
            "running_audits_cancelled": cancelled_running_audits,
            "quick_scans_cancelled": cancelled_quick_scans,
            "analytics_audits_removed": len(analytics_audit_ids or []),
            "complete_details_soft_deleted": len(project_complete_details),
            "autotag_soft_deleted": len(autotag_configs),
            "audit_schedules_deactivated": len(audit_schedules),
        }

        logging.getLogger("api.access").info(
            "PROJECT_DELETE project_id=%s name=%r actor_id=%s actor_email=%s summary=%s",
            project_id,
            project_name,
            actor_id,
            actor_email,
            purge_summary,
        )
        logger.info(
            "PROJECT_DELETE completed: project_id=%s name=%r actor_id=%s actor_email=%s summary=%s",
            project_id,
            project_name,
            actor_id,
            actor_email,
            purge_summary,
        )

        log_activity(
            db,
            actor=current_user,
            category="project",
            action="PROJECT_DELETE",
            description=f"Deleted project: {project_name}",
            details=purge_summary,
        )

        return {"message": f"Project ID {project_id} and related workflow data were removed successfully."}

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating project {project_id}: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error while deleting project: {str(e)}"
        )

@router.put("/api/projects/{project_id}/status", response_model=Dict, tags=["Projects"])
def update_project_status(
    project_id: int,
    status_update: Dict[str, Any],
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Update project status and stage based on completion milestones"""
    deny_viewer_write(current_user)
    db_project = db.get(ProjectDB, project_id)
    if db_project is None:
        raise HTTPException(status_code=404, detail=PROJECT_NOT_FOUND)

    _assert_project_access(db_project, current_user)

    try:
        changed: Dict[str, Any] = {}

        # Update XDR status when goals are saved
        if "xdr_status" in status_update:
            db_project.xdr_status = status_update["xdr_status"]
            changed["xdr_status"] = status_update["xdr_status"]
            logger.info(f"Updated XDR status for project {project_id} to {status_update['xdr_status']}")
        
        # Update Auto-Tag status when Auto-Tag button is clicked
        if "tagxpert_status" in status_update:
            db_project.tagxpert_status = status_update["tagxpert_status"]
            changed["tagxpert_status"] = status_update["tagxpert_status"]
            logger.info(f"Updated TagXpert status for project {project_id} to {status_update['tagxpert_status']}")
        
        # Update Validate status when validation is performed
        if "validate_status" in status_update:
            db_project.validate_status = status_update["validate_status"]
            changed["validate_status"] = status_update["validate_status"]
            logger.info(f"Updated Validate status for project {project_id} to {status_update['validate_status']}")
        
        db.add(db_project)
        db.commit()
        db.refresh(db_project)

        if changed:
            # Use category based on what changed (single-event, but keeps UI grouped)
            if "validate_status" in changed:
                cat = "validate"
                act = "VALIDATE_STATUS_UPDATE"
            elif "tagxpert_status" in changed:
                cat = "deploy"
                act = "DEPLOY_STATUS_UPDATE"
            else:
                cat = "project"
                act = "PROJECT_STATUS_UPDATE"

            log_activity(
                db,
                actor=current_user,
                category=cat,
                action=act,
                description=f"Updated project status: {db_project.project_name or db_project.title or f'Project {db_project.id}'}",
                details={"project_id": db_project.id, **changed},
            )
        
        logger.info(f"Project {project_id} status updated successfully - XDR: {db_project.xdr_status}, TagXpert: {db_project.tagxpert_status}, Validate: {db_project.validate_status}")
        
        return {
            'id': db_project.id,
            'title': db_project.title,
            'xdr_status': db_project.xdr_status,
            'tagxpert_status': db_project.tagxpert_status,
            'validate_status': db_project.validate_status,
            'message': 'Project status updated successfully'
        }
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating project status: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error updating project status: {str(e)}")

# User Management endpoints
def _send_signup_otp_email(email: str, otp: str, name: str) -> None:
    safe_name = str(name or "").strip() or "User"
    _send_email(
        to_email=email,
        subject="TrueMeasure - Your One-Time Password (OTP) for Verification",
        body=(
            f"Hi {safe_name},\n\n"
            "Your One-Time Password (OTP) for verification is:\n\n"
            f"{otp}\n\n"
            "This OTP is valid for the next 10 minutes. Please do not share this code with anyone for security reasons.\n\n"
            "If you did not request this OTP, please ignore this email or contact the support team immediately.\n\n"
            "Regards,\n"
            "TrueMeasure Team"
        ),
    )


def _send_login_otp_email(email: str, otp: str, name: str) -> None:
    safe_name = str(name or "").strip() or "User"
    _send_email(
        to_email=email,
        subject="TrueMeasure - Your Login OTP",
        body=(
            f"Hi {safe_name},\n\n"
            "Your One-Time Password (OTP) to login is:\n\n"
            f"{otp}\n\n"
            "This OTP is valid for the next 10 minutes. Please do not share this code with anyone.\n\n"
            "Regards,\n"
            "TrueMeasure Team"
        ),
    )


@router.post("/api/signup/send-otp", tags=["Signup"])
def send_signup_otp(payload: Dict[str, Any] = Body(...)):
    email = str((payload or {}).get("email") or "").strip().lower()
    name = str((payload or {}).get("name") or "").strip()
    if not email or not re.match(EMAIL_REGEX, email):
        raise HTTPException(status_code=400, detail=MSG_VALID_EMAIL_IS_REQUIRED)
    if not _is_allowed_organization_email(email):
        raise HTTPException(
            status_code=400,
            detail="Please use your organization email. Personal/free email providers are not allowed.",
        )

    otp = f"{random.randint(0, 999999):06d}"
    expires_at = utc_now() + timedelta(minutes=10)

    _send_signup_otp_email(email, otp, name)
    _signup_otp_store[email] = {"otp": otp, "expires_at": expires_at}
    return {"message": "OTP sent successfully"}


@router.post("/api/signup/submit", response_model=TokenResponse, tags=["Signup"])
def submit_signup_form(payload: Dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    data = payload or {}
    name = str(data.get("name") or "").strip()
    domain_name = _normalize_domain_like_input(str(data.get("domain_name") or "").strip()) or ""
    email = str(data.get("email") or "").strip().lower()
    otp = str(data.get("otp") or "").strip()

    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    if not domain_name or not re.match(DOMAIN_REGEX, domain_name):
        raise HTTPException(status_code=400, detail="Valid domain name is required")
    if not email or not re.match(EMAIL_REGEX, email):
        raise HTTPException(status_code=400, detail=MSG_VALID_EMAIL_IS_REQUIRED)
    if not _is_allowed_organization_email(email):
        raise HTTPException(
            status_code=400,
            detail="Please use your organization email. Personal/free email providers are not allowed.",
        )
    if not otp or not re.match(r"^\d{6}$", otp):
        raise HTTPException(status_code=400, detail="Valid 6-digit OTP is required")

    otp_record = _signup_otp_store.get(email)
    if not otp_record:
        raise HTTPException(status_code=400, detail="OTP not requested for this email")

    if utc_now() > otp_record["expires_at"]:
        _signup_otp_store.pop(email, None)
        raise HTTPException(status_code=400, detail="OTP expired")

    if otp_record["otp"] != otp:
        raise HTTPException(status_code=400, detail="Invalid OTP")

    existing_user = db.exec(
        select(UserDB).where(func.lower(UserDB.email) == email)
    ).first()
    if existing_user and getattr(existing_user, "is_active", True):
        _signup_otp_store.pop(email, None)
        raise HTTPException(status_code=400, detail="An active account already exists for this email")

    _signup_otp_store.pop(email, None)
    password_raw = str(data.get("password") or "").strip()
    if password_raw:
        if len(password_raw) < 8:
            raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
        chosen_password = password_raw
    else:
        chosen_password = _generate_temp_password()
    if existing_user:
        existing_user.name = name
        existing_user.allowed_domain = domain_name
        existing_user.hashed_password = get_password_hash(chosen_password)
        existing_user.is_active = True
        if not str(getattr(existing_user, "role", "") or "").strip():
            existing_user.role = "admin"
        db.add(existing_user)
        db.commit()
        db.refresh(existing_user)
        target_user = existing_user
    else:
        new_user = create_user(
            db,
            UserCreate(
                name=name,
                email=email,
                password=chosen_password,
                role="admin",
            ),
        )
        new_user.is_active = True
        new_user.allowed_domain = domain_name
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        target_user = new_user

    token = create_access_token(sub=str(target_user.id))
    log_activity(
        db,
        actor=target_user,
        category="auth",
        action="SIGNUP_AUTO_LOGIN",
        description=f"{(target_user.name or target_user.email or 'User')} signed up and logged in",
        details={"email": target_user.email, "allowed_domain": domain_name},
    )
    return TokenResponse(access_token=token, user=target_user, must_change_password=False)


@router.post("/api/login/send-otp", tags=["Users"])
def send_login_otp(payload: Dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    email = str((payload or {}).get("email") or "").strip().lower()
    if not email or not re.match(EMAIL_REGEX, email):
        raise HTTPException(status_code=400, detail=MSG_VALID_EMAIL_IS_REQUIRED)

    user = db.exec(select(UserDB).where(func.lower(UserDB.email) == email)).first()
    if not user:
        raise HTTPException(status_code=404, detail=MSG_USER_NOT_FOUND)
    if getattr(user, "is_active", True) is not True:
        raise HTTPException(status_code=401, detail=MSG_USER_IS_INACTIVE)
    if str(getattr(user, "role", "")).strip().lower() == "admin":
        raise HTTPException(status_code=403, detail="Admin users must login with password")

    otp = f"{random.randint(0, 999999):06d}"
    expires_at = utc_now() + timedelta(minutes=10)
    _send_login_otp_email(email, otp, getattr(user, "name", "User"))
    _login_otp_store[email] = {"otp": otp, "expires_at": expires_at}
    return {"message": "OTP sent successfully"}


@router.post("/api/login/verify-otp", response_model=TokenResponse, tags=["Users"])
def verify_login_otp(payload: Dict[str, Any] = Body(...), db: Session = Depends(get_db)):
    email = str((payload or {}).get("email") or "").strip().lower()
    otp = str((payload or {}).get("otp") or "").strip()
    if not email or not re.match(EMAIL_REGEX, email):
        raise HTTPException(status_code=400, detail=MSG_VALID_EMAIL_IS_REQUIRED)
    if not otp or not re.match(r"^\d{6}$", otp):
        raise HTTPException(status_code=400, detail="Valid 6-digit OTP is required")

    otp_record = _login_otp_store.get(email)
    if not otp_record:
        raise HTTPException(status_code=400, detail="OTP not requested for this email")
    if utc_now() > otp_record["expires_at"]:
        _login_otp_store.pop(email, None)
        raise HTTPException(status_code=400, detail="OTP expired")
    if otp_record["otp"] != otp:
        raise HTTPException(status_code=400, detail="Invalid OTP")

    user = db.exec(select(UserDB).where(func.lower(UserDB.email) == email)).first()
    if not user:
        _login_otp_store.pop(email, None)
        raise HTTPException(status_code=404, detail=MSG_USER_NOT_FOUND)
    if getattr(user, "is_active", True) is not True:
        _login_otp_store.pop(email, None)
        raise HTTPException(status_code=401, detail=MSG_USER_IS_INACTIVE)
    if str(getattr(user, "role", "")).strip().lower() == "admin":
        _login_otp_store.pop(email, None)
        raise HTTPException(status_code=403, detail="Admin users must login with password")

    _login_otp_store.pop(email, None)
    token = create_access_token(sub=str(user.id))
    log_activity(
        db,
        actor=user,
        category="auth",
        action="AUTH_LOGIN_OTP",
        description=f"{(user.name or user.email or 'User')} logged in using OTP",
        details={"email": user.email, "role": getattr(user, "role", None)},
    )
    must_change_password = bool(_must_change_password_users.get(int(user.id), False))
    return TokenResponse(access_token=token, user=user, must_change_password=must_change_password)


@router.get("/api/signup/requests", tags=["Signup"])
def list_signup_requests(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    raise HTTPException(status_code=410, detail=MSG_SIGNUP_REQUEST_ADMIN_FLOW_HAS_BEEN_DECOMMISSIONED)


@router.post("/api/signup/requests/{request_id}/approve", tags=["Signup"])
def approve_signup_request(
    request_id: int,
    req: Request,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    raise HTTPException(status_code=410, detail=MSG_SIGNUP_REQUEST_ADMIN_FLOW_HAS_BEEN_DECOMMISSIONED)


@router.post("/api/signup/requests/{request_id}/reject", tags=["Signup"])
def reject_signup_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    raise HTTPException(status_code=410, detail=MSG_SIGNUP_REQUEST_ADMIN_FLOW_HAS_BEEN_DECOMMISSIONED)


_ASSIGNABLE_USER_ROLES = {"admin", "editor", "viewer"}


def _normalized_assignable_role(requested: Optional[str]) -> str:
    """Honor the selected role (admin/editor/viewer); omitted keeps the legacy
    admin default so pre-gate callers are unaffected. 400 on anything else."""
    role = str(requested or "").strip().lower()
    if not role:
        return "admin"
    if role not in _ASSIGNABLE_USER_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"role must be one of {sorted(_ASSIGNABLE_USER_ROLES)}",
        )
    return role


@router.post("/api/register", response_model=User, tags=["Users"])
def register_user(
    user: UserCreate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Admin-only: create a new user (legacy endpoint) honoring the selected role."""
    require_admin(current_user)
    user.role = _normalized_assignable_role(user.role)
    # Check if user with email already exists
    normalized_email = str(user.email).strip().lower()
    statement = select(UserDB).where(func.lower(UserDB.email) == normalized_email)
    db_user = db.exec(statement).first()
    if db_user:
        if getattr(db_user, "is_active", True) is False:
            db_user.name = user.name
            db_user.role = user.role
            db_user.hashed_password = get_password_hash(user.password)
            db_user.is_active = True
            db.add(db_user)
            db.commit()
            db.refresh(db_user)
            return db_user
        raise HTTPException(status_code=400, detail=MSG_EMAIL_ALREADY_REGISTERED)
    
    # Create new user
    created = create_user(db, user)
    created.is_active = True
    db.add(created)
    db.commit()
    db.refresh(created)
    return created

@router.post("/api/login", response_model=TokenResponse, tags=["Users"])
def login(user_login: UserLogin, db: Session = Depends(get_db)):
    """
    Login user - Optimized for performance
    Returns minimal user data for faster response
    """
    # Ensure the default admin exists even if startup seeding isn't enabled.
    init_admin_user(db)

    user = authenticate_user(db, user_login.email, user_login.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # Enforce active users only (admin-only system)
    if getattr(user, "is_active", True) is not True:
        raise HTTPException(status_code=401, detail=MSG_USER_IS_INACTIVE)
    
    token = create_access_token(sub=str(user.id))
    # Log successful login
    log_activity(
        db,
        actor=user,
        category="auth",
        action="AUTH_LOGIN",
        description=f"{(user.name or user.email or 'User')} logged in",
        details={"email": user.email, "role": getattr(user, "role", None)},
    )
    must_change_password = bool(_must_change_password_users.get(int(user.id), False))
    return TokenResponse(access_token=token, user=user, must_change_password=must_change_password)


@router.post("/api/users/change-password", tags=["Users"])
def change_password(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    new_password = str((payload or {}).get("new_password") or "").strip()
    if len(new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")

    current_user.hashed_password = get_password_hash(new_password)
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    _must_change_password_users.pop(int(current_user.id), None)

    log_activity(
        db,
        actor=current_user,
        category="auth",
        action="PASSWORD_CHANGED",
        description=f"{(current_user.name or current_user.email or 'User')} changed password",
        details={"user_id": current_user.id, "email": current_user.email},
    )
    return {"message": "Password changed successfully"}

# ---------------------------------------------------------------------------
# SSO (optional) endpoints
# The frontend login page probes these endpoints to decide whether to show SSO
# providers and to verify an SSO session token.
# In local/dev setups SSO is often not configured; returning a valid JSON shape
# prevents noisy 404s in the UI while keeping behavior explicit.
# ---------------------------------------------------------------------------

@router.get("/api/public/sso/providers", tags=["SSO"])
def list_sso_providers():
    """
    Return available SSO providers for the login UI.
    If SSO isn't configured, return an empty list with success=true.
    """
    return {"success": True, "providers": []}


@router.post("/api/sso/verify", tags=["SSO"])
def verify_sso_token(payload: Dict[str, Any] = Body(...)):
    """
    Verify an SSO token and return user info.
    This instance doesn't implement a real SSO integration by default.
    """
    token = (payload or {}).get("token")
    if not token:
        raise HTTPException(status_code=400, detail="Missing token")
    raise HTTPException(status_code=501, detail="SSO is not configured on this backend")


@router.get("/api/settings/integrations/web-proxy", tags=["Settings"])
def get_web_proxy_integration_settings(
    db: Session = Depends(get_db),
    _: UserDB = Depends(get_current_user),
):
    _ensure_integration_schema(db)
    row = db.exec(
        select(IntegrationSettingDB).where(
            IntegrationSettingDB.key == WEB_PROXY_SETTING_KEY
        )
    ).first()
    enabled = bool(row.is_enabled) if row else False
    return {
        "integration": WEB_PROXY_SETTING_KEY,
        "enabled": enabled,
        "proxy_entries": (str(row.proxy_entries).strip() if row and row.proxy_entries else ""),
        "source": ("database" if row else None),
        "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
        "updated_by_email": row.updated_by_email if row else None,
    }


@router.put("/api/settings/integrations/web-proxy", tags=["Settings"])
def update_web_proxy_integration_settings(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    deny_viewer_write(current_user)
    if "enabled" not in (payload or {}):
        raise HTTPException(status_code=400, detail="Field 'enabled' is required")

    enabled_val = payload.get("enabled")
    if not isinstance(enabled_val, bool):
        raise HTTPException(status_code=400, detail="Field 'enabled' must be boolean")
    proxy_entries_val = str((payload or {}).get("proxy_entries") or "").strip()
    if enabled_val and not proxy_entries_val:
        raise HTTPException(
            status_code=400,
            detail="Field 'proxy_entries' is required when web proxy is enabled",
        )

    _ensure_integration_schema(db, force=True)
    row = db.exec(
        select(IntegrationSettingDB).where(
            IntegrationSettingDB.key == WEB_PROXY_SETTING_KEY
        )
    ).first()
    if not row:
        row = IntegrationSettingDB(
            key=WEB_PROXY_SETTING_KEY,
            is_enabled=enabled_val,
            proxy_entries=proxy_entries_val,
        )
    else:
        row.is_enabled = enabled_val
        row.proxy_entries = proxy_entries_val

    row.updated_at = utc_now()
    row.updated_by_user_id = getattr(current_user, "id", None)
    row.updated_by_email = getattr(current_user, "email", None)
    db.add(row)
    db.commit()
    db.refresh(row)

    log_activity(
        db,
        actor=current_user,
        category="integration",
        action="WEB_PROXY_UPDATE",
        description=f"Web proxy {'enabled' if enabled_val else 'disabled'}",
        details={
            "integration": WEB_PROXY_SETTING_KEY,
            "enabled": enabled_val,
            "proxy_entries_count": len([e for e in proxy_entries_val.split(",") if e.strip()]),
        },
    )

    return {
        "integration": WEB_PROXY_SETTING_KEY,
        "enabled": bool(row.is_enabled),
        "proxy_entries": str(row.proxy_entries or ""),
        "source": "database",
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "updated_by_email": row.updated_by_email,
    }


INACTIVE_PIXEL_ARCHIVE_SETTING_KEY = "inactive_pixel_archive"


@router.get("/api/settings/integrations/inactive-pixel-archive", tags=["Settings"])
def get_inactive_pixel_archive_settings(
    db: Session = Depends(get_db),
    _: UserDB = Depends(get_current_user),
):
    _ensure_integration_schema(db)
    row = db.exec(
        select(IntegrationSettingDB).where(
            IntegrationSettingDB.key == INACTIVE_PIXEL_ARCHIVE_SETTING_KEY
        )
    ).first()
    enabled = bool(row.is_enabled) if row else False
    settings = (row.settings_json or {}) if row else {}
    inactive_days = settings.get("inactive_days", 7)
    try:
        inactive_days = int(inactive_days)
    except Exception:
        inactive_days = 7
    inactive_days = max(1, min(inactive_days, 365))
    return {
        "integration": INACTIVE_PIXEL_ARCHIVE_SETTING_KEY,
        "enabled": enabled,
        "inactive_days": inactive_days,
        "source": ("database" if row else None),
        "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
        "updated_by_email": row.updated_by_email if row else None,
    }


@router.put("/api/settings/integrations/inactive-pixel-archive", tags=["Settings"])
def update_inactive_pixel_archive_settings(
    payload: Dict[str, Any] = Body(...),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    deny_viewer_write(current_user)
    if "enabled" not in (payload or {}):
        raise HTTPException(status_code=400, detail="Field 'enabled' is required")
    enabled_val = payload.get("enabled")
    if not isinstance(enabled_val, bool):
        raise HTTPException(status_code=400, detail="Field 'enabled' must be boolean")

    inactive_days_val = (payload or {}).get("inactive_days", 7)
    try:
        inactive_days_int = int(inactive_days_val)
    except Exception:
        raise HTTPException(status_code=400, detail="Field 'inactive_days' must be an integer")
    if inactive_days_int < 1 or inactive_days_int > 365:
        raise HTTPException(status_code=400, detail="Field 'inactive_days' must be between 1 and 365")

    _ensure_integration_schema(db, force=True)
    row = db.exec(
        select(IntegrationSettingDB).where(
            IntegrationSettingDB.key == INACTIVE_PIXEL_ARCHIVE_SETTING_KEY
        )
    ).first()
    if not row:
        row = IntegrationSettingDB(
            key=INACTIVE_PIXEL_ARCHIVE_SETTING_KEY,
            is_enabled=enabled_val,
            settings_json={"inactive_days": inactive_days_int},
        )
    else:
        row.is_enabled = enabled_val
        settings = row.settings_json or {}
        settings["inactive_days"] = inactive_days_int
        row.settings_json = settings

    row.updated_at = utc_now()
    row.updated_by_user_id = getattr(current_user, "id", None)
    row.updated_by_email = getattr(current_user, "email", None)
    db.add(row)
    db.commit()
    db.refresh(row)

    log_activity(
        db,
        actor=current_user,
        category="integration",
        action="INACTIVE_PIXEL_ARCHIVE_UPDATE",
        description=f"Inactive Pixel Archive {'enabled' if enabled_val else 'disabled'}",
        details={
            "integration": INACTIVE_PIXEL_ARCHIVE_SETTING_KEY,
            "enabled": enabled_val,
            "inactive_days": inactive_days_int,
        },
    )

    return {
        "integration": INACTIVE_PIXEL_ARCHIVE_SETTING_KEY,
        "enabled": bool(row.is_enabled),
        "inactive_days": inactive_days_int,
        "source": "database",
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "updated_by_email": row.updated_by_email,
    }


@router.get("/api/activity", response_model=Dict, tags=["Activity"])
def get_activity_log(
    category: str = Query("all"),
    search: Optional[str] = Query(None),
    skip: int = 0,
    limit: int = 100,
    page: Optional[int] = Query(None, ge=1),
    page_size: Optional[int] = Query(None, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """
    User-scoped activity log for the signed-in user.
    """
    from util.pagination import normalize_page_params, pagination_meta
    from sqlalchemy import func as sa_func, or_

    paginate = page is not None or page_size is not None
    if paginate:
        page_n, size_n, offset = normalize_page_params(page, page_size)
    else:
        try:
            size_n = max(1, min(int(limit), 500))
            offset = max(0, int(skip))
        except Exception:
            size_n = 100
            offset = 0
        page_n = (offset // size_n) + 1 if size_n else 1

    stmt_actor_id = None
    if not _is_admin(current_user):
        actor_id = getattr(current_user, "id", None)
        if actor_id is None:
            return {"count": 0, "page": page_n, "page_size": size_n, "total_pages": 1, "activities": []}
        stmt_actor_id = actor_id

    category_filter = category if category and category != "all" else None
    q = (search or "").strip()

    _ensure_activity_schema(db)

    statement = select(ActivityLogDB)
    if stmt_actor_id is not None:
        statement = statement.where(ActivityLogDB.actor_user_id == stmt_actor_id)
    if category_filter:
        statement = statement.where(ActivityLogDB.category == category_filter)
    if q:
        like = f"%{q}%"
        statement = statement.where(
            or_(
                ActivityLogDB.description.ilike(like),
                ActivityLogDB.action.ilike(like),
            )
        )
    statement = statement.order_by(desc(ActivityLogDB.created_at))

    count_stmt = select(sa_func.count()).select_from(statement.order_by(None).subquery())
    total_count = int(db.exec(count_stmt).one() or 0)

    rows = list(db.exec(statement.offset(offset).limit(size_n)).all())

    activities = [
        {
            "id": r.id,
            "created_at": (
                (r.created_at.isoformat().replace("+00:00", "Z"))
                if getattr(r, "created_at", None)
                else None
            ),
            "actor_user_id": r.actor_user_id,
            "actor_email": r.actor_email,
            "category": r.category,
            "action": r.action,
            "description": r.description,
            "details": r.details or {},
        }
        for r in rows
    ]
    return {
        **pagination_meta(total_count=total_count, page=page_n, page_size=size_n),
        "activities": activities,
    }

@router.get("/api/users", tags=["Users"])
def list_users(
    role: Optional[str] = None,
    q: Optional[str] = Query(None, description="Search name or email"),
    status: Optional[str] = Query(None, description="active | inactive | all"),
    skip: int = 0,
    limit: int = 100,
    page: Optional[int] = Query(None, ge=1),
    page_size: Optional[int] = Query(None, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Admin-only: list registered users (feeds the admin-gated settings tab)."""
    from util.pagination import normalize_page_params, pagination_meta
    from sqlalchemy import func as sa_func

    require_admin(current_user)
    # Ensure default admin exists so the first list always contains it.
    init_admin_user(db)

    paginate = page is not None or page_size is not None
    if paginate:
        page_n, size_n, offset = normalize_page_params(page, page_size)
    else:
        page_n, size_n, offset = 1, max(1, int(limit or 100)), max(0, int(skip or 0))

    status_norm = (status or "all").strip().lower()
    search = (q or "").strip()

    statement = select(UserDB)
    if role:
        statement = statement.where(UserDB.role == role)
    if status_norm == "active":
        statement = statement.where(UserDB.is_active == True)  # noqa: E712
    elif status_norm == "inactive":
        statement = statement.where(UserDB.is_active == False)  # noqa: E712
    if search:
        like = f"%{search}%"
        statement = statement.where(
            (UserDB.name.ilike(like)) | (UserDB.email.ilike(like))
        )
    statement = statement.order_by(desc(UserDB.created_date))

    count_stmt = select(sa_func.count()).select_from(statement.order_by(None).subquery())
    total_count = int(db.exec(count_stmt).one() or 0)

    page_statement = statement.offset(offset).limit(size_n if paginate else limit)
    users = list(db.exec(page_statement).all())

    if not paginate:
        # Legacy bare-array response for existing callers/tests.
        return users

    return {
        **pagination_meta(total_count=total_count, page=page_n, page_size=size_n),
        "users": users,
    }


@router.post("/api/users", response_model=User, tags=["Users"])
def create_user_admin_only(
    payload: UserCreate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Admin-only: create a new user honoring the dialog's selected role."""
    require_admin(current_user)
    payload.role = _normalized_assignable_role(payload.role)

    normalized_email = str(payload.email).strip().lower()
    existing = db.exec(select(UserDB).where(func.lower(UserDB.email) == normalized_email)).first()
    if existing:
        if getattr(existing, "is_active", True) is False:
            existing.name = payload.name
            existing.role = payload.role
            existing.hashed_password = get_password_hash(payload.password)
            existing.is_active = True
            db.add(existing)
            db.commit()
            db.refresh(existing)
            log_activity(
                db,
                actor=current_user,
                category="user",
                action="USER_REACTIVATE",
                description=f"Reactivated user: {existing.email}",
                details={"target_user_id": existing.id, "target_email": existing.email, "role": existing.role, "is_active": existing.is_active},
            )
            return existing
        raise HTTPException(status_code=400, detail=MSG_EMAIL_ALREADY_REGISTERED)

    new_user = create_user(db, payload)
    new_user.is_active = True
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    log_activity(
        db,
        actor=current_user,
        category="user",
        action="USER_CREATE",
        description=f"Created user: {new_user.email}",
        details={"target_user_id": new_user.id, "target_email": new_user.email, "role": new_user.role, "is_active": new_user.is_active},
    )
    return new_user


@router.put("/api/users/{user_id}", response_model=User, tags=["Users"])
def update_user_admin_only(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    require_admin(current_user)
    user = db.get(UserDB, user_id)
    if not user:
        raise HTTPException(status_code=404, detail=MSG_USER_NOT_FOUND)

    if payload.email is not None:
        normalized_email = str(payload.email).strip().lower()
        collision = db.exec(
            select(UserDB).where(func.lower(UserDB.email) == normalized_email, UserDB.id != user_id)
        ).first()
        if collision:
            raise HTTPException(status_code=400, detail=MSG_EMAIL_ALREADY_REGISTERED)
        user.email = normalized_email

    if payload.name is not None:
        user.name = payload.name

    if payload.password is not None and str(payload.password).strip():
        user.hashed_password = get_password_hash(payload.password)

    if payload.role is not None:
        role = str(payload.role).strip().lower()
        allowed_roles = {"admin", "editor", "viewer"}
        if role not in allowed_roles:
            raise HTTPException(status_code=400, detail="Invalid role")
        user.role = role
    db.add(user)
    db.commit()
    db.refresh(user)

    changed_fields: List[str] = []
    try:
        changed_fields = list(payload.model_dump(exclude_unset=True).keys())
    except Exception:
        try:
            changed_fields = list(payload.dict(exclude_unset=True).keys())
        except Exception:
            changed_fields = []

    log_activity(
        db,
        actor=current_user,
        category="user",
        action="USER_UPDATE",
        description=f"Updated user: {user.email}",
        details={"target_user_id": user.id, "target_email": user.email, "changed_fields": changed_fields},
    )
    return user


@router.patch("/api/users/{user_id}/status", response_model=User, tags=["Users"])
def set_user_status_admin_only(
    user_id: int,
    payload: UserStatusUpdate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    require_admin(current_user)
    if current_user.id == user_id:
        raise HTTPException(status_code=400, detail="Cannot deactivate the currently logged-in admin")

    user = db.get(UserDB, user_id)
    if not user:
        raise HTTPException(status_code=404, detail=MSG_USER_NOT_FOUND)

    if payload.is_active is False:
        all_users = db.exec(select(UserDB)).all()
        still_active = [u for u in all_users if getattr(u, "is_active", True)]
        if len(still_active) <= 1:
            raise HTTPException(status_code=400, detail="Cannot deactivate the last active admin")

    user.is_active = payload.is_active
    db.add(user)
    db.commit()
    db.refresh(user)

    log_activity(
        db,
        actor=current_user,
        category="user",
        action="USER_STATUS_CHANGE",
        description=f"{'Activated' if user.is_active else 'Deactivated'} user: {user.email}",
        details={"target_user_id": user.id, "target_email": user.email, "is_active": user.is_active},
    )
    return user


@router.delete("/api/users/{user_id}", tags=["Users"])
def delete_user_admin_only(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    require_admin(current_user)
    if current_user.id == user_id:
        raise HTTPException(status_code=400, detail="Cannot delete the currently logged-in admin")

    user = db.get(UserDB, user_id)
    if not user:
        raise HTTPException(status_code=404, detail=MSG_USER_NOT_FOUND)

    all_users = db.exec(select(UserDB)).all()
    remaining_active = [u for u in all_users if getattr(u, "is_active", True) and u.id != user_id]
    if len(remaining_active) < 1:
        raise HTTPException(status_code=400, detail="Cannot delete the last active admin")

    user.is_active = False
    db.add(user)
    db.commit()
    log_activity(
        db,
        actor=current_user,
        category="user",
        action="USER_DEACTIVATE",
        description=f"Deactivated user: {user.email}",
        details={"target_user_id": user_id, "target_email": user.email, "is_active": user.is_active},
    )
    return {"success": True}


@router.post("/api/users/bulk-delete", tags=["Users"])
def bulk_delete_users_admin_only(
    payload: BulkDeleteUsersRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    require_admin(current_user)
    ids = set(payload.user_ids or [])
    if current_user.id in ids:
        raise HTTPException(status_code=400, detail="Cannot delete the currently logged-in admin")

    all_users = db.exec(select(UserDB)).all()
    remaining_active = [u for u in all_users if getattr(u, "is_active", True) and u.id not in ids]
    if len(remaining_active) < 1:
        raise HTTPException(status_code=400, detail="Cannot delete the last active admin")

    deleted = 0
    deleted_emails: List[str] = []
    for uid in ids:
        u = db.get(UserDB, int(uid))
        if u and getattr(u, "is_active", True):
            try:
                deleted_emails.append(u.email)
            except Exception:
                pass
            u.is_active = False
            db.add(u)
            deleted += 1
    db.commit()
    if deleted:
        log_activity(
            db,
            actor=current_user,
            category="user",
            action="USER_BULK_DEACTIVATE",
            description=f"Bulk deactivated {deleted} user(s)",
            details={"deactivated_count": deleted, "deactivated_emails": deleted_emails[:50]},
        )
    return {"success": True, "deleted": deleted}

# Helper function to format event data
def format_event_data(event: EventDB) -> Dict:
    """Format event data for API response"""
    return {
        "id": event.id, 
        "name": event.name, 
        "is_active": event.is_active,
        "Context": event.Context,
        "Adobe_Analytics_Name": event.Adobe_Analytics_Name,
        "Status": event.Status,
        "Platforms": event.Platforms,
        "Description": event.Description,
        "WhereWhenToSet": event.WhereWhenToSet,
        "SetExample": event.SetExample,
        "KeyNotes": event.KeyNotes,
        "Type": event.Type,
        "visibility": event.visibility,
        "tech_spec_trigger": event.tech_spec_trigger,
        "tech_spec_metric": event.tech_spec_metric,
        "tech_spec_dimension": event.tech_spec_dimension,
        "datalayer_trigger": event.datalayer_trigger,
        "datalayer_event_name": event.datalayer_event_name,
        "aep_xdm_path": event.aep_xdm_path,
        "datalayer_path": event.datalayer_path,
        "unique_event_recording": event.unique_event_recording,
        "event_scope": event.event_scope,
        "event_trigger_type": event.event_trigger_type
    }

def create_event_from_data(event: EventCreate) -> EventDB:
    """Create EventDB instance from EventCreate data"""
    return EventDB(
        name=event.name,
        is_active=event.is_active,
        Context=event.Context,
        Adobe_Analytics_Name=event.Adobe_Analytics_Name,
        Status=event.Status,
        Platforms=event.Platforms,
        Description=event.Description,
        WhereWhenToSet=event.WhereWhenToSet,
        SetExample=event.SetExample,
        KeyNotes=event.KeyNotes,
        Type=event.Type,
        visibility=event.visibility,
        tech_spec_trigger=event.tech_spec_trigger,
        tech_spec_metric=event.tech_spec_metric,
        tech_spec_dimension=event.tech_spec_dimension,
        datalayer_trigger=event.datalayer_trigger,
        datalayer_event_name=event.datalayer_event_name,
        aep_xdm_path=event.aep_xdm_path,
        datalayer_path=event.datalayer_path,
        unique_event_recording=event.unique_event_recording,
        event_scope=event.event_scope,
        event_trigger_type=event.event_trigger_type
    )

def update_event_fields(db_event: EventDB, event_update: EventUpdate):
    """Update event fields based on provided data"""
    field_mappings = [
        ('name', 'name'),
        ('is_active', 'is_active'),
        ('Context', 'Context'),
        ('Adobe_Analytics_Name', 'Adobe_Analytics_Name'),
        ('Status', 'Status'),
        ('Platforms', 'Platforms'),
        ('Description', 'Description'),
        ('WhereWhenToSet', 'WhereWhenToSet'),
        ('SetExample', 'SetExample'),
        ('KeyNotes', 'KeyNotes'),
        ('Type', 'Type'),
        ('visibility', 'visibility'),
        ('tech_spec_trigger', 'tech_spec_trigger'),
        ('tech_spec_metric', 'tech_spec_metric'),
        ('tech_spec_dimension', 'tech_spec_dimension'),
        ('datalayer_trigger', 'datalayer_trigger'),
        ('datalayer_event_name', 'datalayer_event_name'),
        ('aep_xdm_path', 'aep_xdm_path'),
        ('datalayer_path', 'datalayer_path'),
        ('unique_event_recording', 'unique_event_recording'),
        ('event_scope', 'event_scope'),
        ('event_trigger_type', 'event_trigger_type'),
    ]
    
    # Special handling for name field (check for duplicates)
    if event_update.name is not None and event_update.name != db_event.name:
        # This will be handled by the caller to avoid complexity
        db_event.name = event_update.name
    
    # Update other fields
    for update_field, db_field in field_mappings[1:]:  # Skip name as it's handled above
        update_value = getattr(event_update, update_field)
        if update_value is not None:
            setattr(db_event, db_field, update_value)

# Event Management endpoints
@router.get("/api/events", response_model=Dict, tags=["Events"])
def get_events(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all events with optional filtering"""
    statement = select(EventDB)
    
    if is_active is not None:
        statement = statement.where(EventDB.is_active == is_active)
    
    # Get total count first
    total_events = db.exec(statement).all()
    total_count = len(total_events)
    
    # Apply pagination
    statement = statement.offset(skip).limit(limit)
    events = db.exec(statement).all()
    
    return {
        "count": total_count,
        "data": [format_event_data(event) for event in events]
    }

@router.get("/api/events/{event_id}", response_model=Dict, tags=["Events"])
def get_event(event_id: int, db: Session = Depends(get_db)):
    """Get a specific event by ID"""
    event = db.get(EventDB, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail=EVENT_NOT_FOUND)
    
    return format_event_data(event)

@router.post("/api/events", response_model=Dict, status_code=201, tags=["Events"])
def create_event(event: EventCreate, db: Session = Depends(get_db)):
    """Create a new event"""
    if event.name:
        statement = select(EventDB).where(EventDB.name == event.name)
        existing_event = db.exec(statement).first()
        if existing_event:
            raise HTTPException(status_code=400, detail="Event with this name already exists")
    
    db_event = create_event_from_data(event)
    db.add(db_event)
    db.commit()
    db.refresh(db_event)
    
    return format_event_data(db_event)

@router.put("/api/events/{event_id}", response_model=Dict, tags=["Events"])
def update_event(event_id: int, event_update: EventUpdate, db: Session = Depends(get_db)):
    """Update an existing event"""
    db_event = db.get(EventDB, event_id)
    if db_event is None:
        raise HTTPException(status_code=404, detail=EVENT_NOT_FOUND)
    
    # Check for name duplication if name is being updated
    if event_update.name is not None and event_update.name != db_event.name:
        statement = select(EventDB).where(EventDB.name == event_update.name)
        existing_event = db.exec(statement).first()
        if existing_event:
            raise HTTPException(status_code=400, detail="Event with this name already exists")
    
    # Update fields using helper function
    update_event_fields(db_event, event_update)
    
    db.add(db_event)
    db.commit()
    db.refresh(db_event)
    
    return format_event_data(db_event)

@router.delete("/api/events/{event_id}", response_model=Dict, tags=["Events"])
def delete_event(event_id: int, db: Session = Depends(get_db)):
    """Delete an event"""
    db_event = db.get(EventDB, event_id)
    if db_event is None:
        raise HTTPException(status_code=404, detail=EVENT_NOT_FOUND)
    
    db.delete(db_event)
    db.commit()
    
    return {"message": "Event deleted successfully"}

# Goals Management endpoints
@router.get("/api/goals", response_model=Dict, tags=["Goals"])
def get_goals(db: Session = Depends(get_db)):
    """Get all goals"""
    statement = select(GoalDB)
    goals = db.exec(statement).all()
    return {
        "count": len(goals),
        "data": [{"id": goal.id, "name": goal.name, "is_active": goal.is_active} for goal in goals]
    }

@router.get("/api/goals/{goal_id}", response_model=Dict, tags=["Goals"])
def get_goal(goal_id: int, db: Session = Depends(get_db)):
    """Get a specific goal by ID"""
    goal = db.get(GoalDB, goal_id)
    if goal is None:
        raise HTTPException(status_code=404, detail=GOAL_NOT_FOUND)
    
    return {"id": goal.id, "name": goal.name, "is_active": goal.is_active}

@router.post("/api/goals", response_model=Dict, status_code=201, tags=["Goals"])
def create_goal(goal: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new goal"""
    db_goal = GoalDB(name=goal.name, is_active=goal.is_active)
    
    db.add(db_goal)
    db.commit()
    db.refresh(db_goal)
    
    return {"id": db_goal.id, "name": db_goal.name, "is_active": db_goal.is_active}

@router.put("/api/goals/{goal_id}", response_model=Dict, tags=["Goals"])
def update_goal(goal_id: int, goal_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing goal"""
    db_goal = db.get(GoalDB, goal_id)
    if db_goal is None:
        raise HTTPException(status_code=404, detail=GOAL_NOT_FOUND)
    
    # Update fields if provided
    if goal_update.name is not None:
        db_goal.name = goal_update.name
    if goal_update.is_active is not None:
        db_goal.is_active = goal_update.is_active
    
    db.add(db_goal)
    db.commit()
    db.refresh(db_goal)
    
    return {"id": db_goal.id, "name": db_goal.name, "is_active": db_goal.is_active}

@router.delete("/api/goals/{goal_id}", response_model=Dict, tags=["Goals"])
def delete_goal(goal_id: int, db: Session = Depends(get_db)):
    """Delete a goal"""
    db_goal = db.get(GoalDB, goal_id)
    if db_goal is None:
        raise HTTPException(status_code=404, detail=GOAL_NOT_FOUND)
    
    db.delete(db_goal)
    db.commit()
    
    return {"message": "Goal deleted successfully"}

# KPI Management endpoints
@router.get("/api/kpi-categories", response_model=Dict, tags=["KPIs"])
def get_kpi_categories(db: Session = Depends(get_db)):
    """Get all KPI categories"""
    statement = select(KpiCategoryDB)
    categories = db.exec(statement).all()
    return {
        "count": len(categories),
        "data": [{"id": cat.id, "name": cat.name, "is_active": cat.is_active} for cat in categories]
    }

@router.get("/api/kpi-categories/{category_id}", response_model=Dict, tags=["KPIs"])
def get_kpi_category(category_id: int, db: Session = Depends(get_db)):
    """Get a specific KPI category by ID"""
    category = db.get(KpiCategoryDB, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail=KPI_CATEGORY_NOT_FOUND)
    
    return {"id": category.id, "name": category.name, "is_active": category.is_active}

@router.post("/api/kpi-categories", response_model=Dict, status_code=201, tags=["KPIs"])
def create_kpi_category(category: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new KPI category"""
    db_category = KpiCategoryDB(name=category.name, is_active=category.is_active)
    
    db.add(db_category)
    db.commit()
    db.refresh(db_category)
    
    return {"id": db_category.id, "name": db_category.name, "is_active": db_category.is_active}

@router.put("/api/kpi-categories/{category_id}", response_model=Dict, tags=["KPIs"])
def update_kpi_category(category_id: int, category_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing KPI category"""
    db_category = db.get(KpiCategoryDB, category_id)
    if db_category is None:
        raise HTTPException(status_code=404, detail=KPI_CATEGORY_NOT_FOUND)
    
    # Update fields if provided
    if category_update.name is not None:
        db_category.name = category_update.name
    if category_update.is_active is not None:
        db_category.is_active = category_update.is_active
    
    db.add(db_category)
    db.commit()
    db.refresh(db_category)
    
    return {"id": db_category.id, "name": db_category.name, "is_active": db_category.is_active}

@router.delete("/api/kpi-categories/{category_id}", response_model=Dict, tags=["KPIs"])
def delete_kpi_category(category_id: int, db: Session = Depends(get_db)):
    """Delete a KPI category"""
    db_category = db.get(KpiCategoryDB, category_id)
    if db_category is None:
        raise HTTPException(status_code=404, detail=KPI_CATEGORY_NOT_FOUND)
    
    db.delete(db_category)
    db.commit()
    
    return {"message": "KPI category deleted successfully"}

@router.get("/api/kpis", response_model=Dict, tags=["KPIs"])
def get_kpis(db: Session = Depends(get_db)):
    """Get all KPIs"""
    statement = select(KpiDB)
    kpis = db.exec(statement).all()
    return {
        "count": len(kpis),
        "data": [{"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active} for kpi in kpis]
    }

@router.get("/api/kpis/{kpi_id}", response_model=Dict, tags=["KPIs"])
def get_kpi(kpi_id: int, db: Session = Depends(get_db)):
    """Get a specific KPI by ID"""
    kpi = db.get(KpiDB, kpi_id)
    if kpi is None:
        raise HTTPException(status_code=404, detail=KPI_NOT_FOUND)
    
    return {"id": kpi.id, "name": kpi.name, "is_active": kpi.is_active}

@router.post("/api/kpis", response_model=Dict, status_code=201, tags=["KPIs"])
def create_kpi(kpi: CategoryCreate, db: Session = Depends(get_db)):
    """Create a new KPI"""
    db_kpi = KpiDB(name=kpi.name, is_active=kpi.is_active)
    
    db.add(db_kpi)
    db.commit()
    db.refresh(db_kpi)
    
    return {"id": db_kpi.id, "name": db_kpi.name, "is_active": db_kpi.is_active}

@router.put("/api/kpis/{kpi_id}", response_model=Dict, tags=["KPIs"])
def update_kpi(kpi_id: int, kpi_update: CategoryUpdate, db: Session = Depends(get_db)):
    """Update an existing KPI"""
    db_kpi = db.get(KpiDB, kpi_id)
    if db_kpi is None:
        raise HTTPException(status_code=404, detail=KPI_NOT_FOUND)
    
    # Update fields if provided
    if kpi_update.name is not None:
        db_kpi.name = kpi_update.name
    if kpi_update.is_active is not None:
        db_kpi.is_active = kpi_update.is_active
    
    db.add(db_kpi)
    db.commit()
    db.refresh(db_kpi)
    
    return {"id": db_kpi.id, "name": db_kpi.name, "is_active": db_kpi.is_active}

@router.delete("/api/kpis/{kpi_id}", response_model=Dict, tags=["KPIs"])
def delete_kpi(kpi_id: int, db: Session = Depends(get_db)):
    """Delete a KPI"""
    db_kpi = db.get(KpiDB, kpi_id)
    if db_kpi is None:
        raise HTTPException(status_code=404, detail=KPI_NOT_FOUND)
    
    db.delete(db_kpi)
    db.commit()
    
    return {"message": "KPI deleted successfully"}

# Analytics Configuration endpoints
@router.get("/api/evars", response_model=Dict, tags=["Analytics Configuration"])
def get_evars(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all evars with optional filtering"""
    statement = select(EvarDB)
    
    if is_active is not None:
        statement = statement.where(EvarDB.is_active == is_active)
    
    # Get total count first
    total_evars = db.exec(statement).all()
    total_count = len(total_evars)
    
    # Apply pagination
    statement = statement.offset(skip).limit(limit)
    evars = db.exec(statement).all()
    
    return {
        "count": total_count,
        "data": [{
            "id": evar.id,
            "name": evar.name,
            "is_active": evar.is_active           
        } for evar in evars]
    }

@router.get("/api/props", response_model=Dict, tags=["Analytics Configuration"])
def get_properties(
    is_active: Optional[bool] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all properties with optional filtering"""
    statement = select(PropertyDB)
    
    if is_active is not None:
        statement = statement.where(PropertyDB.is_active == is_active)
    
    # Get total count first
    total_properties = db.exec(statement).all()
    total_count = len(total_properties)
    
    # Apply pagination
    statement = statement.offset(skip).limit(limit)
    properties = db.exec(statement).all()
    
    return {
        "count": total_count,
        "data": [{
            "id": prop.id,
            "name": prop.name,
            "is_active": prop.is_active
        } for prop in properties]
    }
    
def _dashboard_owner_filter(current_user: UserDB) -> Optional[str]:
    """Owner email filter for dashboard aggregates (admins see all)."""
    return None if _is_admin_user(current_user) else current_user.email


@router.get("/api/dashboard-counts", response_model=Dict, tags=["Dashboard"])
def get_dashboard_counts(
    db: Session = Depends(get_db_readonly),
    current_user: UserDB = Depends(get_current_user),
):
    from db.query.dashboard_queries import get_dashboard_counts as _get_dashboard_counts

    return _get_dashboard_counts(db, owner=_dashboard_owner_filter(current_user))

@router.get("/api/dashboard/deploy-status/configurations", response_model=Dict, tags=["Dashboard"])
def get_deploy_status_configurations_count(
    db: Session = Depends(get_db_readonly),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Get the count of completed configurations for the Deploy Status section.
    
    Logic:
    - Joins autotag_configure and project_complete_details tables on project_id
    - Filters for is_active = 1 on both tables
    - Checks auto_tag_status = "completed" in autotag_configure table
    - Returns the total count as configurations_count
    """
    try:
        from db.query.dashboard_queries import count_completed_deploy_configurations

        return {
            "configurations_count": count_completed_deploy_configurations(
                db, owner=_dashboard_owner_filter(current_user)
            )
        }
        
    except Exception as e:
        logger.error(f"Error getting deploy status configurations count: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )

@router.get("/api/dashboard/autotag-stats", response_model=Dict, tags=["Dashboard"])
def get_autotag_statistics(
    db: Session = Depends(get_db_readonly),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Get autotag statistics for the dashboard.
    
    Logic:
    - Auto Tags Initiated: active projects with xdr_status == 100
    - Successful Integrations: active projects with xdr_status == 100 and tagxpert_status == 100
    - Integration Errors: distinct projects with failed autotag_configure rows
      (joined to active project_complete_details + active projects)
    """
    try:
        from db.query.dashboard_queries import get_autotag_statistics as _get_autotag_statistics

        return _get_autotag_statistics(db, owner=_dashboard_owner_filter(current_user))
        
    except Exception as e:
        logger.error(f"Error getting autotag statistics: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )

@router.get("/api/dashboard/xrapper/validated-projects", response_model=Dict, tags=["Dashboard"])
def get_xrapper_validated_projects_count(
    db: Session = Depends(get_db_readonly),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Get the count of unique projects validated by xrapper (successful integrations).
    """
    try:
        from db.query.dashboard_queries import get_xrapper_validated_counts

        return get_xrapper_validated_counts(db, owner=_dashboard_owner_filter(current_user))
    except Exception as e:
        logger.error(f"Error getting xrapper validated projects count: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )

def validate_project_details(project_details: Dict) -> Dict:
    """Validate and ensure project details have required structure"""
    if not isinstance(project_details, dict):
        logger.warning(f"Warning: project_details is not a dictionary: {type(project_details)}")
        project_details = {}
    
    # Ensure goals is a list
    if "goals" not in project_details or not isinstance(project_details.get("goals"), list):
        logger.warning(f"Warning: goals is missing or not a list: {project_details.get('goals')}")
        project_details["goals"] = []
    
    return project_details

def generate_config_content(project_details: Dict, autotag_form: Dict) -> str:
    """Generate configuration file content"""
    return f"""# Configuration example for testing the FastAPI service
# Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

# Sample Project Complete Details JSON Structure (from frontend)
SAMPLE_XDR_CONFIG = {json.dumps(project_details, indent=4, default=str)}

# Sample Autotag Form Fields (from frontend autotag configuration)
SAMPLE_CREDENTIALS = {json.dumps(autotag_form, indent=4, default=str)}
"""

def write_config_file(config_content: str):
    """Write configuration content to file"""
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts", "config_example.py")
    logger.debug(f"Writing to config file at: {config_path}")
    with open(config_path, "w", encoding="utf-8") as f:
        f.write(config_content)

@router.post("/api/config/save", 
             response_model=Dict[str, Any],
             responses={
                 200: {"description": "Config saved successfully"},
                 500: {"description": "Error saving config"}
             })
async def save_config_file(request: Request):
    """
    Save project details and autotag form data to config_example.py
    Refactored to reduce cognitive complexity
    """
    try:
        # Get the request data
        data = await request.json()
        
        # Extract project details and autotag form data
        project_details = data.get("project_details", {})
        autotag_form = data.get("autotag_form", {})
        
        # Log the received data for debugging
        logger.debug(f"Received project details: {json.dumps(project_details, indent=2)}")
        logger.debug(f"Received autotag form: {json.dumps(autotag_form, indent=2)}")
        
        # Validate and ensure the project_details has the required structure
        project_details = validate_project_details(project_details)
            
        # Generate the config file content
        config_content = generate_config_content(project_details, autotag_form)
        
        # Write to the config file
        write_config_file(config_content)
        
        logger.info("Config file updated successfully")
        
        return {
            "status": "success",
            "message": "Config file updated successfully",
            "timestamp": utc_now().isoformat()
        }
        
    except Exception as e:
        # Log the error
        logger.error(f"Error saving config: {str(e)}")
        traceback_str = traceback.format_exc()
        logger.error(f"Traceback: {traceback_str}")
        
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save config file: {str(e)}"
        )

# Audit Management endpoints
@router.get("/api/audits", response_model=Dict, tags=["Audits"])
def get_audits(
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all audits with optional filtering"""
    from db.query.audit_queries import list_audits

    audits, total_count = list_audits(
        db, project_id=project_id, status=status, skip=skip, limit=limit
    )
    
    return {
        "count": total_count,
        "data": [{
            "id": audit.id,
            "project_id": audit.project_id,
            "project_name": audit.project_name,
            "analytics_tool": audit.analytics_tool,
            "platform": audit.platform,
            "audit_date": audit.audit_date.isoformat() if audit.audit_date else None,
            "tag_health": audit.tag_health,
            "status": audit.status,
            "created_date": audit.created_date.isoformat(),
            "updated_date": audit.updated_date.isoformat() if audit.updated_date else None
        } for audit in audits]
    }

@router.get("/api/audits/{audit_id}", response_model=Dict, tags=["Audits"])
def get_audit(audit_id: int, db: Session = Depends(get_db)):
    """Get a specific audit by ID"""
    audit = db.get(AuditDB, audit_id)
    if audit is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)
    
    return {
        "id": audit.id,
        "project_id": audit.project_id,
        "project_name": audit.project_name,
        "analytics_tool": audit.analytics_tool,
        "platform": audit.platform,
        "audit_date": audit.audit_date.isoformat() if audit.audit_date else None,
        "tag_health": audit.tag_health,
        "status": audit.status,
        "created_date": audit.created_date.isoformat(),
        "updated_date": audit.updated_date.isoformat() if audit.updated_date else None
    }

@router.post("/api/audits", response_model=Dict, status_code=201, tags=["Audits"])
def create_audit(
    audit: AuditCreate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Create a new audit"""
    require_audit_operator(current_user)
    # Verify project exists
    project = db.get(ProjectDB, audit.project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
    
    # Set project_name from project if not provided
    project_name = audit.project_name or project.title
    
    db_audit = AuditDB(
        project_id=audit.project_id,
        project_name=project_name,
        analytics_tool=audit.analytics_tool,
        platform=audit.platform,
        audit_date=audit.audit_date,
        tag_health=audit.tag_health,
        status=audit.status
    )
    
    db.add(db_audit)
    db.commit()
    db.refresh(db_audit)
    
    return {
        "id": db_audit.id,
        "project_id": db_audit.project_id,
        "project_name": db_audit.project_name,
        "analytics_tool": db_audit.analytics_tool,
        "platform": db_audit.platform,
        "audit_date": db_audit.audit_date.isoformat() if db_audit.audit_date else None,
        "tag_health": db_audit.tag_health,
        "status": db_audit.status,
        "created_date": db_audit.created_date.isoformat(),
        "updated_date": db_audit.updated_date.isoformat() if db_audit.updated_date else None
    }

@router.put("/api/audits/{audit_id}", response_model=Dict, tags=["Audits"])
def update_audit(
    audit_id: int,
    audit_update: AuditUpdate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Update an existing audit"""
    deny_viewer_write(current_user)
    db_audit = db.get(AuditDB, audit_id)
    if db_audit is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)
    
    # Update fields if provided
    if audit_update.project_id is not None:
        # Verify new project exists
        project = db.get(ProjectDB, audit_update.project_id)
        if project is None:
            raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
        db_audit.project_id = audit_update.project_id
    
    if audit_update.project_name is not None:
        db_audit.project_name = audit_update.project_name
    if audit_update.analytics_tool is not None:
        db_audit.analytics_tool = audit_update.analytics_tool
    if audit_update.platform is not None:
        db_audit.platform = audit_update.platform
    if audit_update.audit_date is not None:
        db_audit.audit_date = audit_update.audit_date
    if audit_update.tag_health is not None:
        db_audit.tag_health = audit_update.tag_health
    if audit_update.status is not None:
        db_audit.status = audit_update.status
    
    # Update the updated_date
    db_audit.updated_date = utc_now()
    
    db.add(db_audit)
    db.commit()
    db.refresh(db_audit)
    
    return {
        "id": db_audit.id,
        "project_id": db_audit.project_id,
        "project_name": db_audit.project_name,
        "analytics_tool": db_audit.analytics_tool,
        "platform": db_audit.platform,
        "audit_date": db_audit.audit_date.isoformat() if db_audit.audit_date else None,
        "tag_health": db_audit.tag_health,
        "status": db_audit.status,
        "created_date": db_audit.created_date.isoformat(),
        "updated_date": db_audit.updated_date.isoformat() if db_audit.updated_date else None
    }

@router.delete("/api/audits/{audit_id}", response_model=Dict, tags=["Audits"])
def delete_audit(
    audit_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Delete an audit"""
    deny_viewer_write(current_user)
    db_audit = db.get(AuditDB, audit_id)
    if db_audit is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)
    
    db.delete(db_audit)
    db.commit()
    
    return {"message": "Audit deleted successfully"}

@router.get("/api/projects/{project_id}/audits", response_model=Dict, tags=["Audits"])
def get_project_audits(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Get all audits for a specific project"""
    # Verify project exists
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)

    assert_project_read_access(project, current_user)

    statement = select(AuditDB).where(AuditDB.project_id == project_id).order_by(desc(AuditDB.created_date))
    audits = db.exec(statement).all()
    
    return {
        "project_id": project_id,
        "project_name": project.title,
        "count": len(audits),
        "audits": [{
            "id": audit.id,
            "project_id": audit.project_id,
            "project_name": audit.project_name,
            "analytics_tool": audit.analytics_tool,
            "platform": audit.platform,
            "audit_date": audit.audit_date.isoformat() if audit.audit_date else None,
            "tag_health": audit.tag_health,
            "status": audit.status,
            "created_date": audit.created_date.isoformat(),
            "updated_date": audit.updated_date.isoformat() if audit.updated_date else None
        } for audit in audits]
    }


# ============================================================================
# Audit Controller (Scheduler) Endpoints
# ============================================================================

@router.post("/api/audit-schedules", response_model=Dict, status_code=201, tags=["AuditSchedules"])
def create_audit_schedule(
    payload: AuditScheduleCreate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    require_audit_operator(current_user)
    _ensure_audit_schedule_schema(db)

    from core.audit.schedule_crud import (
        compute_create_next_run_at,
        log_schedule_crud,
        require_schedule_scan_type,
        serialize_schedule_detail,
    )

    project = db.get(ProjectDB, payload.project_id)
    if not project or not project.is_active:
        raise HTTPException(status_code=404, detail="Project not found or inactive")
    assert_project_read_access(project, current_user)

    if payload.schedule_type not in {"once", "interval_days"}:
        raise HTTPException(status_code=400, detail="schedule_type must be one of: once, interval_days")
    if payload.schedule_type == "once" and not payload.run_at:
        raise HTTPException(status_code=400, detail="run_at is required for once schedule")
    if payload.schedule_type == "interval_days" and (not payload.interval_days or payload.interval_days < 1):
        raise HTTPException(status_code=400, detail="interval_days must be >= 1 for interval_days schedule")

    try:
        scan_type_value = require_schedule_scan_type(payload.scan_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    from core.audit.depth_limits import (
        normalize_audit_depth,
        normalize_target_url_list,
        validate_audit_depth_value,
    )

    depth_error = validate_audit_depth_value(payload.audit_depth)
    if depth_error:
        raise HTTPException(status_code=422, detail=depth_error)

    now_utc = utc_now()
    if payload.run_at is not None:
        run_at_utc = payload.run_at.astimezone(timezone.utc) if payload.run_at.tzinfo else payload.run_at.replace(tzinfo=timezone.utc)
        if run_at_utc < now_utc:
            raise HTTPException(status_code=400, detail="run_at cannot be in the past")

    next_run_at = compute_create_next_run_at(
        schedule_type=payload.schedule_type,
        run_at=payload.run_at,
        now=now_utc,
    )

    normalized_target_urls = normalize_target_url_list(payload.target_urls)
    audit_depth_value = normalize_audit_depth(payload.audit_depth or "single")
    if normalized_target_urls and audit_depth_value not in {"single", "all"} and not str(
        audit_depth_value
    ).isdigit():
        # Explicit list + tier depth is ambiguous: list is authoritative; depth only
        # sizes crawl expansion when the list is smaller than the tier.
        logger.warning(
            "Schedule create: explicit target_urls (%s) with tier audit_depth=%s; "
            "explicit list is authoritative (depth sizes expansion only)",
            len(normalized_target_urls),
            audit_depth_value,
        )

    from core.audit.scheduler import _normalize_schedule_audit_type

    audit_type_value = _normalize_schedule_audit_type(payload.audit_type)
    schedule = AuditScheduleDB(
        project_id=payload.project_id,
        target_url=payload.target_url.strip(),
        target_urls_json=normalized_target_urls,
        # Same ids as Manual Diagnose: launch | gtm | aep_websdk
        audit_type=audit_type_value,
        audit_depth=audit_depth_value,
        scan_type=scan_type_value,
        interaction_scope=(
            [str(k).strip() for k in (payload.interaction_scope or []) if str(k).strip()]
            or None
        ),
        schedule_type=payload.schedule_type,
        run_at=payload.run_at,
        interval_days=payload.interval_days,
        next_run_at=next_run_at,
        is_active=True,
        last_status="scheduled",
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)

    log_activity(
        db,
        actor=current_user,
        category="audit",
        action="AUDIT_SCHEDULE_CREATE",
        description=f"Created audit schedule for project {payload.project_id}",
        details={
            "schedule_id": schedule.id,
            "project_id": payload.project_id,
            "schedule_type": payload.schedule_type,
            "scan_type": scan_type_value,
        },
    )
    log_schedule_crud(
        "schedule_create",
        operation="create",
        schedule_id=schedule.id,
        project_id=schedule.project_id,
        platform=audit_type_value,
        scan_type=scan_type_value,
        status="scheduled",
        database_operation="INSERT",
        execution_source="UI",
        next_run_at=schedule.next_run_at,
    )

    return serialize_schedule_detail(schedule)


@router.get("/api/audit-schedules", response_model=Dict, tags=["AuditSchedules"])
def list_all_audit_schedules(
    include_inactive: bool = True,
    status: str = "all",
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """List schedules across projects the current user can access."""
    import time

    started = time.perf_counter()
    role = _schedule_list_role(current_user)
    try:
        t0 = time.perf_counter()
        _ensure_audit_schedule_schema(db)
        ms_schema = (time.perf_counter() - t0) * 1000

        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 50
        if page_size > 200:
            page_size = 200

        active_flag = _resolve_schedule_active_flag(include_inactive, status)
        owner_email = _schedule_owner_email_filter(current_user)
        if role == "editor" and not owner_email:
            duration_ms = (time.perf_counter() - started) * 1000
            logger.info(
                "AUDIT_SCHEDULES_OK role=%s page=%s page_size=%s count=0 returned=0 "
                "reconcile_candidates=0 ms_schema=%.1f ms_query=0.0 ms_names=0.0 "
                "ms_reconcile=0.0 duration_ms=%.1f",
                role,
                page,
                page_size,
                ms_schema,
                duration_ms,
            )
            return {
                "count": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 1,
                "schedules": [],
            }

        from db.query.audit_queries import (
            count_audit_schedules,
            list_audit_schedules_page,
        )

        t1 = time.perf_counter()
        total_count = count_audit_schedules(
            db,
            owner_email=owner_email,
            is_active=active_flag,
        )
        offset = (page - 1) * page_size
        schedules = list_audit_schedules_page(
            db,
            owner_email=owner_email,
            is_active=active_flag,
            offset=offset,
            limit=page_size,
        )
        ms_query = (time.perf_counter() - t1) * 1000

        t2 = time.perf_counter()
        page_project_ids = list(
            dict.fromkeys(int(s.project_id) for s in schedules if s.project_id is not None)
        )
        project_name_by_id = _project_names_for_schedule_ids(db, page_project_ids)
        ms_names = (time.perf_counter() - t2) * 1000

        reconcile_candidates = sum(
            1
            for s in schedules
            if str(getattr(s, "last_status", "") or "").strip().lower()
            in _SCHEDULE_RUNNING_LIKE
            and str(getattr(s, "last_audit_session_id", "") or "").strip()
        )
        t3 = time.perf_counter()
        resolved_schedule_status = _reconcile_schedule_statuses(db, schedules)
        ms_reconcile = (time.perf_counter() - t3) * 1000
        total_pages = max(1, (total_count + page_size - 1) // page_size)
        duration_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "AUDIT_SCHEDULES_OK role=%s page=%s page_size=%s count=%s returned=%s "
            "reconcile_candidates=%s ms_schema=%.1f ms_query=%.1f ms_names=%.1f "
            "ms_reconcile=%.1f duration_ms=%.1f",
            role,
            page,
            page_size,
            total_count,
            len(schedules),
            reconcile_candidates,
            ms_schema,
            ms_query,
            ms_names,
            ms_reconcile,
            duration_ms,
        )
        from core.audit.schedule_crud import log_schedule_crud

        log_schedule_crud(
            "schedule_read",
            operation="read",
            status="ok",
            database_operation="SELECT",
            execution_source="UI",
            count=total_count,
        )
        return {
            "count": total_count,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "schedules": [
                _serialize_schedule_list_item(
                    s,
                    resolved=resolved_schedule_status,
                    project_name=project_name_by_id.get(
                        int(s.project_id), f"Project {s.project_id}"
                    ),
                )
                for s in schedules
            ],
        }
    except Exception as exc:
        duration_ms = (time.perf_counter() - started) * 1000
        logger.warning(
            "AUDIT_SCHEDULES_FAIL role=%s duration_ms=%.1f error=%s",
            role,
            duration_ms,
            exc,
        )
        raise


@router.get("/api/projects/{project_id}/audit-schedules", response_model=Dict, tags=["AuditSchedules"])
def list_project_audit_schedules(
    project_id: int,
    include_inactive: bool = False,
    status: str = "all",
    page: int = 1,
    page_size: int = 10,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    import time

    started = time.perf_counter()
    try:
        _ensure_audit_schedule_schema(db)

        project = db.get(ProjectDB, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
        assert_project_read_access(project, current_user)

        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 10
        if page_size > 100:
            page_size = 100

        from db.query.audit_queries import (
            count_audit_schedules,
            list_audit_schedules_page,
        )

        active_flag = _resolve_schedule_active_flag(include_inactive, status)
        total_count = count_audit_schedules(
            db, project_id=project_id, is_active=active_flag
        )
        offset = (page - 1) * page_size
        schedules = list_audit_schedules_page(
            db,
            project_id=project_id,
            is_active=active_flag,
            offset=offset,
            limit=page_size,
        )
        resolved_schedule_status = _reconcile_schedule_statuses(db, schedules)
        total_pages = max(1, (total_count + page_size - 1) // page_size)
        duration_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "AUDIT_SCHEDULES_PROJECT_OK project_id=%s page=%s page_size=%s "
            "count=%s returned=%s duration_ms=%.1f",
            project_id,
            page,
            page_size,
            total_count,
            len(schedules),
            duration_ms,
        )
        from core.audit.schedule_crud import log_schedule_crud

        log_schedule_crud(
            "schedule_read",
            operation="read",
            project_id=project_id,
            status="ok",
            database_operation="SELECT",
            execution_source="UI",
            count=total_count,
        )
        return {
            "project_id": project_id,
            "count": total_count,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "schedules": [
                _serialize_schedule_list_item(s, resolved=resolved_schedule_status)
                for s in schedules
            ],
        }
    except HTTPException:
        raise
    except Exception as exc:
        duration_ms = (time.perf_counter() - started) * 1000
        logger.warning(
            "AUDIT_SCHEDULES_PROJECT_FAIL project_id=%s duration_ms=%.1f error=%s",
            project_id,
            duration_ms,
            exc,
        )
        raise


def _apply_audit_schedule_update_fields(
    schedule: AuditScheduleDB,
    payload: AuditScheduleUpdate,
    schedule_id: int,
) -> None:
    """Apply non-timing field patches onto ``schedule`` (mutates in place)."""
    if payload.target_url is not None:
        schedule.target_url = payload.target_url.strip()
    if payload.target_urls is not None:
        from core.audit.depth_limits import normalize_target_url_list

        schedule.target_urls_json = normalize_target_url_list(payload.target_urls) or []
    if payload.audit_type is not None:
        from core.audit.scheduler import _normalize_schedule_audit_type

        schedule.audit_type = _normalize_schedule_audit_type(payload.audit_type)
    if payload.audit_depth is not None:
        from core.audit.depth_limits import (
            normalize_audit_depth,
            validate_audit_depth_value,
        )

        depth_error = validate_audit_depth_value(payload.audit_depth)
        if depth_error:
            raise HTTPException(status_code=422, detail=depth_error)
        schedule.audit_depth = normalize_audit_depth(payload.audit_depth)
        effective_urls = schedule.target_urls_json or []
        if effective_urls and schedule.audit_depth not in {"single", "all"} and not str(
            schedule.audit_depth
        ).isdigit():
            logger.warning(
                "Schedule update id=%s: explicit target_urls (%s) with tier audit_depth=%s; "
                "explicit list is authoritative",
                schedule_id,
                len(effective_urls),
                schedule.audit_depth,
            )
    if payload.scan_type is not None:
        from core.audit.schedule_crud import normalize_scan_type_for_update

        try:
            schedule.scan_type = normalize_scan_type_for_update(payload.scan_type)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.interaction_scope is not None:
        cleaned_scope = [
            str(k).strip() for k in payload.interaction_scope if str(k).strip()
        ]
        schedule.interaction_scope = cleaned_scope or None
    if payload.schedule_type is not None:
        if payload.schedule_type not in {"once", "interval_days"}:
            raise HTTPException(
                status_code=400,
                detail="schedule_type must be one of: once, interval_days",
            )
        schedule.schedule_type = payload.schedule_type
    if payload.run_at is not None:
        schedule.run_at = payload.run_at
    if payload.interval_days is not None:
        schedule.interval_days = payload.interval_days
    if payload.is_active is not None:
        schedule.is_active = payload.is_active


def summarize_schedule_field_changes(
    before: Dict[str, Any], schedule: AuditScheduleDB
) -> List[str]:
    from core.audit.schedule_crud import summarize_schedule_updates

    return summarize_schedule_updates(
        before=before, after=_schedule_snapshot_for_diff(schedule)
    )


def _soft_deactivate_audit_schedule(
    db: Session,
    schedule: AuditScheduleDB,
    *,
    current_user: UserDB,
) -> Dict[str, Any]:
    """Soft-delete: ``is_active=false``; never deletes Website Audit Results."""
    from core.audit.schedule_crud import (
        compute_update_next_run_at,
        log_schedule_crud,
        serialize_schedule_detail,
    )

    before = _schedule_snapshot_for_diff(schedule)
    schedule.is_active = False
    _cancel_running_audit_for_stopped_schedule(db, schedule)
    schedule.last_status = "cancelled"
    try:
        schedule.next_run_at = compute_update_next_run_at(
            schedule_type=schedule.schedule_type,
            is_active=False,
            run_at=schedule.run_at,
            interval_days=schedule.interval_days,
            existing_next_run_at=schedule.next_run_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    schedule.updated_date = utc_now()
    db.add(schedule)
    db.commit()
    db.refresh(schedule)

    log_activity(
        db,
        actor=current_user,
        category="audit",
        action="AUDIT_SCHEDULE_DEACTIVATE",
        description=f"Soft-deleted (deactivated) audit schedule {schedule.id}",
        details={"schedule_id": schedule.id, "project_id": schedule.project_id},
    )
    log_schedule_crud(
        "schedule_deactivate",
        operation="delete",
        schedule_id=schedule.id,
        project_id=schedule.project_id,
        platform=schedule.audit_type,
        scan_type=getattr(schedule, "scan_type", None),
        status="inactive",
        database_operation="UPDATE",
        execution_source="UI",
        changed_fields=summarize_schedule_field_changes(before, schedule),
        next_run_at=schedule.next_run_at,
    )
    return serialize_schedule_detail(schedule)


@router.put("/api/audit-schedules/{schedule_id}", response_model=Dict, tags=["AuditSchedules"])
def update_audit_schedule(
    schedule_id: int,
    payload: AuditScheduleUpdate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    require_audit_operator(current_user)
    _ensure_audit_schedule_schema(db)

    from core.audit.schedule_crud import (
        compute_update_next_run_at,
        log_schedule_crud,
        serialize_schedule_detail,
    )

    schedule = db.get(AuditScheduleDB, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Audit schedule not found")

    project = db.get(ProjectDB, schedule.project_id)
    if project is not None:
        assert_project_read_access(project, current_user)

    stopping_schedule = payload.is_active is False
    before = _schedule_snapshot_for_diff(schedule)

    _apply_audit_schedule_update_fields(schedule, payload, schedule_id)

    now_utc = utc_now()
    # Allow deactivating/stopping schedules even when their run_at is in the past.
    # Past-time validation is only relevant for active schedules.
    if schedule.is_active and schedule.run_at is not None:
        run_at_utc = (
            schedule.run_at.astimezone(timezone.utc)
            if schedule.run_at.tzinfo
            else schedule.run_at.replace(tzinfo=timezone.utc)
        )
        if run_at_utc < now_utc:
            raise HTTPException(status_code=400, detail="run_at cannot be in the past")

    try:
        schedule.next_run_at = compute_update_next_run_at(
            schedule_type=schedule.schedule_type,
            is_active=bool(schedule.is_active),
            run_at=schedule.run_at,
            interval_days=schedule.interval_days,
            existing_next_run_at=schedule.next_run_at,
            now=now_utc,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if stopping_schedule:
        _cancel_running_audit_for_stopped_schedule(db, schedule)
        schedule.last_status = "cancelled"

    schedule.updated_date = utc_now()
    db.add(schedule)
    db.commit()
    db.refresh(schedule)

    changed = summarize_schedule_field_changes(before, schedule)
    log_activity(
        db,
        actor=current_user,
        category="audit",
        action=(
            "AUDIT_SCHEDULE_DEACTIVATE" if stopping_schedule else "AUDIT_SCHEDULE_UPDATE"
        ),
        description=(
            f"Soft-deleted (deactivated) audit schedule {schedule_id}"
            if stopping_schedule
            else f"Updated audit schedule {schedule_id}"
        ),
        details={"schedule_id": schedule_id, "project_id": schedule.project_id},
    )
    if stopping_schedule:
        log_schedule_crud(
            "schedule_deactivate",
            operation="delete",
            schedule_id=schedule.id,
            project_id=schedule.project_id,
            platform=schedule.audit_type,
            scan_type=getattr(schedule, "scan_type", None),
            status="inactive",
            database_operation="UPDATE",
            execution_source="UI",
            changed_fields=changed,
            next_run_at=schedule.next_run_at,
        )
    else:
        log_schedule_crud(
            "schedule_update",
            operation="update",
            schedule_id=schedule.id,
            project_id=schedule.project_id,
            platform=schedule.audit_type,
            scan_type=getattr(schedule, "scan_type", None),
            status=schedule.last_status or "ok",
            database_operation="UPDATE",
            execution_source="UI",
            changed_fields=changed,
            next_run_at=schedule.next_run_at,
        )

    return serialize_schedule_detail(schedule)


@router.delete("/api/audit-schedules/{schedule_id}", response_model=Dict, tags=["AuditSchedules"])
def delete_audit_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Soft-delete alias: sets ``is_active=false``; preserves Website Audit Results history."""
    require_audit_operator(current_user)
    _ensure_audit_schedule_schema(db)

    schedule = db.get(AuditScheduleDB, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Audit schedule not found")

    project = db.get(ProjectDB, schedule.project_id)
    if project is not None:
        assert_project_read_access(project, current_user)

    if not schedule.is_active:
        from core.audit.schedule_crud import log_schedule_crud, serialize_schedule_detail

        log_schedule_crud(
            "schedule_deactivate",
            operation="delete",
            schedule_id=schedule.id,
            project_id=schedule.project_id,
            platform=schedule.audit_type,
            scan_type=getattr(schedule, "scan_type", None),
            status="inactive",
            database_operation="UPDATE",
            execution_source="UI",
        )
        return serialize_schedule_detail(schedule)

    return _soft_deactivate_audit_schedule(db, schedule, current_user=current_user)


@router.post("/api/audit-schedules/bulk-deactivate", response_model=Dict, tags=["AuditSchedules"])
def bulk_deactivate_audit_schedules(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    require_audit_operator(current_user)
    _ensure_audit_schedule_schema(db)

    schedules = list(
        db.exec(select(AuditScheduleDB).where(AuditScheduleDB.is_active == True)).all()  # noqa: E712
    )
    deactivated: List[int] = []
    for schedule in schedules:
        project = db.get(ProjectDB, schedule.project_id)
        if project is not None:
            assert_project_read_access(project, current_user)
        if not schedule.is_active:
            continue
        _soft_deactivate_audit_schedule(db, schedule, current_user=current_user)
        deactivated.append(int(schedule.id))
    return {"deactivated_count": len(deactivated), "schedule_ids": deactivated}


@router.post("/api/audit-schedules/{schedule_id}/run-now", response_model=Dict, tags=["AuditSchedules"])
async def run_audit_schedule_now(
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    require_audit_operator(current_user)
    _ensure_audit_schedule_schema(db)

    schedule = db.get(AuditScheduleDB, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="Audit schedule not found")
    project = db.get(ProjectDB, schedule.project_id)
    assert_project_read_access(project, current_user)
    if not schedule.is_active:
        raise HTTPException(status_code=400, detail="Audit schedule is inactive")

    depth = str(schedule.audit_depth or "single").strip().lower() or "single"
    if depth == "manual_entry":
        depth = "single"

    log_audit_trace(
        "run_now_received",
        build_audit_trace_context(
            project_id=schedule.project_id,
            schedule_id=schedule_id,
            platform=schedule.audit_type,
            scan_type=getattr(schedule, "scan_type", None),
            trigger=TRIGGER_RUN_NOW,
            operation="create",
            status="received",
            execution_source="UI",
        ),
    )

    request = AnalyticsPresenceAuditRequest(
        project_id=schedule.project_id,
        url=schedule.target_url,
        urls=(schedule.target_urls_json or None),
        audit_depth=depth,
        audit_type=schedule.audit_type or "launch",
        scan_type=getattr(schedule, "scan_type", None) or None,
        interaction_scope=(getattr(schedule, "interaction_scope", None) or None),
    )
    response = await _execute_presence_audit_run(
        request,
        db,
        current_user,
        trigger=TRIGGER_RUN_NOW,
        schedule_id=int(schedule.id),
    )
    link = resolve_presence_run_link(response)
    linked_session = link.get("audit_session_id")
    schedule.last_status = "manual_triggered"
    # Mark run start time so schedule status reconciliation can reliably
    # match this trigger to the resulting audit record.
    schedule.last_run_at = utc_now()
    if linked_session:
        schedule.last_audit_session_id = linked_session
    schedule.updated_date = utc_now()
    db.add(schedule)
    db.commit()

    log_audit_trace(
        "run_now_audit_linked",
        build_audit_trace_context(
            project_id=schedule.project_id,
            schedule_id=schedule_id,
            audit_session_id=linked_session,
            audit_id=link.get("audit_id"),
            trigger=TRIGGER_RUN_NOW,
            operation="update",
            status=link.get("status") or "RUNNING",
            result_id=link.get("audit_id"),
            database_operation="UPDATE",
            execution_source="UI",
        )
        | {
            "audit_group_id": link.get("audit_group_id"),
            "multi_platform": bool(link.get("multi_platform")),
        },
    )

    log_activity(
        db,
        actor=current_user,
        category="audit",
        action="AUDIT_SCHEDULE_RUN_NOW",
        description=f"Triggered audit schedule {schedule_id}",
        details={
            "schedule_id": schedule_id,
            "project_id": schedule.project_id,
            "audit_session_id": linked_session,
            "audit_group_id": link.get("audit_group_id"),
        },
    )

    return {
        "schedule_id": schedule.id,
        "audit_session_id": linked_session,
        "audit_id": link.get("audit_id"),
        "audit_group_id": link.get("audit_group_id"),
        "status": link.get("status") or getattr(response, "status", None) or "RUNNING",
        "message": "Scheduled audit triggered successfully",
    }

# AuditLog Management endpoints
@router.get("/api/audit-logs", response_model=Dict, tags=["AuditLogs"])
def get_audit_logs(
    project_id: Optional[int] = None,
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get all audit logs with optional filtering"""
    statement = select(AuditLogDB)
    
    # Apply filters
    if project_id:
        statement = statement.where(AuditLogDB.project_id == project_id)
    if min_score is not None:
        statement = statement.where(AuditLogDB.score >= min_score)
    if max_score is not None:
        statement = statement.where(AuditLogDB.score <= max_score)
    
    # Get total count first
    total_audit_logs = db.exec(statement).all()
    total_count = len(total_audit_logs)
    
    # Apply pagination and ordering
    statement = statement.offset(skip).limit(limit).order_by(desc(AuditLogDB.created_date))
    audit_logs = db.exec(statement).all()
    
    return {
        "count": total_count,
        "data": [{
            "id": audit_log.id,
            "project_id": audit_log.project_id,
            "project_name": audit_log.project_name,
            "tag_detected": audit_log.tag_detected,
            "issues_found": audit_log.issues_found,
            "score": audit_log.score,
            "full_analysis": audit_log.full_analysis,
            "created_date": audit_log.created_date.isoformat(),
            "updated_date": audit_log.updated_date.isoformat() if audit_log.updated_date else None
        } for audit_log in audit_logs]
    }

@router.get("/api/audit-logs/{audit_log_id}", response_model=Dict, tags=["AuditLogs"])
def get_audit_log(audit_log_id: int, db: Session = Depends(get_db)):
    """Get a specific audit log by ID"""
    audit_log = db.get(AuditLogDB, audit_log_id)
    if audit_log is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_LOG_NOT_FOUND)
    
    return {
        "id": audit_log.id,
        "project_id": audit_log.project_id,
        "project_name": audit_log.project_name,
        "tag_detected": audit_log.tag_detected,
        "issues_found": audit_log.issues_found,
        "score": audit_log.score,
        "full_analysis": audit_log.full_analysis,
        "created_date": audit_log.created_date.isoformat(),
        "updated_date": audit_log.updated_date.isoformat() if audit_log.updated_date else None
    }

@router.post("/api/audit-logs", response_model=Dict, status_code=201, tags=["AuditLogs"])
def create_audit_log(
    audit_log: AuditLogCreate,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Create a new audit log"""
    deny_viewer_write(current_user)
    # Verify project exists
    project = db.get(ProjectDB, audit_log.project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
    
    # Set project_name from project if not provided
    project_name = audit_log.project_name or project.title
    
    db_audit_log = AuditLogDB(
        project_id=audit_log.project_id,
        project_name=project_name,
        tag_detected=audit_log.tag_detected,
        issues_found=audit_log.issues_found,
        score=audit_log.score,
        full_analysis=audit_log.full_analysis
    )
    
    db.add(db_audit_log)
    db.commit()
    db.refresh(db_audit_log)
    
    return {
        "id": db_audit_log.id,
        "project_id": db_audit_log.project_id,
        "project_name": db_audit_log.project_name,
        "tag_detected": db_audit_log.tag_detected,
        "issues_found": db_audit_log.issues_found,
        "score": db_audit_log.score,
        "full_analysis": db_audit_log.full_analysis,
        "created_date": db_audit_log.created_date.isoformat(),
        "updated_date": db_audit_log.updated_date.isoformat() if db_audit_log.updated_date else None
    }

@router.put("/api/audit-logs/{audit_log_id}", response_model=Dict, tags=["AuditLogs"])
def update_audit_log(audit_log_id: int, audit_log_update: AuditLogUpdate, db: Session = Depends(get_db)):
    """Update an existing audit log"""
    db_audit_log = db.get(AuditLogDB, audit_log_id)
    if db_audit_log is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_LOG_NOT_FOUND)
    
    # Update fields if provided
    if audit_log_update.project_id is not None:
        # Verify new project exists
        project = db.get(ProjectDB, audit_log_update.project_id)
        if project is None:
            raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
        db_audit_log.project_id = audit_log_update.project_id
    
    if audit_log_update.project_name is not None:
        db_audit_log.project_name = audit_log_update.project_name
    if audit_log_update.tag_detected is not None:
        db_audit_log.tag_detected = audit_log_update.tag_detected
    if audit_log_update.issues_found is not None:
        db_audit_log.issues_found = audit_log_update.issues_found
    if audit_log_update.score is not None:
        db_audit_log.score = audit_log_update.score
    if audit_log_update.full_analysis is not None:
        db_audit_log.full_analysis = audit_log_update.full_analysis
    
    # Update the updated_date
    db_audit_log.updated_date = utc_now()
    
    db.add(db_audit_log)
    db.commit()
    db.refresh(db_audit_log)
    
    return {
        "id": db_audit_log.id,
        "project_id": db_audit_log.project_id,
        "project_name": db_audit_log.project_name,
        "tag_detected": db_audit_log.tag_detected,
        "issues_found": db_audit_log.issues_found,
        "score": db_audit_log.score,
        "full_analysis": db_audit_log.full_analysis,
        "created_date": db_audit_log.created_date.isoformat(),
        "updated_date": db_audit_log.updated_date.isoformat() if db_audit_log.updated_date else None
    }

@router.delete("/api/audit-logs/{audit_log_id}", response_model=Dict, tags=["AuditLogs"])
def delete_audit_log(
    audit_log_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Delete an audit log"""
    deny_viewer_write(current_user)
    db_audit_log = db.get(AuditLogDB, audit_log_id)
    if db_audit_log is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_LOG_NOT_FOUND)
    
    db.delete(db_audit_log)
    db.commit()
    
    return {"message": "Audit log deleted successfully"}

@router.get("/api/projects/{project_id}/audit-logs", response_model=Dict, tags=["AuditLogs"])
def get_project_audit_logs(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Get all audit logs for a specific project"""
    # Verify project exists
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)

    assert_project_read_access(project, current_user)

    statement = select(AuditLogDB).where(AuditLogDB.project_id == project_id).order_by(desc(AuditLogDB.created_date))
    audit_logs = db.exec(statement).all()
    
    return {
        "project_id": project_id,
        "project_name": project.title,
        "count": len(audit_logs),
        "audit_logs": [{
            "id": audit_log.id,
            "project_id": audit_log.project_id,
            "project_name": audit_log.project_name,
            "tag_detected": audit_log.tag_detected,
            "issues_found": audit_log.issues_found,
            "score": audit_log.score,
            "full_analysis": audit_log.full_analysis,
            "created_date": audit_log.created_date.isoformat(),
            "updated_date": audit_log.updated_date.isoformat() if audit_log.updated_date else None
        } for audit_log in audit_logs]
    }

# ============================================================================
# Launcher detection (Adobe only)
# ============================================================================

def _run_detect_launchers_sync(url: str):
    """Run async detect_launchers in a dedicated thread with its own event loop (Windows-safe)."""
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        policy = asyncio.WindowsProactorEventLoopPolicy()
        loop = policy.new_event_loop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        from core.quick_scan.launcher_detection import detect_launchers
        return loop.run_until_complete(detect_launchers(url))
    finally:
        try:
            pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            loop.run_until_complete(loop.shutdown_asyncgens())
        except Exception:
            pass
        loop.close()


@router.post("/api/audit/detect-launchers", response_model=DetectLaunchersResponse, tags=["Audit"])
def detect_launchers_endpoint(
    request: DetectLaunchersRequest,
    current_user: UserDB = Depends(get_current_user),
):
    """
    Detect whether the given URL has Adobe Launch.
    """
    assert_viewer_url_allowed(current_user, request.url)
    try:
        result = _run_detect_launchers_sync(request.url)
        return DetectLaunchersResponse(
            adobe=result.get("adobe", False),
            gtm=result.get("gtm", False),
            aep=result.get("aep", False),
            error=result.get("error"),
            detection_method=result.get("detection_method", "none"),
        )
    except Exception as e:
        logger.exception("Detect launchers failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))


def _schedule_presence_platform_audit(
    request: AnalyticsPresenceAuditRequest,
    *,
    platform: str,
    normalized_url: str,
    audit_session_id: str,
    audit_record_id: int,
    actor_user_id: Optional[int],
    actor_email: Optional[str],
    interaction_scope: Optional[List[str]],
    show_infrastructure_issues: bool,
    schedule_id: Optional[int] = None,
    trigger: str = TRIGGER_MANUAL,
) -> None:
    loop = asyncio.get_event_loop()
    req_with_normalized = request.model_copy(
        update={"url": normalized_url, "audit_type": platform}
    )
    platform_scan_type = resolve_scan_type(req_with_normalized)
    durable_on = durable_orchestration_enabled()
    enqueue_trigger = str(trigger or TRIGGER_MANUAL).strip().lower() or TRIGGER_MANUAL

    if durable_on and ScanRouter.should_route(req_with_normalized):
        # Shared Phase 01 contract: enqueue or terminal-fail (Tag may fall back).
        outcome = enqueue_or_persist_failure(
            req_with_normalized,
            audit_session_id,
            audit_record_id,
            schedule_id=schedule_id,
            trigger=enqueue_trigger,
            allow_tag_inprocess_fallback=True,
            failure_phase="manual_durable_enqueue"
            if enqueue_trigger == TRIGGER_MANUAL
            else "run_now_durable_enqueue",
        )
        if outcome.get("ok"):
            return
        if not outcome.get("fallback_allowed"):
            return
        # Tag may continue to in-process ScanRouter.

    if durable_on and platform_scan_type in {SCAN_TYPE_PAGE, SCAN_TYPE_DEEP}:
        # Safety net: never run Page/Deep in-process when durable is on.
        # Idempotent if the contract already terminal-failed the row.
        from core.audit.aggregation.runtime_finish import persist_terminal_audit_failure

        persist_terminal_audit_failure(
            audit_id=int(audit_record_id or 0),
            audit_session_id=audit_session_id,
            reason=f"{platform_scan_type}_durable_enqueue_failed",
            phase="manual_durable_enqueue"
            if enqueue_trigger == TRIGGER_MANUAL
            else "run_now_durable_enqueue",
            scan_type=platform_scan_type,
            audit_type=platform,
            schedule_id=schedule_id,
            scheduled=True if schedule_id is not None else None,
            recommendations=[
                f"Audit failed: durable Celery enqueue unavailable "
                f"({platform_scan_type}_durable_enqueue_failed). "
                "Ensure audit workers are running on AUDIT_CELERY_BROKER_URL."
            ],
            extra_technical={
                "durable_orchestration": True,
                "enqueue_trigger": enqueue_trigger,
            },
        )
        return

    if ScanRouter.should_route(req_with_normalized):
        ScanRouter.schedule_in_executor(
            loop,
            req_with_normalized,
            audit_session_id,
            audit_record_id,
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            interaction_scope=interaction_scope,
            show_infrastructure_issues=show_infrastructure_issues,
        )
        return

    loop.run_in_executor(
        None,
        run_audit_in_thread,
        req_with_normalized,
        audit_session_id,
        audit_record_id,
        actor_user_id,
        actor_email,
        interaction_scope,
        show_infrastructure_issues,
    )


async def _execute_presence_audit_run(
    request: AnalyticsPresenceAuditRequest,
    db: Session,
    current_user: UserDB,
    *,
    trigger: str = TRIGGER_MANUAL,
    schedule_id: Optional[int] = None,
) -> Union[AnalyticsPresenceAuditResponse, MultiPlatformAuditResponse]:
    """Shared Manual / Run Now create → enqueue path with correlation stamps."""
    enqueue_trigger = str(trigger or TRIGGER_MANUAL).strip().lower() or TRIGGER_MANUAL
    if enqueue_trigger == TRIGGER_MANUAL:
        log_api_scan_received(request)
    try:
        effective_platforms, primary_url = validate_manual_run(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    multi_platform = len(effective_platforms) > 1
    audit_group_id = uuid.uuid4().hex if multi_platform else None
    platform_slots: List[PlatformAuditSlot] = []
    single_response: Optional[AnalyticsPresenceAuditResponse] = None
    types_requested = effective_platforms if multi_platform else None

    for platform in effective_platforms:
        audit_session_id = f"audit_{uuid.uuid4()}"
        audit_record = insert_running_presence_audit(
            db,
            request=request,
            platform=platform,
            audit_session_id=audit_session_id,
            primary_url=primary_url,
            audit_group_id=audit_group_id,
            audit_types_requested=types_requested,
            trigger=enqueue_trigger,
            schedule_id=schedule_id,
        )

        platform_caps = get_diagnosis_capabilities(platform, session=db)
        _schedule_presence_platform_audit(
            request,
            platform=platform,
            normalized_url=primary_url,
            audit_session_id=audit_session_id,
            audit_record_id=audit_record.id,
            actor_user_id=current_user.id,
            actor_email=current_user.email,
            interaction_scope=request.interaction_scope,
            show_infrastructure_issues=request.show_infrastructure_issues,
            schedule_id=schedule_id,
            trigger=enqueue_trigger,
        )

        if multi_platform:
            platform_slots.append(
                PlatformAuditSlot(
                    audit_type=platform,
                    audit_session_id=audit_session_id,
                    audit_id=audit_record.id,
                    status="RUNNING",
                    supported_interaction_keys=list(
                        platform_caps.get("supported_interaction_keys") or []
                    ),
                )
            )
        else:
            single_response = AnalyticsPresenceAuditResponse(
                audit_session_id=audit_session_id,
                status="RUNNING",
                message="Audit started successfully",
                audit_id=audit_record.id,
                task_id=None,
                supported_interaction_keys=list(
                    platform_caps.get("supported_interaction_keys") or []
                ),
            )

    if multi_platform:
        return MultiPlatformAuditResponse(
            audit_group_id=audit_group_id,
            platforms=platform_slots,
            message="Multi-platform audit started",
        )
    return single_response


@router.post(
    "/api/analytics-presence-audit/run",
    response_model=Union[AnalyticsPresenceAuditResponse, MultiPlatformAuditResponse],
    tags=["AnalyticsPresenceAudit"],
)
async def run_analytics_presence_audit(
    request: AnalyticsPresenceAuditRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    return await _execute_presence_audit_run(
        request,
        db,
        current_user,
        trigger=TRIGGER_MANUAL,
        schedule_id=None,
    )


@router.post(
    "/api/run_audit",
    response_model=AnalyticsPresenceAuditResponse,
    tags=["AnalyticsPresenceAudit"],
)
async def audit_page(
    request: AnalyticsPresenceAuditRequest,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> AnalyticsPresenceAuditResponse:
    audit_session_id = f"audit_{uuid.uuid4()}"
    record = insert_running_presence_audit(
        db,
        request=request,
        platform=request.audit_types[0],
        audit_session_id=audit_session_id,
        primary_url=request.url,
        audit_group_id=None,
        audit_types_requested=None,
    )
    audit_id = int(record.id)
    # /run_audit: durable ScanRouter path for tag_scan only; page/deep use legacy consumer.
    if resolve_scan_type(request) == SCAN_TYPE_TAG and ScanRouter.should_route(request):
        _schedule_presence_platform_audit(
            request,
            platform=request.audit_types[0],
            normalized_url=request.url,
            audit_session_id=audit_session_id,
            audit_record_id=audit_id,
            actor_user_id=current_user.id,
            actor_email=current_user.email,
            interaction_scope=request.interaction_scope,
            show_infrastructure_issues=request.show_infrastructure_issues,
        )
        return AnalyticsPresenceAuditResponse(
            audit_session_id=audit_session_id,
            status="RUNNING",
            message="Audit started successfully",
            audit_id=audit_id,
            task_id=None,
            supported_interaction_keys=None,
        )
    task_payload = json.dumps(
        {
            "request": request.model_dump(mode="json"),
            "audit_id": audit_id,
            "audit_session_id": audit_session_id,
        }
    )
    if request.scan_type == SCAN_TYPE_DEEP or request.urls:
        handle_multiple_urls.delay(task_payload)
    else:
        handle.delay(task_payload)
    return AnalyticsPresenceAuditResponse(
        audit_session_id=audit_session_id,
        status="RUNNING",
        message="Audit started successfully",
        audit_id=audit_id,
        task_id=None,
        supported_interaction_keys=None,
    )


@router.get(
    "/api/audit/{audit_session_id}/discovered-interactions",
    response_model=Dict[str, Any],
    tags=["AnalyticsPresenceAudit"],
)
def read_discovered_interactions(
    audit_session_id: str,
    url: Optional[str] = None,
    offset: int = Query(0, ge=0),
    limit: Optional[int] = Query(None, ge=1, le=5000),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return interaction discovery inventory (page-collection rows, legacy fallback)."""
    _ = current_user
    audit = db.exec(
        select(AnalyticsPresenceAuditDB).where(
            AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
        )
    ).first()
    if audit is None:
        raise HTTPException(status_code=404, detail=f"Audit session {audit_session_id} not found")

    technical_details = audit.technical_details if isinstance(audit.technical_details, dict) else {}
    items: List[Any] = []
    storage = "legacy_technical_details"
    try:
        items, _page_count = load_discovered_interactions_for_audit(
            db,
            audit_id=audit.id,
            audit_session_id=audit_session_id,
            page_url=url,
            offset=offset,
            limit=limit,
        )
        if items or technical_details.get("page_collections_storage") == "audit_page_collections":
            storage = "audit_page_collections"
    except Exception as exc:
        logger.debug("discovered-interactions page-collection read failed: %s", exc)
        items = []

    if not items and storage == "legacy_technical_details":
        items = list(technical_details.get("discovered_interactions") or [])
        if url:
            normalized = url.strip().rstrip("/")
            filtered = []
            for item in items:
                item_url = str(item.get("page_url") or "").strip().rstrip("/")
                if item_url == normalized:
                    filtered.append(item)
            items = filtered
        if offset or limit is not None:
            end = None if limit is None else offset + int(limit)
            items = items[offset:end]

    summary = technical_details.get("discovered_summary")
    if not isinstance(summary, dict):
        summary = summarize_discoveries(items)

    return {
        "audit_session_id": audit_session_id,
        "discovery_mode": technical_details.get(
            "discovery_mode",
            DEFAULT_DISCOVERY_MODE,
        ),
        "items": items,
        "summary": summary,
        "storage": storage,
        "offset": offset,
        "limit": limit,
    }



@router.get("/api/analytics-presence-audit/status/{task_id}", tags=["AnalyticsPresenceAudit"])
async def get_analytics_audit_status(task_id: str):
    """Get the status of an analytics audit task - Celery integration removed"""
    # Since Celery is removed, return a simple status response
    return {
        "task_id": task_id,
        "status": "NOT_APPLICABLE",
        "message": "Celery integration removed - use WebSocket for real-time updates",
        "progress_percentage": 0,
        "current_activity": "Use WebSocket connection for real-time audit status",
        "result": None,
        "error": None
    }

@router.get("/api/analytics-presence-audit/core-logics", response_model=Dict, tags=["AnalyticsPresenceAudit"])
def get_core_audit_logics():
    """Get information about the 7 core Adobe Analytics audit logics"""
    return {
        "total_logics": 7,
        "core_logics": [
            {
                "id": 1,
                "name": "Adobe Analytics Beacons Detection",
                "description": "Detects /b/ss/ API calls in network requests to verify Adobe Analytics implementation"
            },
            {
                "id": 2,
                "name": "Adobe Analytics JavaScript Objects",
                "description": "Checks for window.s and AppMeasurement objects in JavaScript environment"
            },
            {
                "id": 3,
                "name": "Adobe Launch Container",
                "description": "Detects launch-*.min.js scripts and _satellite object for Adobe Launch implementation"
            },
            {
                "id": 4,
                "name": "Adobe DTM (Legacy)",
                "description": "Detects satelliteLib-*.js scripts for legacy Dynamic Tag Management"
            },
            {
                "id": 5,
                "name": "Multiple Server Call Analysis",
                "description": "Analyzes timing of multiple /b/ss/ calls to detect misconfiguration issues"
            },
            {
                "id": 6,
                "name": "RSID Detection and Validation",
                "description": "Extracts and validates Report Suite ID from Adobe Analytics beacons"
            },
            {
                "id": 7,
                "name": "PageName Detection and Validation",
                "description": "Extracts and validates pageName parameters from Adobe Analytics beacons"
            }
        ],
        "features": [
            "Adobe Analytics specific detection (/b/ss/ beacon analysis)",
            "Network request monitoring with timestamp analysis",
            "JavaScript object detection (window.s, AppMeasurement, _satellite)",
            "Container type identification (Launch vs DTM vs Direct)",
            "Multiple server call pattern analysis",
            "RSID and PageName parameter extraction",
            "Real-time WebSocket progress updates",
            "Comprehensive evidence collection and recommendations"
        ]
    }

@router.get("/api/analytics-presence-audit/summary", response_model=AnalyticsPresenceAuditSummary, tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audit_summary(db: Session = Depends(get_db)):
    """Get summary statistics for analytics presence audits"""
    service = AuditOrchestrator(db)
    summary = service.get_audit_summary()
    
    return AnalyticsPresenceAuditSummary(**summary)


def _clean_audit_dashboard_status(overall_status: Optional[str]) -> str:
    """Map DB overall_status to dashboard UI labels (mirrors frontend getCleanStatus)."""
    from db.query.analytics_presence_queries import clean_audit_dashboard_status

    return clean_audit_dashboard_status(overall_status)


def _audit_group_key(audit: AnalyticsPresenceAuditDB) -> Optional[str]:
    technical = audit.technical_details if isinstance(audit.technical_details, dict) else {}
    key = str(getattr(audit, "audit_group_id", None) or technical.get("audit_group_id") or "").strip()
    return key or None


def _audit_run_timestamp(audit: AnalyticsPresenceAuditDB) -> datetime:
    created = getattr(audit, "created_date", None)
    if isinstance(created, datetime):
        return created.replace(tzinfo=None) if created.tzinfo else created
    return datetime.min


def _expand_dashboard_audit_runs(
    project: ProjectDB,
    audits: List[AnalyticsPresenceAuditDB],
) -> List[Dict[str, Any]]:
    """
    Expand a project into one dashboard row unit per audit run.

    Mirrors frontend buildAuditDashboardRows (latestOnly=false):
    - ungrouped audits => one row each
    - same audit_group_id => one combined row
    """
    if not audits:
        return [
            {
                "project": project,
                "audits": [],
                "run_timestamp": getattr(project, "created_date", None) or datetime.min,
                "latest_status": STATUS_YET_TO_START,
                "latest_health_score": None,
            }
        ]

    ungrouped: List[AnalyticsPresenceAuditDB] = []
    groups: Dict[str, List[AnalyticsPresenceAuditDB]] = {}
    for audit in audits:
        group_key = _audit_group_key(audit)
        if group_key:
            groups.setdefault(group_key, []).append(audit)
        else:
            ungrouped.append(audit)

    runs: List[Dict[str, Any]] = []

    for audit in ungrouped:
        status = _clean_audit_dashboard_status(audit.overall_status)
        if status == STATUS_YET_TO_START and audit.audit_session_id:
            raw = str(audit.overall_status or "").strip()
            if raw and _clean_audit_dashboard_status(raw) == STATUS_YET_TO_START:
                status = "Completed"
        runs.append(
            {
                "project": project,
                "audits": [audit],
                "run_timestamp": _audit_run_timestamp(audit),
                "latest_status": status,
                "latest_health_score": audit.health_score,
            }
        )

    for _group_id, group_audits in groups.items():
        sorted_group = sorted(group_audits, key=_audit_run_timestamp, reverse=True)
        statuses = [_clean_audit_dashboard_status(a.overall_status) for a in sorted_group]
        if any(s == STATUS_IN_PROGRESS for s in statuses):
            status = STATUS_IN_PROGRESS
        elif any(s == "Cancelled" for s in statuses):
            status = "Cancelled"
        elif any(s == "Failed" for s in statuses):
            status = "Failed"
        elif statuses and all(s == "Completed" for s in statuses):
            status = "Completed"
        else:
            status = STATUS_IN_PROGRESS
        scores = [a.health_score for a in sorted_group if isinstance(a.health_score, (int, float))]
        health = min(scores) if scores else None
        runs.append(
            {
                "project": project,
                "audits": sorted_group,
                "run_timestamp": max((_audit_run_timestamp(a) for a in sorted_group), default=datetime.min),
                "latest_status": status,
                "latest_health_score": health,
            }
        )

    return runs


@router.get("/api/analytics-presence-audit/dashboard", response_model=Dict, tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audit_dashboard(
    per_project_limit: int = Query(default=30, ge=1, le=500),
    owner: Optional[str] = None,
    project_type: Optional[str] = Query(None, alias="type"),
    industry: Optional[str] = None,
    platform: Optional[str] = None,
    environment: Optional[str] = None,
    analytics_tool: Optional[str] = None,
    is_active: Optional[bool] = True,
    q: Optional[str] = Query(None, description="Search name, tool, or platform"),
    status: Optional[str] = Query(
        None,
        description="completed | yet-to-start | in-progress | cancelled | failed | all-status",
    ),
    action_needed: bool = Query(False),
    sort: Optional[str] = Query(
        "newest",
        description="newest | oldest | health_asc | health_desc",
    ),
    page: Optional[int] = Query(None, ge=1),
    page_size: Optional[int] = Query(None, ge=1, le=100),
    require_domain_url: bool = Query(True),
    require_analytics_tool: bool = Query(True),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Return dashboard rows (one per project) with DB LIMIT/OFFSET when paginated."""
    import time

    from db.query.analytics_presence_queries import (
        compute_analytics_presence_dashboard_summary,
    )
    from db.query.project_queries import (
        build_project_filter_statement,
        count_projects_matching,
    )
    from util.pagination import normalize_page_params, pagination_meta

    started = time.perf_counter()
    effective_owner = _get_effective_owner_filter(owner, current_user)
    sort_norm = (sort or "newest").strip().lower()
    status_norm = (status or "all-status").strip().lower()
    paginate = page is not None or page_size is not None
    exclude_unaudited_projects = status_norm in {"", "all", "all-status"} and not action_needed
    needs_audit_status_filter = bool(action_needed) or status_norm not in {
        "",
        "all",
        "all-status",
    } or exclude_unaudited_projects
    needs_health_sort = sort_norm in {"health_asc", "health_desc"}
    # Fast path: page projects in SQL; only load audits for the current page.
    can_sql_page = (
        paginate
        and not needs_audit_status_filter
        and not needs_health_sort
        and sort_norm in {"newest", "oldest", ""}
    )

    statement = build_project_filter_statement(
        owner=effective_owner,
        project_type=project_type,
        industry=industry,
        platform=platform,
        environment=environment,
        analytics_tool=analytics_tool,
        is_active=is_active,
        q=q,
        require_domain_url=require_domain_url,
        require_analytics_tool=require_analytics_tool,
        sort="oldest" if sort_norm == "oldest" else "newest",
    )

    def _enrich_latest(
        project: ProjectDB,
        latest: Optional[AnalyticsPresenceAuditDB],
        audits: Optional[List[AnalyticsPresenceAuditDB]] = None,
    ) -> Dict[str, Any]:
        clean_status = (
            _clean_audit_dashboard_status(latest.overall_status if latest else None)
            if latest
            else STATUS_YET_TO_START
        )
        if latest and clean_status == STATUS_YET_TO_START and latest.audit_session_id:
            raw = str(latest.overall_status or "").strip()
            if raw and _clean_audit_dashboard_status(raw) == STATUS_YET_TO_START:
                clean_status = "Completed"
        health_score = latest.health_score if latest else None
        run_ts = (
            _audit_run_timestamp(latest)
            if latest
            else (getattr(project, "created_date", None) or datetime.min)
        )
        return {
            "project": project,
            "latest_status": clean_status,
            "latest_health_score": health_score,
            "run_timestamp": run_ts,
            "audits": list(audits) if audits is not None else ([latest] if latest else []),
        }

    def _passes_status_filter(row: Dict[str, Any]) -> bool:
        clean_status = row["latest_status"]
        health_score = row["latest_health_score"]
        if action_needed:
            return (
                clean_status == "Completed"
                and health_score is not None
                and float(health_score) < 60
            )
        if status_norm in {"", "all", "all-status"}:
            return clean_status != STATUS_YET_TO_START
        wanted = {
            "completed": "Completed",
            "yet-to-start": STATUS_YET_TO_START,
            "in-progress": STATUS_IN_PROGRESS,
            "cancelled": "Cancelled",
            "failed": "Failed",
        }.get(status_norm)
        return not wanted or clean_status == wanted

    def _health_key(item: Dict[str, Any]):
        has_audit = item["latest_status"] and item["latest_status"] != STATUS_YET_TO_START
        if not has_audit:
            return (1, -1)
        score = item["latest_health_score"]
        try:
            return (0, float(score) if score is not None else -1)
        except (TypeError, ValueError):
            return (0, -1)

    def _sort_rows(rows: List[Dict[str, Any]]) -> None:
        if sort_norm in {"health_asc", "health_desc"}:
            rows.sort(key=_health_key, reverse=(sort_norm == "health_desc"))
        elif sort_norm == "oldest":
            rows.sort(key=lambda r: r.get("run_timestamp") or datetime.min)
        else:
            rows.sort(
                key=lambda r: r.get("run_timestamp") or datetime.min,
                reverse=True,
            )

    def _build_summary(rows: List[Dict[str, Any]], *, row_count: int) -> Dict[str, Any]:
        now = utc_now()
        month_start = datetime(now.year, now.month, 1)
        quarter_month = ((now.month - 1) // 3) * 3 + 1
        quarter_start = datetime(now.year, quarter_month, 1)
        completed_rows = [r for r in rows if r["latest_status"] == "Completed"]
        yet_to_start_rows = [r for r in rows if r["latest_status"] == STATUS_YET_TO_START]
        cancelled_rows = [r for r in rows if r["latest_status"] == "Cancelled"]
        action_needed_rows = [
            r
            for r in completed_rows
            if r["latest_health_score"] is not None and float(r["latest_health_score"]) < 60
        ]

        def _created_in(subset: List[Dict[str, Any]], since: datetime) -> int:
            n = 0
            for r in subset:
                created = getattr(r["project"], "created_date", None)
                if created and created.replace(tzinfo=None) >= since:
                    n += 1
            return n

        return {
            "completed": len(completed_rows),
            "completed_this_month": _created_in(completed_rows, month_start),
            "yet_to_start": len(yet_to_start_rows),
            "cancelled": len(cancelled_rows),
            "cancelled_this_quarter": _created_in(cancelled_rows, quarter_start),
            "action_needed": len(action_needed_rows),
            "project_count": len(rows),
            "row_count": row_count,
        }

    filtered_for_summary: List[Dict[str, Any]] = []
    page_rows: List[Dict[str, Any]] = []
    total_count = 0
    page_n, size_n = 1, 10
    scanned_projects = 0
    sql_summary: Optional[Dict[str, Any]] = None

    if can_sql_page:
        page_n, size_n, offset = normalize_page_params(page, page_size)
        total_count = count_projects_matching(db, statement)
        page_projects = list(db.exec(statement.offset(offset).limit(size_n)).all())
        scanned_projects = len(page_projects)
        page_ids = [p.id for p in page_projects if p.id is not None]
        page_audits_map = _fetch_analytics_presence_audits_for_projects(
            db, page_ids, max(1, per_project_limit), meta_only=False
        )
        page_rows = [
            _enrich_latest(
                project,
                (page_audits_map.get(project.id) or [None])[0]
                if project.id is not None
                else None,
                page_audits_map.get(project.id, []),
            )
            for project in page_projects
        ]

        # Summary cards: one SQL join for latest-audit meta (no full Project ORM load).
        if page_n == 1:
            sql_summary = compute_analytics_presence_dashboard_summary(
                db, statement, row_count=total_count
            )
        filtered_for_summary = []
    elif paginate:
        # Status / health sort: need lite meta for all, then page; full audits for page only.
        page_n, size_n, offset = normalize_page_params(page, page_size)
        all_projects = list(db.exec(statement).all())
        all_ids = [p.id for p in all_projects if p.id is not None]
        latest_meta = _fetch_analytics_presence_audits_for_projects(
            db, all_ids, 1, meta_only=True
        )
        enriched = [
            _enrich_latest(
                project,
                (latest_meta.get(project.id) or [None])[0]
                if project.id is not None
                else None,
            )
            for project in all_projects
        ]
        filtered = [row for row in enriched if _passes_status_filter(row)]
        _sort_rows(filtered)
        filtered_for_summary = filtered
        total_count = len(filtered)
        page_rows = filtered[offset : offset + size_n]
        scanned_projects = len(page_rows)
        page_ids = [
            row["project"].id
            for row in page_rows
            if row["project"].id is not None
        ]
        page_audits_map = _fetch_analytics_presence_audits_for_projects(
            db, page_ids, max(1, per_project_limit), meta_only=False
        )
        for row in page_rows:
            pid = row["project"].id
            if pid is not None and pid in page_audits_map:
                row["audits"] = page_audits_map[pid]
    else:
        # Legacy unpaged (dropdown): prefer meta-only when limit is 1.
        all_projects = list(db.exec(statement).all())
        all_ids = [p.id for p in all_projects if p.id is not None]
        audits_by_project = _fetch_analytics_presence_audits_for_projects(
            db,
            all_ids,
            per_project_limit,
            meta_only=(per_project_limit <= 1),
        )
        enriched = [
            _enrich_latest(
                project,
                (audits_by_project.get(project.id) or [None])[0]
                if project.id is not None
                else None,
                audits_by_project.get(project.id, []),
            )
            for project in all_projects
        ]
        filtered = [row for row in enriched if _passes_status_filter(row)]
        _sort_rows(filtered)
        filtered_for_summary = filtered
        total_count = len(filtered)
        page_n, size_n = 1, max(total_count, 1)
        page_rows = filtered
        scanned_projects = len(page_rows)

    if can_sql_page and page_n > 1:
        # Keep total for pagination; card totals are filled on page 1 only.
        summary = {
            "completed": None,
            "completed_this_month": None,
            "yet_to_start": None,
            "cancelled": None,
            "cancelled_this_quarter": None,
            "action_needed": None,
            "project_count": total_count,
            "row_count": total_count,
            "summary_deferred": True,
        }
    elif sql_summary is not None:
        summary = sql_summary
    else:
        summary = _build_summary(filtered_for_summary, row_count=total_count)

    page_audits = [audit for item in page_rows for audit in item["audits"]]
    scenarios_by_audit_id = _scenario_rows_by_audit_id_for_scoped_audits(db, page_audits)
    industry_lookup = get_industry_lookup(db, [item["project"] for item in page_rows])

    result_projects: List[Dict[str, Any]] = []
    for item in page_rows:
        project = item["project"]
        industry_name = None
        if project.project_industry_id and project.project_industry_id in industry_lookup:
            industry_name = industry_lookup[project.project_industry_id]

        project_audits = item["audits"]
        project_dict = format_project_dict(project, industry_name)
        project_dict["audits"] = [
            _serialize_analytics_presence_audit_summary(
                audit,
                scenarios_by_audit_id.get(audit.id) if audit.id is not None else None,
            )
            for audit in project_audits
        ]
        project_dict["audit_count"] = len(project_audits)
        project_dict["latest_status"] = item["latest_status"]
        if project_audits:
            primary = project_audits[0]
            project_dict["dashboard_row_key"] = (
                f"project-{project.id}-audit-{primary.audit_session_id or primary.id}"
            )
        else:
            project_dict["dashboard_row_key"] = f"project-{project.id}-no-audit"
        result_projects.append(project_dict)

    payload: Dict[str, Any] = {
        "count": total_count,
        "projects": result_projects,
        "summary": summary,
    }
    if paginate:
        payload.update(pagination_meta(total_count=total_count, page=page_n, page_size=size_n))
    duration_ms = (time.perf_counter() - started) * 1000
    logger.info(
        "AUDIT_DASHBOARD_OK projects=%s rows=%s returned=%s page=%s page_size=%s sql_page=%s duration_ms=%.1f",
        scanned_projects,
        total_count,
        len(result_projects),
        page_n if paginate else None,
        size_n if paginate else None,
        can_sql_page,
        duration_ms,
    )
    return payload


@router.get("/api/analytics-presence-audit/{audit_session_id}", response_model=AnalyticsPresenceAudit, tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audit(audit_session_id: str, db: Session = Depends(get_db_readonly)):
    """Get analytics presence audit results by session ID"""
    from core.audit.presence import AuditPresence
    
    service = AuditPresence(db)
    audit = service.get_audit_by_session_id(audit_session_id)
    
    if audit is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)
    
    return _analytics_presence_audit_response(db, audit)

def _analytics_presence_audit_response(
    db: Session,
    audit,
) -> AnalyticsPresenceAudit:
    """Build API audit payload with PRD weighted scores derived from scenario rows."""
    from sqlmodel import select
    from models import AnalyticsPresenceScenarioDB
    from core.audit.scoring import (
        audit_interaction_scope,
        build_weighted_audit_snapshot,
    )

    scenario_rows = list(
        db.exec(
            select(AnalyticsPresenceScenarioDB).where(
                AnalyticsPresenceScenarioDB.audit_id == audit.id
            )
        ).all()
    )
    snapshot = build_weighted_audit_snapshot(audit, scenario_rows)
    return AnalyticsPresenceAudit(
        id=audit.id,
        project_id=audit.project_id,
        url=audit.url,
        audit_session_id=audit.audit_session_id,
        overall_status=snapshot["overall_status"],
        health_score=snapshot["health_score"],
        total_scenarios=snapshot["total_scenarios"],
        passed_scenarios=snapshot["passed_scenarios"],
        failed_scenarios=snapshot["failed_scenarios"],
        warning_scenarios=snapshot["warning_scenarios"],
        evidence_summary=snapshot["evidence_summary"],
        recommendations=audit.recommendations or [],
        technical_details=snapshot["technical_details"],
        created_date=audit.created_date.isoformat(),
        interaction_scope=getattr(audit, "interaction_scope", None) or audit_interaction_scope(audit),
        show_infrastructure_issues=bool(getattr(audit, "show_infrastructure_issues", False)),
        audit_group_id=getattr(audit, "audit_group_id", None),
        performance_metrics=getattr(audit, "performance_metrics", None),
    )


def _audit_type_from_record(audit: AnalyticsPresenceAuditDB) -> str:
    from core.platform.ids import infer_platform_from_technical_details

    technical_details = (
        audit.technical_details if isinstance(audit.technical_details, dict) else {}
    )
    return infer_platform_from_technical_details(
        technical_details, default="launch"
    ) or "launch"


@router.get(
    "/api/analytics-presence-audit/by-group/{audit_group_id}",
    response_model=AuditGroupLookupResponse,
    tags=["AnalyticsPresenceAudit"],
)
def get_analytics_presence_audits_by_group(
    audit_group_id: str,
    db: Session = Depends(get_db_readonly),
    current_user: UserDB = Depends(get_current_user),
):
    """Return all platform audit rows that share an audit_group_id."""
    from db.query.analytics_presence_queries import (
        fetch_analytics_presence_audits_by_group,
    )

    _ = current_user
    group_key = str(audit_group_id or "").strip()
    if not group_key:
        raise HTTPException(status_code=422, detail="audit_group_id is required")

    audits = fetch_analytics_presence_audits_by_group(db, group_key)

    if not audits:
        raise HTTPException(
            status_code=404,
            detail=f"No audits found for audit_group_id '{group_key}'",
        )

    from core.audit.diagnosis_capabilities import get_diagnosis_capabilities

    platforms: List[PlatformAuditSlot] = []
    for audit in audits:
        audit_type = _audit_type_from_record(audit)
        platform_caps = get_diagnosis_capabilities(audit_type, session=db)
        platforms.append(
            PlatformAuditSlot(
                audit_type=audit_type,
                audit_session_id=audit.audit_session_id,
                audit_id=audit.id,
                status=audit.overall_status or "UNKNOWN",
                supported_interaction_keys=list(
                    platform_caps.get("supported_interaction_keys") or []
                ),
            )
        )

    project_ids = {audit.project_id for audit in audits if audit.project_id is not None}
    project_id = next(iter(project_ids)) if len(project_ids) == 1 else None
    urls = {audit.url for audit in audits if audit.url}
    url = next(iter(urls)) if len(urls) == 1 else None

    return AuditGroupLookupResponse(
        audit_group_id=group_key,
        project_id=project_id,
        url=url,
        platforms=platforms,
    )


@router.get("/api/analytics-presence-audit/by-id/{audit_id}", response_model=AnalyticsPresenceAudit, tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audit_by_id(audit_id: int, db: Session = Depends(get_db_readonly)):
    """Get analytics presence audit results by audit ID"""
    from sqlmodel import select
    
    # Get audit by ID
    statement = select(AnalyticsPresenceAuditDB).where(AnalyticsPresenceAuditDB.id == audit_id)
    audit = db.exec(statement).first()
    
    if audit is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)
    
    return _analytics_presence_audit_response(db, audit)

@router.get("/api/analytics-presence-audit", response_model=List[AnalyticsPresenceAudit], tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audits(
    project_id: Optional[int] = Query(None, description="Filter by project ID"),
    limit: int = Query(50, ge=1, le=100, description="Number of results to return"),
    offset: int = Query(0, ge=0, description="Number of results to skip"),
    db: Session = Depends(get_db)
):
    """Get analytics presence audits with optional filtering"""
    statement = select(AnalyticsPresenceAuditDB)
    
    if project_id is not None:
        statement = statement.where(AnalyticsPresenceAuditDB.project_id == project_id)
    
    statement = statement.order_by(desc(AnalyticsPresenceAuditDB.created_date)).offset(offset).limit(limit)
    audits = db.exec(statement).all()
    
    return audits

@router.get("/api/projects/{project_id}/analytics-presence-audits", response_model=Dict, tags=["AnalyticsPresenceAudit"])
def get_project_analytics_presence_audits(
    project_id: int,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Get analytics presence audits for a specific project (paginated)."""
    _ensure_analytics_presence_indexes(db)

    # Verify project exists
    project = db.get(ProjectDB, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail=MSG_PROJECT_NOT_FOUND)
    
    audits = db.exec(
        _analytics_presence_audit_list_statement(
            project_id,
            limit=limit,
            offset=offset,
        )
    ).all()
    
    scenarios_by_audit_id = _scenario_rows_by_audit_id_for_scoped_audits(db, list(audits))

    return {
        "project_id": project_id,
        "project_name": project.title,
        "count": len(audits),
        "audits": [
            _serialize_analytics_presence_audit_summary(
                audit,
                scenarios_by_audit_id.get(audit.id) if audit.id is not None else None,
            )
            for audit in audits
        ],
    }

@router.get("/api/analytics-presence-audit/{audit_id}/scenarios", response_model=List[AnalyticsPresenceScenario], tags=["AnalyticsPresenceAudit"])
def get_analytics_presence_audit_scenarios(audit_id: int, db: Session = Depends(get_db_readonly)):
    """Get all scenarios for a specific analytics presence audit"""
    # Verify audit exists
    audit = db.get(AnalyticsPresenceAuditDB, audit_id)
    if audit is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)
    
    # Order by id to preserve the same order as at save time. Ordering by scenario_id
    # groups duplicate IDs (one row per URL in multi-URL AEP) and breaks URL mapping.
    statement = select(AnalyticsPresenceScenarioDB).where(AnalyticsPresenceScenarioDB.audit_id == audit_id).order_by(AnalyticsPresenceScenarioDB.id)
    scenarios = db.exec(statement).all()

    # Write-time only: do not soft-fill interaction_filter_key on read.
    from core.audit.prescriptive_audit_fields import enrich_scenario_api_dict

    enriched: List[AnalyticsPresenceScenario] = []
    for scenario in scenarios:
        payload = enrich_scenario_api_dict(scenario.model_dump())
        enriched.append(AnalyticsPresenceScenario.model_validate(payload))

    return enriched


@router.get(
    "/api/analytics-presence-audit/{audit_id}/results-by-website-menu",
    tags=["AnalyticsPresenceAudit"],
    summary="Website menu labels, counts, and Diagnostic summary boxes",
)
def get_analytics_presence_results_by_website_menu(
    audit_id: int,
    db: Session = Depends(get_db_readonly),
):
    """Return website-menu labels with table counts plus Diagnostic boxes.

    Per label: urls / interactions / accurate / mistracked / dark_data /
    unutilized / state_distribution (no page URL lists).
    ``totals`` is the All-row aggregate. Page URLs stay on
    ``GET .../results-by-website-menu/urls?label=...``.
    """
    audit = db.get(AnalyticsPresenceAuditDB, audit_id)
    if audit is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)

    statement = (
        select(AnalyticsPresenceScenarioDB)
        .where(AnalyticsPresenceScenarioDB.audit_id == audit_id)
        .order_by(AnalyticsPresenceScenarioDB.id)
    )
    scenarios = db.exec(statement).all()

    from core.audit.website_menu_results import build_website_menu_labels

    return build_website_menu_labels(
        audit_id=int(audit.id),
        audit_url=str(audit.url or ""),
        scenarios=scenarios,
        audit=audit,
    )


@router.get(
    "/api/analytics-presence-audit/{audit_id}/results-by-website-menu/urls",
    tags=["AnalyticsPresenceAudit"],
    summary="URL list + per-URL scenario results for one website-menu label",
)
def get_analytics_presence_website_menu_label_urls(
    audit_id: int,
    label: str = Query(
        ...,
        min_length=1,
        description=(
            "Menu label key or display name, e.g. ``loans``, ``Loans``, "
            "``loans/personal-loan``, or ``Personal Loan``."
        ),
    ),
    max_pages: Optional[int] = Query(
        None,
        ge=1,
        le=10000,
        description="Optional cap on returned page URLs (full url count still reported).",
    ),
    db: Session = Depends(get_db_readonly),
):
    """Return sub-URLs for one website-menu label, with scenario rows per URL.

    ``pages`` stays the URL string list; ``page_results`` nests Diagnostic table
    fields (interaction type, tracking event, issue type, technical fix, etc.)
    under each URL. Child labels get the same shape on ``children[].page_results``.
    """
    audit = db.get(AnalyticsPresenceAuditDB, audit_id)
    if audit is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)

    statement = (
        select(AnalyticsPresenceScenarioDB)
        .where(AnalyticsPresenceScenarioDB.audit_id == audit_id)
        .order_by(AnalyticsPresenceScenarioDB.id)
    )
    scenarios = db.exec(statement).all()

    from core.audit.website_menu_results import build_website_menu_label_urls

    result = build_website_menu_label_urls(
        audit_id=int(audit.id),
        audit_url=str(audit.url or ""),
        scenarios=scenarios,
        label=label,
        max_pages=max_pages,
        audit=audit,
    )
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"No website-menu label matched '{label}' for audit {audit_id}.",
        )
    return result


@router.get(
    "/api/analytics-presence-audit/by-session/{audit_session_id}/export/excel",
    response_class=Response,
    tags=["AnalyticsPresenceAudit"],
    summary="Download audit report as Excel (by session ID)",
)
def export_audit_excel_by_session(audit_session_id: str, db: Session = Depends(get_db)):
    """
    Download the analytics presence audit report as an Excel (.xlsx) file using the audit session ID.
    Use the audit_session_id returned when you run the audit (e.g. audit_a1b26a9d-2700-47f6-97a6-4fe635f9e8).
    Returns: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet
    """
    from core.audit.excel_export import generate_audit_excel
    statement = select(AnalyticsPresenceAuditDB).where(
        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
    )
    audit = db.exec(statement).first()
    if audit is None:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)
    try:
        buffer, filename = generate_audit_excel(audit.id, db)
        content = buffer.getvalue()
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
            },
        )
    except ValueError as e:
        if "not found" in str(e).lower():
            raise HTTPException(status_code=404, detail=str(e))
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Excel export failed for audit_session_id=%s", audit_session_id)
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")


@router.delete("/api/analytics-presence-audit/{audit_id}", tags=["AnalyticsPresenceAudit"])
def delete_analytics_presence_audit(
    audit_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Delete an analytics presence audit and all its scenarios"""
    deny_viewer_write(current_user)
    from core.audit.presence import AuditPresence
    
    service = AuditPresence(db)
    success = service.delete_audit(audit_id)
    
    if not success:
        raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)
    
    return {"message": "Analytics presence audit deleted successfully"}

@router.get("/api/analytics-presence-audit/{audit_session_id}/logs", tags=["AnalyticsPresenceAudit"])
def get_audit_logs(audit_session_id: str):
    """Get audit logs for a specific audit session"""
    from core.audit.logger import AuditLogManager
    
    try:
        logs = AuditLogManager.get_audit_logs(audit_session_id)
        return {
            "audit_session_id": audit_session_id,
            "logs": logs,
            "count": len(logs)
        }
    except Exception as e:
        logger.error(f"Error retrieving audit logs: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve audit logs")

@router.get("/api/analytics-presence-audit/{audit_session_id}/status", tags=["AnalyticsPresenceAudit"])
def get_audit_status(audit_session_id: str, db: Session = Depends(get_db_readonly)):
    """Get real-time audit status and progress"""
    from sqlmodel import select
    from models import AuditSessionLogDB
    
    try:
        # Read a recent window + the first few logs so we always capture the early
        # crawler "total_urls" entry regardless of session length.
        logs = []
        try:
            # Latest 50 logs (most-recent-first, then reversed to chronological)
            recent_logs_stmt = (
                select(AuditSessionLogDB)
                .where(AuditSessionLogDB.audit_session_id == audit_session_id)
                .order_by(AuditSessionLogDB.created_date.desc())
                .limit(50)
            )
            db_logs_recent = list(reversed(db.exec(recent_logs_stmt).all()))

            # Oldest 10 logs — where crawler completion (total_urls) is logged
            early_logs_stmt = (
                select(AuditSessionLogDB)
                .where(AuditSessionLogDB.audit_session_id == audit_session_id)
                .order_by(AuditSessionLogDB.created_date.asc())
                .limit(10)
            )
            db_logs_early = db.exec(early_logs_stmt).all()

            # Merge, deduplicate by id, keep chronological order
            seen_ids: set = set()
            merged: list = []
            for log_row in db_logs_early + db_logs_recent:
                rid = getattr(log_row, "id", None)
                if rid is not None and rid in seen_ids:
                    continue
                if rid is not None:
                    seen_ids.add(rid)
                merged.append(log_row)
            # Sort merged list chronologically
            merged.sort(key=lambda r: getattr(r, "created_date", None) or "")

            logs = [{
                "timestamp": log.created_date.isoformat() if getattr(log, "created_date", None) else None,
                "level": log.level,
                "message": log.message,
                "data": getattr(log, "data", None) or None,
            } for log in merged]
        except Exception as log_error:
            logger.warning(f"Could not fetch audit logs for {audit_session_id}: {log_error}")
        
        # Get audit record from database with timeout protection
        audit = None
        try:
            statement = select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
            )
            audit = db.exec(statement).first()
        except Exception as db_error:
            logger.error(f"Database error fetching audit {audit_session_id}: {db_error}")
            # Return a minimal status to prevent frontend polling failures
            return {
                "audit_session_id": audit_session_id,
                "status": "RUNNING",
                "progress_percentage": 0,
                "current_activity": "Processing...",
                "error": "Database temporarily unavailable"
            }
        
        # Calculate real-time status from logs
        real_time_status = {
            "audit_session_id": audit_session_id,
            "status": "RUNNING",
            "progress_percentage": 0,
            "current_activity": "Initializing...",
            "total_logs": len(logs),
            "last_activity": None,
            "start_time": None,
            "estimated_completion": None,
            # URL counters — extracted from structured log data below
            "total_urls": None,
            "completed_urls": None,
            "current_url_index": None,
        }
        
        if logs:
            # Get the latest log entry
            latest_log = logs[-1]
            real_time_status["last_activity"] = latest_log.get("message", "")
            real_time_status["start_time"] = logs[0].get("timestamp", "") if logs else None
            
            # Extract progress information from logs
            for log in reversed(logs):  # Check from most recent
                message = log.get("message", "")
                if "progress_percentage" in str(log):
                    # Try to extract progress from log data
                    try:
                        if "data" in log and isinstance(log["data"], dict):
                            if "progress_percentage" in log["data"]:
                                real_time_status["progress_percentage"] = log["data"]["progress_percentage"]
                        elif "progress_percentage" in message:
                            # Extract from message
                            import re
                            match = re.search(r'progress_percentage["\']?\s*:\s*(\d+)', message)
                            if match:
                                real_time_status["progress_percentage"] = int(match.group(1))
                    except Exception as e:
                        # Continue if progress extraction fails
                        pass
                
                if "current_activity" in str(log):
                    try:
                        if "data" in log and isinstance(log["data"], dict):
                            if "current_activity" in log["data"]:
                                real_time_status["current_activity"] = log["data"]["current_activity"]
                    except Exception as e:
                        # Continue if activity extraction fails
                        pass
                
                # Check for completion ONLY on explicit audit-completion markers.
                # We intentionally do NOT match generic words like "completed"/"finished"
                # because the crawler has log lines such as "URL discovery completed"
                # which caused premature completion (and UI displayed score=0).
                completion_markers = (
                    "analytics presence audit completed",
                    "audit completed successfully",
                    "all analysis complete",
                )
                msg_lower = str(message).lower()
                if any(marker in msg_lower for marker in completion_markers):
                    real_time_status["status"] = "COMPLETED"
                    real_time_status["progress_percentage"] = 100
                    real_time_status["current_activity"] = "Audit completed"
                    break
            
            # --- Extract URL counters from structured log data (single forward pass) ---
            # These drive the "Unique pages found" / "Pages crawled" card in the frontend.
            # We scan forward so that the LAST written value wins (most up-to-date).
            _extracted_total: "int | None" = None
            _extracted_completed: "int | None" = None
            _extracted_current_idx: "int | None" = None
            for log in logs:
                data = log.get("data")
                if not isinstance(data, dict):
                    continue
                if data.get("total_urls") is not None:
                    try:
                        v = int(data["total_urls"])
                        if v > 0:
                            _extracted_total = max(_extracted_total or 0, v)
                    except (TypeError, ValueError):
                        pass
                if data.get("completed_urls") is not None:
                    try:
                        v = int(data["completed_urls"])
                        if v >= 0:
                            _extracted_completed = v
                    except (TypeError, ValueError):
                        pass
                if data.get("current_url_index") is not None:
                    try:
                        v = int(data["current_url_index"])
                        if v >= 0:
                            _extracted_current_idx = v
                    except (TypeError, ValueError):
                        pass
            if _extracted_total is not None:
                real_time_status["total_urls"] = _extracted_total
            if _extracted_completed is not None:
                real_time_status["completed_urls"] = _extracted_completed
            if _extracted_current_idx is not None:
                real_time_status["current_url_index"] = _extracted_current_idx

        # Live partial runs persist counters on the audit row before batch-level logs arrive.
        if audit and str(getattr(audit, "overall_status", "") or "").upper() == "RUNNING":
            evidence = getattr(audit, "evidence_summary", None) or {}
            if isinstance(evidence, dict):
                try:
                    es_total = int(evidence.get("total_urls")) if evidence.get("total_urls") is not None else None
                except (TypeError, ValueError):
                    es_total = None
                if es_total is None or es_total <= 0:
                    from types import SimpleNamespace

                    from core.audit.scan_types import resolve_planned_progress_url_total

                    td = audit.technical_details if isinstance(audit.technical_details, dict) else {}
                    req = SimpleNamespace(
                        audit_depth=td.get("audit_depth_requested") or td.get("audit_depth"),
                        scan_type=td.get("scan_type"),
                        urls=td.get("requested_urls"),
                    )
                    planned = resolve_planned_progress_url_total(req, td)
                    if planned is not None and planned > 0:
                        es_total = int(planned)
                    for alias in (
                        "urls_discovered",
                        "discovered_urls",
                        "requested_pages",
                        "total_pages_scanned",
                    ):
                        if evidence.get(alias) is None:
                            continue
                        try:
                            alias_v = int(evidence.get(alias))
                        except (TypeError, ValueError):
                            continue
                        if alias_v > 0:
                            es_total = alias_v
                            break
                try:
                    es_completed = (
                        int(evidence.get("completed_urls"))
                        if evidence.get("completed_urls") is not None
                        else None
                    )
                except (TypeError, ValueError):
                    es_completed = None
                if es_total is not None and es_total > 0:
                    prev_total = real_time_status.get("total_urls")
                    real_time_status["total_urls"] = (
                        max(int(prev_total), es_total)
                        if prev_total is not None
                        else es_total
                    )
                if es_completed is not None and es_completed >= 0:
                    prev_completed = real_time_status.get("completed_urls")
                    real_time_status["completed_urls"] = (
                        max(int(prev_completed), es_completed)
                        if prev_completed is not None
                        else es_completed
                    )
                activity = evidence.get("current_activity")
                if activity and real_time_status.get("current_activity") in (
                    None,
                    "",
                    "Initializing...",
                ):
                    real_time_status["current_activity"] = str(activity)
                from core.audit.coverage.progress import overlay_progress_on_status

                overlay_progress_on_status(real_time_status, evidence)

            # Also map discovery-shaped structured log fields when evidence is still empty.
            if real_time_status.get("total_urls") is None:
                for log in logs or []:
                    data = log.get("data") if isinstance(log, dict) else None
                    if not isinstance(data, dict):
                        continue
                    for key in ("total_urls", "unique_urls", "discovered_urls", "urls_discovered"):
                        if data.get(key) is None:
                            continue
                        try:
                            v = int(data[key])
                        except (TypeError, ValueError):
                            continue
                        if v > 0:
                            real_time_status["total_urls"] = v
                    if real_time_status.get("completed_urls") is None and data.get("completed_urls") is not None:
                        try:
                            real_time_status["completed_urls"] = int(data["completed_urls"])
                        except (TypeError, ValueError):
                            pass

            if real_time_status.get("completed_urls") is None and real_time_status.get("total_urls"):
                # Discovery phase: pages found but none diagnosed yet.
                real_time_status["completed_urls"] = 0

            # Durable page ledger: surface inflight/queued so large caps don't look stuck.
            try:
                from core.jobs.audit_task_config import (
                    durable_orchestration_enabled,
                    load_audit_task_limits,
                )

                if durable_orchestration_enabled():
                    from core.audit.deep_scan.durable_status import (
                        apply_ledger_to_realtime_status,
                    )
                    from core.audit.deep_scan.page_ledger import get_page_ledger

                    limits = load_audit_task_limits()
                    apply_ledger_to_realtime_status(
                        real_time_status,
                        get_page_ledger(audit_session_id).snapshot(),
                        max_inflight=int(limits.max_inflight_pages_per_audit),
                    )
                    # Fail fast when the orchestrate Celery task already FAILED
                    # (foreign/stale worker) instead of waiting for Beat watchdog.
                    try:
                        from core.jobs.audit_watchdog import (
                            check_orchestrate_task_failure,
                        )

                        abort_info = check_orchestrate_task_failure(audit=audit)
                        if abort_info.get("aborted"):
                            real_time_status["status"] = "FAILED"
                            real_time_status["progress_percentage"] = 100
                            real_time_status["current_activity"] = (
                                "Audit aborted: orchestrate Celery task failed"
                            )
                            real_time_status["error_message"] = str(
                                abort_info.get("reason") or "orchestrate_task_failed"
                            )
                            logger.warning(
                                "Audit %s aborted on status poll: %s",
                                audit_session_id,
                                abort_info.get("reason"),
                            )
                            return real_time_status
                    except Exception as orch_exc:
                        logger.debug(
                            "orchestrate failure check skipped for %s: %s",
                            audit_session_id,
                            orch_exc,
                        )
            except Exception as ledger_exc:
                logger.debug(
                    "durable ledger status overlay skipped for %s: %s",
                    audit_session_id,
                    ledger_exc,
                )

        total_for_progress = real_time_status.get("total_urls")
        completed_for_progress = real_time_status.get("completed_urls")
        if (
            real_time_status.get("status") == "RUNNING"
            and total_for_progress
            and completed_for_progress is not None
        ):
            try:
                from core.audit.coverage.progress import overlay_progress_on_status

                overlay_progress_on_status(real_time_status)
            except Exception:
                try:
                    t = int(total_for_progress)
                    c = int(completed_for_progress)
                    if t > 0 and c >= 0:
                        real_time_status["progress_percentage"] = (
                            99 if c >= t else int((c / t) * 100)
                        )
                except (TypeError, ValueError):
                    pass
        
        # If audit exists in database, update status
        if audit:
            # Check if audit failed due to technical error (celery task error)
            # Technical failures are indicated by overall_status = 'FAILED' and error info in technical_details
            if audit.overall_status == 'FAILED' and audit.technical_details and 'error_message' in audit.technical_details:
                real_time_status["status"] = "FAILED"
                real_time_status["progress_percentage"] = 100
                real_time_status["current_activity"] = "Audit failed due to technical error"
                real_time_status["error_message"] = audit.technical_details.get('error_message', 'Unknown error')
                logger.warning(f"Audit {audit_session_id} failed with technical error: {audit.technical_details.get('error_message')}")
            else:
                # Audit completed successfully, use overall_status for business logic
                real_time_status["status"] = audit.overall_status
                real_time_status["health_score"] = audit.health_score
                if audit.total_scenarios:
                    real_time_status["total_scenarios"] = audit.total_scenarios
                    real_time_status["passed_scenarios"] = audit.passed_scenarios
                    real_time_status["failed_scenarios"] = audit.failed_scenarios
                    real_time_status["warning_scenarios"] = audit.warning_scenarios
                else:
                    real_time_status.setdefault("total_scenarios", 0)
                    real_time_status.setdefault("passed_scenarios", 0)
                    real_time_status.setdefault("failed_scenarios", 0)
                    real_time_status.setdefault("warning_scenarios", audit.warning_scenarios or 0)
                
                # Check for completion - if audit has any business result, it's completed
                # Business results (PASS, WARN, FAIL, etc.) indicate the audit is finished
                # UNKNOWN is terminal for legacy / earlier tag-scan complete rows.
                mapped = apply_realtime_overall_status(
                    real_time_status, audit.overall_status
                )
                if mapped == "COMPLETED":
                    logger.info(
                        "Audit %s completed with business result: %s",
                        audit_session_id,
                        audit.overall_status,
                    )
                elif mapped == "CANCELLED":
                    logger.info("Audit %s cancelled", audit_session_id)
                else:
                    # Still running - keep current progress / activity from evidence
                    evidence = getattr(audit, "evidence_summary", None) or {}
                    if isinstance(evidence, dict):
                        activity = evidence.get("current_activity")
                        if activity:
                            real_time_status["current_activity"] = str(activity)
                    logger.info(
                        "Audit %s still running with status: %s",
                        audit_session_id,
                        audit.overall_status,
                    )        
        return real_time_status
        
    except Exception as e:
        logger.error(f"Error retrieving audit status: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve audit status")


@router.get(
    "/api/analytics-presence-audit/{audit_session_id}/pages",
    tags=["AnalyticsPresenceAudit"],
)
def get_audit_pages(
    audit_session_id: str,
    db: Session = Depends(get_db_readonly),
):
    """Get durable Deep Scan page ledger details for UI inspection."""
    try:
        from sqlmodel import select

        from core.audit.deep_scan.page_ledger import get_page_ledger
        from core.jobs.audit_task_config import durable_orchestration_enabled

        statement = select(AnalyticsPresenceAuditDB).where(
            AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
        )
        audit = db.exec(statement).first()
        if not audit:
            raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)

        if not durable_orchestration_enabled():
            return {
                "audit_session_id": audit_session_id,
                "status": "unavailable",
                "message": (
                    "Page ledger is available when durable Deep Scan orchestration is enabled."
                ),
                "page_count": 0,
                "queued": 0,
                "leased": 0,
                "completed": 0,
                "failed": 0,
                "pages": [],
            }

        snapshot = get_page_ledger(audit_session_id).snapshot().as_dict()
        return {
            "audit_session_id": audit_session_id,
            "status": "ok",
            "overall_status": getattr(audit, "overall_status", None),
            **snapshot,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving audit pages for {audit_session_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve audit pages")


@router.post("/api/analytics-presence-audit/{audit_session_id}/cancel", tags=["AnalyticsPresenceAudit"])
def cancel_audit(
    audit_session_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Cancel a running audit by setting its status to CANCELLED"""
    require_audit_operator(current_user)
    try:
        from sqlmodel import select
        
        # Find the audit record
        statement = select(AnalyticsPresenceAuditDB).where(
            AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
        )
        audit = db.exec(statement).first()
        
        if not audit:
            raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)
        
        # Check if audit is already completed or cancelled
        if audit.overall_status in ["COMPLETED", "CANCELLED", "FAILED"]:
            return {
                "audit_session_id": audit_session_id,
                "status": "already_completed",
                "message": f"Audit is already {audit.overall_status.lower()}"
            }
        
        # Set cancellation flag in AuditOrchestrator
        from core.audit.orchestrator import AuditOrchestrator
        AuditOrchestrator.cancel_audit(audit_session_id)
        
        # Update audit status to CANCELLED
        audit.overall_status = "CANCELLED"
        audit.recommendations = ["Audit was cancelled by user"]
        db.add(audit)
        db.commit()
        
        logger.info(f"Audit {audit_session_id} cancelled successfully")
        
        return {
            "audit_session_id": audit_session_id,
            "status": "cancelled",
            "message": "Audit cancelled successfully"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error cancelling audit {audit_session_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to cancel audit: {str(e)}")


@router.post(
    "/api/analytics-presence-audit/{audit_session_id}/retry-failed-pages",
    tags=["AnalyticsPresenceAudit"],
)
def retry_failed_pages(
    audit_session_id: str,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """Requeue durable Deep Scan pages that failed so workers can retry them (Phase 7)."""
    require_audit_operator(current_user)
    try:
        from sqlmodel import select

        from core.audit.deep_scan.page_ledger import get_page_ledger
        from core.jobs.audit_task_config import durable_orchestration_enabled
        from core.jobs.audit_watchdog import redispatch_queued_pages

        statement = select(AnalyticsPresenceAuditDB).where(
            AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
        )
        audit = db.exec(statement).first()
        if not audit:
            raise HTTPException(status_code=404, detail=MSG_AUDIT_NOT_FOUND)

        if not durable_orchestration_enabled():
            return {
                "audit_session_id": audit_session_id,
                "status": "unavailable",
                "message": "Retry is available when durable Deep Scan orchestration is enabled.",
                "requeued": [],
            }

        ledger = get_page_ledger(audit_session_id)
        requeued = ledger.requeue_failed_pages()
        redispatch_queued_pages(
            audit_session_id=audit_session_id,
            audit_id=int(audit.id or 0),
        )

        return {
            "audit_session_id": audit_session_id,
            "status": "requeued" if requeued else "nothing_to_retry",
            "message": (
                f"Requeued {len(requeued)} failed page(s) for retry."
                if requeued
                else "No failed pages were available to retry."
            ),
            "requeued": requeued,
            "count": len(requeued),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrying failed pages for {audit_session_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to retry pages: {str(e)}")


# WebSocket endpoint moved to websocket_routes.py to avoid duplication
