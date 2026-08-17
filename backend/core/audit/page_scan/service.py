"""Page Scan orchestration service.

Phase 8: dedicated ≤5-URL CDP pipeline — no BFS, no Redis frontier, no
legacy ``AuditOrchestrator`` / Playwright path. Reuses Deep Scan page
collection helpers (``collect_page_via_cdp``) and the shared finish spine.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from core.audit.coverage.interaction_recorder import record_slice_interactions
from core.audit.coverage.progress import ScanProgressTracker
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

        from core.audit.logger import AuditLogger
        from core.interaction.detection_logger import (
            end_interaction_detection_run,
            get_interaction_detection_run,
            start_interaction_detection_run,
        )
        from core.platform.ids import normalize_platform_id

        target_url = resolve_target_url(request)
        urls_val = resolve_page_scan_urls(request)
        audit_type_val = getattr(request, "audit_type", None) or "launch"
        audit_type_normalized = normalize_platform_id(audit_type_val)

        logger.info(
            "Page Scan starting (CDP) session=%s url=%s pages=%s",
            audit_session_id,
            target_url,
            len(urls_val),
        )

        if _is_cancelled(audit_session_id):
            logger.info("Page Scan cancelled before start: %s", audit_session_id)
            return

        # Same crawl-folder writers as Deep Scan / orchestrator:
        # AuditLogger -> logs/main/<adobe|gtm|aep>_crawl/audit_*.txt
        # InteractionDetectionRunLogger -> timestamped summary/detail .txt
        # (detail files gated by ENABLE_LOGS + INTERACTION_LOG).
        audit_logger = AuditLogger(
            audit_session_id,
            request.project_id,
            audit_type=audit_type_normalized,
        )
        start_interaction_detection_run(
            audit_session_id,
            audit_type_normalized,
            project_id=request.project_id,
            initial_url=target_url,
        )
        run_log = get_interaction_detection_run(audit_session_id)
        audit_logger.info(
            f"Page Scan starting (CDP) pages={len(urls_val)} "
            f"audit_type={audit_type_normalized}"
        )

        page_outcomes: List[Dict[str, Any]] = []
        run_error: Optional[str] = None
        try:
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
            runtime_session.record_declared_urls(
                urls_val, discovery_source="page_scan_request"
            )
            self._stamp_page_scan_meta(
                audit_id=audit_id,
                audit_session_id=audit_session_id,
                requested_urls=urls_val,
                target_url=target_url,
                audit_type=audit_type_normalized,
                platforms=[audit_type_normalized],
            )

            platforms = [audit_type_normalized]

            concurrency = min(_PAGE_SCAN_MAX_CONCURRENCY, max(1, len(urls_val)))
            semaphore = asyncio.Semaphore(concurrency)
            progress = ScanProgressTracker(
                audit_id=audit_id,
                audit_session_id=audit_session_id,
                total_pages=max(1, len(urls_val)),
                scan_type=SCAN_TYPE_PAGE,
            )
            progress.start(
                current_activity=(
                    f"Checking {len(urls_val)} selected page"
                    f"{'s' if len(urls_val) != 1 else ''}…"
                )
            )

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
                            audit_logger=audit_logger,
                            on_progress=progress.callback_for_page(
                                page_url, index + 1
                            ),
                        )
                    except Exception as page_err:
                        logger.warning(
                            "Page Scan CDP collection failed url=%s: %s",
                            page_url,
                            page_err,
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
                    progress.complete_page(
                        page_url,
                        scenario_count=int(collection.get("scenario_count") or 0),
                        passed_count=int(collection.get("passed_count") or 0),
                        failed_count=int(collection.get("failed_count") or 0),
                    )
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
            total_urls = len(urls_val)
            for item in sorted(results, key=lambda row: int(row["index"])):
                page_url = str(item["url"])
                if item.get("cancelled") or item.get("collection") is None:
                    logger.info("Page Scan cancelled mid-run: %s", audit_session_id)
                    if run_log is not None:
                        run_log.line(f"Cancelled mid-run at {page_url}")
                    break

                collection = item["collection"]
                ok = bool(collection.get("ok"))
                error_message = str(collection.get("error") or "")
                if not ok and not error_message:
                    error_message = "page_collection_failed"

                page_index = int(item["index"]) + 1
                if run_log is not None:
                    run_log.url_start(
                        page_url,
                        url_index=page_index,
                        total_urls=total_urls,
                        engine_label="page_scan_cdp",
                    )
                    run_log.stage(page_url, "cdp_collect", "started")
                    run_log.stage(
                        page_url,
                        "cdp_collect",
                        "completed" if ok else "failed",
                        interaction_count=int(collection.get("scenario_count") or 0),
                        skip_reason=error_message or None,
                    )
                    run_log.page_interaction_rollup(
                        page_url,
                        inventory=list(collection.get("inventory") or []),
                        scenarios=list(collection.get("scenarios") or []),
                    )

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
                record_slice_interactions(
                    runtime_session.ledger,
                    page_url=page_url,
                    inventory=list(collection.get("inventory") or []),
                    scenarios=list(collection.get("scenarios") or []),
                )
                scenario_count = int(collection.get("scenario_count") or 0)
                page_outcomes.append(
                    {
                        "url": page_url,
                        "ok": ok,
                        "mode": collection.get("mode"),
                        "scenario_count": scenario_count,
                        "passed_count": int(collection.get("passed_count") or 0),
                        "failed_count": int(collection.get("failed_count") or 0),
                        "warn_count": int(collection.get("warn_count") or 0),
                        "info_count": int(collection.get("info_count") or 0),
                    }
                )
                audit_logger.info(
                    f"Page Scan page {page_index}/{total_urls}: "
                    f"{'ok' if ok else 'failed'} scenarios={scenario_count}",
                    data={"url": page_url, "ok": ok, "error": error_message or None},
                    url=page_url,
                )

            if journeys and not _is_cancelled(audit_session_id):
                try:
                    from core.audit.deep_scan.journey_executor import (
                        execute_journeys_for_scan,
                    )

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
                audit_type=audit_type_normalized,
                platforms=[audit_type_normalized],
            )

            runtime_session.finish(
                project_id=request.project_id,
                run_verification=True,
                emit_websocket=True,
                frontier_empty=True,
            )
        except Exception as exc:
            run_error = str(exc)
            audit_logger.error(
                f"Page Scan failed: {exc}",
                data={"audit_session_id": audit_session_id},
                url=target_url,
            )
            raise
        finally:
            passed = sum(int(o.get("passed_count") or 0) for o in page_outcomes)
            failed = sum(int(o.get("failed_count") or 0) for o in page_outcomes)
            warnings = sum(int(o.get("warn_count") or 0) for o in page_outcomes)
            end_kwargs: Dict[str, Any] = {
                "total_scenarios": sum(
                    int(o.get("scenario_count") or 0) for o in page_outcomes
                ),
                "passed": passed,
                "failed": failed,
                "warnings": warnings,
            }
            if run_error:
                end_kwargs["error"] = run_error
                end_kwargs["overall_status"] = "ERROR"
            else:
                end_kwargs["overall_status"] = (
                    "PASS" if failed == 0 and page_outcomes else "PARTIAL"
                )
            try:
                end_interaction_detection_run(audit_session_id, **end_kwargs)
            except Exception:
                pass

    @staticmethod
    def _stamp_page_scan_meta(
        *,
        audit_id: int,
        audit_session_id: str,
        requested_urls: List[str],
        target_url: str,
        page_outcomes: Optional[List[Dict[str, Any]]] = None,
        finished: bool = False,
        audit_type: Optional[str] = None,
        platforms: Optional[List[str]] = None,
    ) -> None:
        try:
            from sqlalchemy.orm.attributes import flag_modified
            from sqlmodel import select

            from core.platform.ids import coerce_canonical_platforms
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
                canonical = coerce_canonical_platforms(
                    platforms, audit_type=audit_type
                )
                if canonical:
                    technical["audit_type"] = canonical[0]
                    technical["platforms"] = canonical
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
                from core.audit.coverage.progress import calculate_scan_progress_percentage
                from core.audit.coverage.stamp import apply_classic_page_count_fields

                declared = len(requested_urls) if requested_urls else 1
                completed = 0
                if page_outcomes is not None:
                    completed = sum(
                        1
                        for outcome in page_outcomes
                        if isinstance(outcome, dict) and not outcome.get("cancelled")
                    )

                evidence["total_urls"] = declared
                evidence["completed_urls"] = completed
                evidence["pages_completed"] = completed
                evidence["live_partial"] = not finished
                evidence["urls_discovered"] = declared
                evidence["progress_percentage"] = (
                    100
                    if finished
                    else calculate_scan_progress_percentage(
                        total_pages=declared,
                        completed_pages=completed,
                    )
                )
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
