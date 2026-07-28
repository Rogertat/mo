"""Deep Scan orchestration service."""

from __future__ import annotations

import logging
from typing import List, Optional

from core.audit.scan_types import SCAN_TYPE_DEEP, resolve_target_url
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)


class DeepScanService:
    """Deep Scan execution path — full-site crawl with all interactions."""

    async def run_deep_scan(
        self,
        request: AnalyticsPresenceAuditRequest,
        audit_session_id: str,
        audit_id: int,
        *,
        actor_user_id: Optional[int] = None,
        actor_email: Optional[str] = None,
        interaction_scope: Optional[List[str]] = None,
        show_infrastructure_issues: bool = False,
    ) -> None:
        _ = (actor_user_id, actor_email)
        from core.audit.orchestrator import AuditOrchestrator
        from core.interaction.discovery.discovery_engine import DEFAULT_DISCOVERY_MODE

        target_url = resolve_target_url(request)
        logger.info(
            "Deep Scan starting for audit_session_id=%s url=%s",
            audit_session_id,
            target_url,
        )

        if AuditOrchestrator.is_audit_cancelled(audit_session_id):
            logger.info("Deep Scan cancelled before start: %s", audit_session_id)
            return

        service = AuditOrchestrator()
        audit_type_val = getattr(request, "audit_type", None) or "launch"
        discovery_mode = (
            getattr(request, "discovery_mode", DEFAULT_DISCOVERY_MODE)
            or DEFAULT_DISCOVERY_MODE
        )

        await service.create_comprehensive_audit(
            project_id=request.project_id,
            url=target_url,
            urls=None,
            audit_depth="all",
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            audit_type=audit_type_val,
            interaction_scope=interaction_scope,
            show_infrastructure_issues=show_infrastructure_issues,
            discovery_mode=discovery_mode,
        )

        self._stamp_scan_type(audit_id, audit_session_id)

    def _stamp_scan_type(self, audit_id: int, audit_session_id: str) -> None:
        from database import get_db_session
        from models import AnalyticsPresenceAuditDB
        from sqlmodel import select

        with get_db_session() as session:
            audit = session.get(AnalyticsPresenceAuditDB, audit_id)
            if audit is None:
                statement = select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                )
                audit = session.exec(statement).first()
            if audit is None:
                return

            technical_details = dict(audit.technical_details or {})
            technical_details["scan_type"] = SCAN_TYPE_DEEP
            audit.technical_details = technical_details

            evidence_summary = dict(audit.evidence_summary or {})
            evidence_summary["scan_type"] = SCAN_TYPE_DEEP
            audit.evidence_summary = evidence_summary

            session.add(audit)
            session.commit()
