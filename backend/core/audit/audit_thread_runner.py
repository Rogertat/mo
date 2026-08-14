"""In-process audit thread runner (manual / scheduled legacy path)."""

from __future__ import annotations

import asyncio
import logging
import platform
import sys
import traceback
from typing import Any, List, Optional

from sqlmodel import select

from core.audit.logger import AuditLogger
from core.audit.orchestrator import AuditOrchestrator, shutdown_audit_playwright_resources
from core.governance.activity_log import log_activity_for_actor
from core.interaction.discovery.discovery_engine import DEFAULT_DISCOVERY_MODE
from database import get_db_session
from models import AnalyticsPresenceAuditDB
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)


def shutdown_audit_event_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Close a per-audit event loop after Playwright resources are released."""
    try:
        loop.run_until_complete(shutdown_audit_playwright_resources())
    except Exception as exc:
        logger.debug("Post-audit Playwright shutdown: %s", exc)
    try:
        loop.run_until_complete(loop.shutdown_asyncgens())
    except Exception:
        pass
    loop.close()


def run_audit_in_thread(
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    interaction_scope: Optional[List[str]] = None,
    show_infrastructure_issues: bool = False,
) -> None:
    """Run the full audit in a dedicated thread with its own event loop."""
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        policy = asyncio.WindowsProactorEventLoopPolicy()
        loop = policy.new_event_loop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        loop.run_until_complete(
            run_audit_background(
                request,
                audit_session_id,
                audit_id,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                interaction_scope=interaction_scope,
                show_infrastructure_issues=show_infrastructure_issues,
            )
        )
    finally:
        shutdown_audit_event_loop(loop)


async def run_audit_background(
    request: AnalyticsPresenceAuditRequest,
    audit_session_id: str,
    audit_id: int,
    *,
    actor_user_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    interaction_scope: Optional[List[str]] = None,
    show_infrastructure_issues: bool = False,
) -> Any:
    """Run the actual audit in the background."""
    try:
        if AuditOrchestrator.is_audit_cancelled(audit_session_id):
            logger.info("Background audit cancelled before starting: %s", audit_session_id)
            return

        audit_depth_value = request.audit_depth or "single"
        logger.info(
            "Starting background audit depth=%s session=%s",
            audit_depth_value,
            audit_session_id,
        )

        if AuditOrchestrator.is_audit_cancelled(audit_session_id):
            logger.info(
                "Background audit cancelled before service creation: %s",
                audit_session_id,
            )
            return

        service = AuditOrchestrator()
        passed_depth = audit_depth_value if audit_depth_value else "single"
        audit_type_val = getattr(request, "audit_type", None) or "launch"
        urls_val = getattr(request, "urls", None)
        result = await service.create_comprehensive_audit(
            project_id=request.project_id,
            url=request.url,
            urls=urls_val,
            audit_depth=passed_depth,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            audit_type=audit_type_val,
            interaction_scope=interaction_scope,
            show_infrastructure_issues=show_infrastructure_issues,
            discovery_mode=getattr(request, "discovery_mode", DEFAULT_DISCOVERY_MODE)
            or DEFAULT_DISCOVERY_MODE,
        )

        logger.info("Background audit completed successfully for session: %s", audit_session_id)
        with get_db_session() as complete_db:
            log_activity_for_actor(
                complete_db,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                category="audit",
                action="AUDIT_RUN_COMPLETE",
                description=f"Completed analytics audit for project {request.project_id}",
                details={
                    "project_id": request.project_id,
                    "url": request.url,
                    "audit_session_id": audit_session_id,
                    "audit_id": audit_id,
                    "audit_type": getattr(request, "audit_type", None) or "launch",
                },
            )
        return result

    except Exception as e:
        logger.error("Background audit failed: %s", e)
        try:
            failure_message = f"Background audit failed: {str(e)}"
            failure_trace = traceback.format_exc()
            AuditLogger(
                audit_session_id=audit_session_id,
                project_id=request.project_id,
                audit_type=getattr(request, "audit_type", None) or "launch",
            ).error(
                failure_message,
                data={
                    "audit_id": audit_id,
                    "audit_session_id": audit_session_id,
                    "project_id": request.project_id,
                    "url": request.url,
                    "audit_type": getattr(request, "audit_type", None) or "launch",
                    "interaction_scope": interaction_scope,
                    "show_infrastructure_issues": show_infrastructure_issues,
                    "exception_type": type(e).__name__,
                    "exception": str(e),
                    "traceback": failure_trace,
                    "failure_stage": "run_audit_background",
                },
                url=request.url,
            )

            with get_db_session() as fail_db:
                row = fail_db.exec(
                    select(AnalyticsPresenceAuditDB).where(
                        AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                    )
                ).first()
                if row is not None and str(row.overall_status or "").upper() in {
                    "RUNNING",
                    "PENDING",
                    "",
                }:
                    row.overall_status = "FAILED"
                    row.recommendations = [
                        f"Audit failed: {str(e)[:500]}",
                    ]
                    technical = dict(row.technical_details or {})
                    technical["background_failure"] = {
                        "stage": "run_audit_background",
                        "exception_type": type(e).__name__,
                        "message": str(e)[:1000],
                        "traceback": failure_trace[-4000:],
                    }
                    row.technical_details = technical
                    fail_db.add(row)
                    fail_db.commit()

                log_activity_for_actor(
                    fail_db,
                    actor_user_id=actor_user_id,
                    actor_email=actor_email,
                    category="audit",
                    action="AUDIT_RUN_FAILED",
                    description=f"Analytics audit failed for project {request.project_id}",
                    details={
                        "project_id": request.project_id,
                        "url": request.url,
                        "audit_session_id": audit_session_id,
                        "audit_id": audit_id,
                        "error": str(e),
                    },
                )
        except Exception:
            pass
    finally:
        try:
            await shutdown_audit_playwright_resources()
        except Exception as shutdown_exc:
            logger.debug(
                "Post-audit Playwright shutdown in background task: %s",
                shutdown_exc,
            )
