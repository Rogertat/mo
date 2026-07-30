"""Page Scan orchestration service.

Phase 1 (document-aligned): route ``page_scan`` through ScanRouter while preserving
the existing AuditOrchestrator behavior (same URLs, depth, interactions, CDP/nodriver
flag). Later phases can swap internals without changing the API entry path.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from core.audit.coverage.runtime_session import RuntimeScanSession
from core.audit.scan_types import (
    SCAN_TYPE_PAGE,
    resolve_page_scan_urls,
    resolve_target_url,
)
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)


class PageScanService:
    """Page Scan execution path — up to five selected pages, no BFS discovery."""

    async def run_page_scan(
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
        urls_val = resolve_page_scan_urls(request)
        audit_depth = "single"

        logger.info(
            "Page Scan starting for audit_session_id=%s url=%s depth=%s urls=%s",
            audit_session_id,
            target_url,
            audit_depth,
            len(urls_val),
        )

        if AuditOrchestrator.is_audit_cancelled(audit_session_id):
            logger.info("Page Scan cancelled before start: %s", audit_session_id)
            return

        runtime_session = RuntimeScanSession(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            scan_type=SCAN_TYPE_PAGE,
        )
        journeys = list(getattr(request, "journeys", None) or [])
        runtime_session.stamp_request_metadata(
            journeys=journeys,
            discovery_source="page_scan_request",
        )
        runtime_session.record_declared_urls(urls_val, discovery_source="page_scan_request")

        service = AuditOrchestrator()
        audit_type_val = getattr(request, "audit_type", None) or "launch"
        discovery_mode = (
            getattr(request, "discovery_mode", DEFAULT_DISCOVERY_MODE)
            or DEFAULT_DISCOVERY_MODE
        )

        await service.create_comprehensive_audit(
            project_id=request.project_id,
            url=target_url,
            urls=urls_val,
            audit_depth=audit_depth,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            audit_type=audit_type_val,
            interaction_scope=interaction_scope,
            show_infrastructure_issues=show_infrastructure_issues,
            discovery_mode=discovery_mode,
        )

        if journeys:
            try:
                from core.audit.deep_scan.journey_executor import execute_journeys_for_scan

                # Page Scan contract: at most one journey (enforced in scan_types).
                await execute_journeys_for_scan(
                    journeys=journeys[:1],
                    entry_url=target_url,
                    audit_id=audit_id,
                    audit_session_id=audit_session_id,
                    ledger=runtime_session.ledger,
                    allow_risky_override=False,
                )
            except Exception as journey_err:
                logger.warning("Page Scan journey execution failed: %s", journey_err)

        runtime_session.finish(
            project_id=request.project_id,
            run_verification=True,
            emit_websocket=True,
        )
