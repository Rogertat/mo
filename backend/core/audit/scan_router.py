"""Route explicit scan_type requests into dedicated scan pipelines."""

from __future__ import annotations

import asyncio
import logging
import platform
import sys
from typing import List, Optional

from core.audit.scan_types import resolve_scan_type, uses_scan_router
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)


class ScanRouter:
    """Branching point for additive scan_type execution."""

    @staticmethod
    def should_route(request: AnalyticsPresenceAuditRequest) -> bool:
        return uses_scan_router(resolve_scan_type(request))

    @staticmethod
    def schedule_in_executor(
        loop: asyncio.AbstractEventLoop,
        request: AnalyticsPresenceAuditRequest,
        audit_session_id: str,
        audit_id: int,
        *,
        actor_user_id: Optional[int] = None,
        actor_email: Optional[str] = None,
        interaction_scope: Optional[List[str]] = None,
        show_infrastructure_issues: bool = False,
    ) -> None:
        loop.run_in_executor(
            None,
            ScanRouter._run_in_thread,
            request,
            audit_session_id,
            audit_id,
            actor_user_id,
            actor_email,
            interaction_scope,
            show_infrastructure_issues,
        )

    @staticmethod
    def _run_in_thread(
        request: AnalyticsPresenceAuditRequest,
        audit_session_id: str,
        audit_id: int,
        actor_user_id: Optional[int] = None,
        actor_email: Optional[str] = None,
        interaction_scope: Optional[List[str]] = None,
        show_infrastructure_issues: bool = False,
    ) -> None:
        if platform.system() == "Windows" and sys.version_info >= (3, 8):
            policy = asyncio.WindowsProactorEventLoopPolicy()
            loop = policy.new_event_loop()
        else:
            loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(
                ScanRouter.start_scan(
                    request,
                    audit_session_id,
                    audit_id,
                    actor_user_id=actor_user_id,
                    actor_email=actor_email,
                    interaction_scope=interaction_scope,
                    show_infrastructure_issues=show_infrastructure_issues,
                )
            )
        except Exception as exc:
            logger.exception(
                "ScanRouter in-thread scan failed session=%s: %s",
                audit_session_id,
                exc,
            )
            try:
                from core.audit.aggregation.runtime_finish import (
                    persist_terminal_audit_failure,
                )

                persist_terminal_audit_failure(
                    audit_id=int(audit_id or 0),
                    audit_session_id=audit_session_id,
                    reason=str(exc)[:1000],
                    phase="scan_router_in_thread",
                    scan_type=resolve_scan_type(request),
                    audit_type=getattr(request, "audit_type", None),
                    recommendations=[f"Audit failed: {str(exc)[:500]}"],
                )
            except Exception as persist_exc:
                logger.warning(
                    "Failed to persist ScanRouter failure session=%s: %s",
                    audit_session_id,
                    persist_exc,
                )
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            loop.close()

    @staticmethod
    async def start_scan(
        request: AnalyticsPresenceAuditRequest,
        audit_session_id: str,
        audit_id: int,
        *,
        actor_user_id: Optional[int] = None,
        actor_email: Optional[str] = None,
        interaction_scope: Optional[List[str]] = None,
        show_infrastructure_issues: bool = False,
    ) -> None:
        scan_type = resolve_scan_type(request)
        if scan_type == "tag_scan":
            from core.audit.tag_scan.service import TagScanService

            logger.info(
                "ScanRouter routing tag_scan for audit_session_id=%s audit_id=%s",
                audit_session_id,
                audit_id,
            )
            service = TagScanService()
            await service.run_tag_scan(
                request,
                audit_session_id,
                audit_id,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                interaction_scope=interaction_scope,
                show_infrastructure_issues=show_infrastructure_issues,
            )
            return

        if scan_type == "deep_scan":
            from core.audit.deep_scan.service import DeepScanService

            logger.info(
                "ScanRouter routing deep_scan for audit_session_id=%s audit_id=%s",
                audit_session_id,
                audit_id,
            )
            service = DeepScanService()
            await service.run_deep_scan(
                request,
                audit_session_id,
                audit_id,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                interaction_scope=interaction_scope,
                show_infrastructure_issues=show_infrastructure_issues,
            )
            return

        if scan_type == "page_scan":
            from core.audit.page_scan.service import PageScanService

            logger.info(
                "ScanRouter routing page_scan for audit_session_id=%s audit_id=%s",
                audit_session_id,
                audit_id,
            )
            service = PageScanService()
            await service.run_page_scan(
                request,
                audit_session_id,
                audit_id,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                interaction_scope=interaction_scope,
                show_infrastructure_issues=show_infrastructure_issues,
            )
            return

        raise ValueError(
            f"ScanRouter does not handle scan_type '{scan_type}' yet; use the legacy audit path."
        )
