"""Page Scan orchestration service.

Phase 1 (document-aligned): route ``page_scan`` through ScanRouter while preserving
the existing AuditOrchestrator behavior (same URLs, depth, interactions, CDP/nodriver
flag). Later phases can swap internals without changing the API entry path.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from core.audit.coverage.stamp import stamp_runtime_scan_metadata
from core.audit.scan_types import (
    SCAN_TYPE_PAGE,
    resolve_effective_audit_depth,
    resolve_target_url,
)
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)


class PageScanService:
    """Page Scan execution path — selected pages (or full-site Page Scan) + user scope."""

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
        # Preserve legacy orchestrator inputs: explicit URL list + caller depth.
        # (Full-site Page Scan uses depth=all with urls=None/empty and crawls.)
        urls_val = getattr(request, "urls", None)
        audit_depth = resolve_effective_audit_depth(request)
        if audit_depth == "manual_entry":
            audit_depth = "single"

        logger.info(
            "Page Scan starting for audit_session_id=%s url=%s depth=%s urls=%s",
            audit_session_id,
            target_url,
            audit_depth,
            len(urls_val) if isinstance(urls_val, list) else 0,
        )

        if AuditOrchestrator.is_audit_cancelled(audit_session_id):
            logger.info("Page Scan cancelled before start: %s", audit_session_id)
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
            urls=urls_val,
            audit_depth=audit_depth,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            audit_type=audit_type_val,
            interaction_scope=interaction_scope,
            show_infrastructure_issues=show_infrastructure_issues,
            discovery_mode=discovery_mode,
        )

        stamp_runtime_scan_metadata(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            scan_type=SCAN_TYPE_PAGE,
        )
