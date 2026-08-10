"""Crawl-file logging for durable Celery Page / Deep Scan (manual or scheduled).

Creates the same ``logs/main/<adobe|gtm|aep>_crawl/audit_*.txt`` files that Tag Scan
and in-process Page Scan already write via ``AuditLogger``. Gated by
``ENABLE_LOGS`` + ``INTERACTION_LOG`` inside ``AuditLogger.setup_file_logging``.
"""

from __future__ import annotations

import logging
from typing import Any, Optional, Sequence

logger = logging.getLogger(__name__)


def audit_type_for_platforms(platforms: Optional[Sequence[str]]) -> str:
    """Canonical platform id for crawl-folder routing (launch | gtm | aep_websdk)."""
    from core.platform.ids import PLATFORM_LAUNCH, resolve_collection_platform_id

    if not platforms:
        return PLATFORM_LAUNCH
    return resolve_collection_platform_id(platforms)


def resolve_project_id_for_audit(audit_id: int = 0) -> Optional[int]:
    """Best-effort project_id lookup for AuditLogger metadata."""
    if not audit_id:
        return None
    try:
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB

        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, int(audit_id))
            if audit is None:
                return None
            pid = getattr(audit, "project_id", None)
            return int(pid) if pid is not None else None
    except Exception as exc:
        logger.debug("project_id lookup skipped audit_id=%s: %s", audit_id, exc)
        return None


def make_durable_audit_logger(
    audit_session_id: str,
    *,
    platforms: Optional[Sequence[str]] = None,
    project_id: Optional[int] = None,
    audit_id: int = 0,
    task_id: Optional[str] = None,
) -> Any:
    """Build an AuditLogger routed to the correct platform crawl folder."""
    from core.audit.logger import AuditLogger

    audit_type = audit_type_for_platforms(platforms)
    resolved_project = project_id
    if resolved_project is None and audit_id:
        resolved_project = resolve_project_id_for_audit(audit_id)
    return AuditLogger(
        audit_session_id=audit_session_id,
        project_id=resolved_project,
        task_id=task_id,
        audit_type=audit_type,
    )


def log_durable_event(
    audit_logger: Any,
    message: str,
    *,
    level: str = "info",
    data: Optional[dict] = None,
    url: Optional[str] = None,
) -> None:
    """Safe mirror into AuditLogger (never raises into the scan path)."""
    if audit_logger is None:
        return
    try:
        fn = getattr(audit_logger, str(level or "info").lower(), None) or audit_logger.info
        if data is not None or url is not None:
            fn(message, data=data or {}, url=url)
        else:
            fn(message)
    except Exception as exc:
        logger.debug("durable crawl log skipped: %s", exc)
