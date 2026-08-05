"""Page Scan orchestration service.

Phase 8: dedicated ≤5-URL CDP pipeline — no BFS, no Redis frontier, no
legacy ``AuditOrchestrator`` / Playwright path. Reuses Deep Scan page
collection helpers (``collect_page_via_cdp``) and the shared finish spine.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from core.audit.coverage.runtime_session import RuntimeScanSession
from core.audit.scan_types import (
    SCAN_TYPE_PAGE,
    resolve_page_scan_urls,
    resolve_target_url,
)
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)

# Phase 8: bounded fan-out across selected pages (plan ≤5 concurrent).
_PAGE_SCAN_MAX_CONCURRENCY = 5


def _is_cancelled(audit_session_id: str) -> bool:
    try:
        from core.jobs.audit_task_config import is_cancel_requested

        if is_cancel_requested(audit_session_id):
            return True
    except Exception:
        pass
    try:
        from core.audit.orchestrator import AuditOrchestrator

        return bool(AuditOrchestrator.is_audit_cancelled(audit_session_id))
    except Exception:
        return False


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
        _ = (actor_user_id, actor_email, show_infrastructure_issues)
        from core.audit.page_scan.cdp_runner import (
            collect_page_via_cdp,
            persist_page_collection_to_audit,
            persist_page_result_to_db,
        )

        target_url = resolve_target_url(request)
        urls_val = resolve_page_scan_urls(request)

        logger.info(
            "Page Scan starting (CDP) session=%s url=%s pages=%s",
            audit_session_id,
            target_url,
            len(urls_val),
        )

        if _is_cancelled(audit_session_id):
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
        self._stamp_page_scan_meta(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            requested_urls=urls_val,
            target_url=target_url,
        )

        audit_type_val = getattr(request, "audit_type", None) or "launch"
        platforms = [str(audit_type_val)]
        page_outcomes: List[Dict[str, Any]] = []

        concurrency = min(_PAGE_SCAN_MAX_CONCURRENCY, max(1, len(urls_val)))
        semaphore = asyncio.Semaphore(concurrency)

        async def _collect_one(index: int, page_url: str) -> Dict[str, Any]:
            if _is_cancelled(audit_session_id):
                return {
                    "index": index,
                    "url": page_url,
                    "cancelled": True,
                    "collection": None,
                }
            async with semaphore:
                if _is_cancelled(audit_session_id):
                    return {
                        "index": index,
                        "url": page_url,
                        "cancelled": True,
                        "collection": None,
                    }
                try:
                    collection = await collect_page_via_cdp(
                        page_url,
                        platforms=platforms,
                        interaction_scope=interaction_scope,
                    )
                except Exception as page_err:
                    logger.warning(
                        "Page Scan CDP collection failed url=%s: %s", page_url, page_err
                    )
                    collection = {
                        "ok": False,
                        "mode": "cdp_error",
                        "url": page_url,
                        "scenario_count": 0,
                        "scenarios": [],
                        "inventory": [],
                        "error": str(page_err),
                    }
                return {
                    "index": index,
                    "url": page_url,
                    "cancelled": False,
                    "collection": collection,
                }

        results = await asyncio.gather(
            *[_collect_one(i, page_url) for i, page_url in enumerate(urls_val)]
        )
        # Preserve request URL order for aggregation / outcomes.
        for item in sorted(results, key=lambda row: int(row["index"])):
            page_url = str(item["url"])
            if item.get("cancelled") or item.get("collection") is None:
                logger.info("Page Scan cancelled mid-run: %s", audit_session_id)
                break

            collection = item["collection"]
            ok = bool(collection.get("ok"))
            error_message = str(collection.get("error") or "")
            if not ok and not error_message:
                error_message = "page_collection_failed"

            status = "completed" if ok else "failed"
            persist_page_result_to_db(
                audit_id=audit_id,
                audit_session_id=audit_session_id,
                url=page_url,
                status=status,
                error_message=error_message,
                discovery_source="page_scan_request",
            )
            persist_page_collection_to_audit(
                audit_id=audit_id,
                audit_session_id=audit_session_id,
                url=page_url,
                scenarios=list(collection.get("scenarios") or []),
                inventory=list(collection.get("inventory") or []),
                ok=ok,
            )
            runtime_session.ledger.record_page_result(
                page_url,
                state="audited" if ok else "failed",
                reason="" if ok else error_message,
            )
            self._record_interactions_from_inventory(
                runtime_session,
                page_url=page_url,
                inventory=list(collection.get("inventory") or []),
                scenarios=list(collection.get("scenarios") or []),
            )
            page_outcomes.append(
                {
                    "url": page_url,
                    "ok": ok,
                    "mode": collection.get("mode"),
                    "scenario_count": collection.get("scenario_count") or 0,
                }
            )

        if journeys and not _is_cancelled(audit_session_id):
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

        self._stamp_page_scan_meta(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            requested_urls=urls_val,
            target_url=target_url,
            page_outcomes=page_outcomes,
            finished=True,
        )

        runtime_session.finish(
            project_id=request.project_id,
            run_verification=True,
            emit_websocket=True,
            frontier_empty=True,
        )

    @staticmethod
    def _record_interactions_from_inventory(
        runtime_session: RuntimeScanSession,
        *,
        page_url: str,
        inventory: List[Dict[str, Any]],
        scenarios: List[Dict[str, Any]],
    ) -> None:
        """Best-effort ledger rows so the page gate sees interaction dispositions."""
        ledger = runtime_session.ledger
        for index, item in enumerate(inventory):
            if not isinstance(item, dict):
                continue
            interaction_id = str(
                item.get("interaction_id")
                or item.get("id")
                or f"{page_url}::inv::{index}"
            )
            filter_key = str(
                item.get("interaction_filter_key")
                or item.get("filter_key")
                or item.get("type")
                or "unknown"
            )
            try:
                ledger.record_interaction_discovered(
                    interaction_id,
                    interaction_filter_key=filter_key,
                    safety_classification=str(item.get("safety_classification") or "")
                    or None,
                    eligible=bool(item.get("eligible", True)),
                    page_url=page_url,
                )
            except Exception:
                continue

        for index, scenario in enumerate(scenarios):
            if not isinstance(scenario, dict):
                continue
            interaction_id = str(
                scenario.get("interaction_id")
                or scenario.get("scenario_id")
                or f"{page_url}::sc::{index}"
            )
            status = str(scenario.get("status") or "").upper()
            if status in {"PASS", "WARN", "ORPHAN"}:
                state = "observed"
            elif status == "FAIL":
                state = "failed"
            elif status in {"SKIP", "SKIPPED"}:
                state = "skipped"
            else:
                state = "observed"
            try:
                ledger.record_interaction_discovered(
                    interaction_id,
                    interaction_filter_key=str(
                        scenario.get("interaction_filter_key")
                        or scenario.get("scenario_id")
                        or "unknown"
                    ),
                    page_url=page_url,
                )
                ledger.record_interaction_result(
                    interaction_id,
                    state=state,
                    reason="" if state == "observed" else str(scenario.get("details") or status),
                    attempted=True,
                    observed=state == "observed",
                )
            except Exception:
                continue

    @staticmethod
    def _stamp_page_scan_meta(
        *,
        audit_id: int,
        audit_session_id: str,
        requested_urls: List[str],
        target_url: str,
        page_outcomes: Optional[List[Dict[str, Any]]] = None,
        finished: bool = False,
    ) -> None:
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
                technical = dict(audit.technical_details or {})
                technical["scan_type"] = SCAN_TYPE_PAGE
                technical["discovery_source"] = "page_scan_request"
                technical["bfs_skipped"] = True
                technical["frontier_used"] = False
                technical["requested_urls"] = list(requested_urls)
                technical["initial_url"] = target_url
                technical["page_scan_pipeline"] = "cdp_direct"
                if page_outcomes is not None:
                    technical["page_scan_outcomes"] = list(page_outcomes)
                if finished:
                    technical["page_scan_finished"] = True
                audit.technical_details = technical
                flag_modified(audit, "technical_details")

                evidence = dict(audit.evidence_summary or {})
                evidence["scan_type"] = SCAN_TYPE_PAGE
                evidence.setdefault(
                    "page_scan_disclaimer",
                    "Selected pages only — this is not a full-site Deep Scan.",
                )
                from core.audit.coverage.stamp import apply_classic_page_count_fields

                declared = len(requested_urls) if requested_urls else 1
                completed = 0
                if page_outcomes is not None:
                    completed = sum(
                        1
                        for outcome in page_outcomes
                        if isinstance(outcome, dict)
                        and not outcome.get("cancelled")
                        and outcome.get("collection") is not None
                    )
                evidence["total_urls"] = declared
                evidence["completed_urls"] = completed if finished else completed
                evidence["live_partial"] = not finished
                evidence["urls_discovered"] = declared
                apply_classic_page_count_fields(
                    evidence,
                    declared=declared,
                    checked=completed if finished else None,
                )
                if not finished:
                    evidence["current_activity"] = (
                        f"Checking pages… {completed} of {declared} completed"
                        if completed
                        else f"Checking {declared} selected page{'s' if declared != 1 else ''}…"
                    )
                audit.evidence_summary = evidence
                flag_modified(audit, "evidence_summary")
                session.add(audit)
                session.commit()
        except Exception as exc:
            logger.warning("Failed to stamp Page Scan metadata: %s", exc)
