"""Deep Scan orchestration service."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from core.audit.coverage.runtime_session import RuntimeScanSession
from core.audit.scan_types import SCAN_TYPE_DEEP, resolve_target_url
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest

logger = logging.getLogger(__name__)


def resolve_deep_scan_depth(request: AnalyticsPresenceAuditRequest) -> Tuple[str, int]:
    """Normalize Deep Scan depth; ``single`` becomes full-site ``all`` (20k cap)."""
    from core.audit.depth_limits import (
        normalize_audit_depth,
        resolve_deep_scan_page_cap,
    )

    req_depth = normalize_audit_depth(getattr(request, "audit_depth", None) or "all")
    audit_depth = "all" if req_depth == "single" else req_depth
    return audit_depth, int(resolve_deep_scan_page_cap(audit_depth=audit_depth))


def explicit_request_urls(request: AnalyticsPresenceAuditRequest) -> Optional[List[str]]:
    """Return non-empty request URL list, or None to trigger Celery discovery."""
    urls = [
        str(u).strip()
        for u in (getattr(request, "urls", None) or [])
        if str(u).strip()
    ]
    return urls or None


def durable_discovery_source(urls: Optional[List[str]]) -> str:
    """Stamp source: request URLs skip BFS; otherwise Celery owns discovery."""
    return "request_urls" if urls else "pending_celery_discovery"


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

        # Deep Scan auto-discovers interactions per page — do not honor a manual picker.
        # None → CDP slice uses the full platform catalog; missing controls stay INFO/N/A.
        if interaction_scope:
            logger.info(
                "Deep Scan ignoring manual interaction_scope (%s keys); "
                "using discovery-driven full catalog",
                len(interaction_scope),
            )
        interaction_scope = None

        target_url = resolve_target_url(request)
        logger.info(
            "Deep Scan starting for audit_session_id=%s url=%s",
            audit_session_id,
            target_url,
        )

        if AuditOrchestrator.is_audit_cancelled(audit_session_id):
            logger.info("Deep Scan cancelled before start: %s", audit_session_id)
            return

        runtime_session = RuntimeScanSession(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            scan_type=SCAN_TYPE_DEEP,
        )
        inventory_seeds = list(getattr(request, "inventory_seeds", None) or [])
        journeys = list(getattr(request, "journeys", None) or [])

        # Stamp counters immediately so scheduled/in-process Deep Scans do not sit
        # at empty evidence_summary while CDP/HTTP discovery runs (UI frozen at 0).
        from core.audit.coverage.stamp import stamp_live_progress_counters

        runtime_session.stamp_request_metadata(
            journeys=journeys,
            inventory_seeds=inventory_seeds,
            discovery_source="pending_discovery",
        )
        stamp_live_progress_counters(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            total_urls=1,
            completed_urls=0,
            current_activity="Discovering URLs…",
            scan_type=SCAN_TYPE_DEEP,
            discovery_in_progress=True,
            discovered_urls=[target_url],
            discovery_source="pending_discovery",
        )

        service = AuditOrchestrator()
        audit_type_val = getattr(request, "audit_type", None) or "launch"
        discovery_mode = (
            getattr(request, "discovery_mode", DEFAULT_DISCOVERY_MODE)
            or DEFAULT_DISCOVERY_MODE
        )
        audit_depth, requested_page_target = resolve_deep_scan_depth(request)

        # Durable cutover BEFORE in-process CDP BFS — Celery discover_urls owns discovery.
        durable_meta = self._maybe_enqueue_durable_deep_scan(
            request=request,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            target_url=target_url,
            inventory_seeds=inventory_seeds,
            journeys=journeys,
            interaction_scope=interaction_scope,
            audit_type_val=str(audit_type_val),
            requested_page_target=requested_page_target,
            runtime_session=runtime_session,
        )
        if durable_meta and durable_meta.get("enqueued"):
            return

        async def _on_discovery_progress(**kwargs: object) -> None:
            found = int(kwargs.get("found") or 0)  # type: ignore[arg-type]
            activity = str(kwargs.get("activity") or f"Discovering URLs… {found} found")
            urls = kwargs.get("urls")
            url_list = (
                [str(u) for u in urls if str(u or "").strip()]  # type: ignore[union-attr]
                if isinstance(urls, (list, tuple))
                else [target_url]
            )
            stamp_live_progress_counters(
                audit_id=audit_id,
                audit_session_id=audit_session_id,
                total_urls=max(1, found),
                completed_urls=0,
                current_activity=activity,
                scan_type=SCAN_TYPE_DEEP,
                discovery_in_progress=True,
                discovered_urls=url_list or [target_url],
                discovery_source="cdp_bfs",
            )

        # Feature-flagged default: CDP rendered BFS when enabled + nodriver.
        # Explicit AUDIT_DEEP_CDP_DISCOVERY=false keeps legacy HTTP/sitemap crawler.
        urls_for_audit = None
        discovery_source = "legacy_http_crawler"
        reconciliation_meta = None
        discovery_ledger_meta = None

        from core.audit.deep_scan.cdp_bfs_crawler import (
            cdp_deep_discovery_enabled,
            run_cdp_bfs_discovery,
        )
        from core.browser.nodriver_pool import nodriver_enabled

        if cdp_deep_discovery_enabled() and nodriver_enabled():
            try:
                from core.audit.deep_scan.inventory_reconciler import (
                    collect_seed_inventory,
                    reconcile_inventory,
                )
                from core.audit.deep_scan.inventory_cache import get_inventory_cache

                seed_sources = await collect_seed_inventory(
                    entry_url=target_url,
                    project_id=request.project_id,
                    inventory_seeds=inventory_seeds or None,
                    audit_logger=logger,
                )
                cache = get_inventory_cache()
                cache_lookup = cache.lookup(
                    entry_url=target_url,
                    policy_version="url_policy_v1",
                    sitemap_urls=seed_sources.get("sitemap") or (),
                    inventory_seeds=seed_sources.get("inventory_seeds") or (),
                )
                if cache_lookup.hit and cache_lookup.seed_urls:
                    seed_sources["historical"] = list(
                        seed_sources.get("historical") or []
                    ) + list(cache_lookup.seed_urls)
                frontier_seeds: List[str] = []
                for group in ("inventory_seeds", "sitemap", "historical"):
                    frontier_seeds.extend(seed_sources.get(group) or [])
                discovery = await run_cdp_bfs_discovery(
                    target_url,
                    audit_session_id=audit_session_id,
                    seed_urls=frontier_seeds or None,
                    requested_page_target=requested_page_target,
                    progress_callback=_on_discovery_progress,
                )
                if discovery.urls:
                    reconciled = reconcile_inventory(
                        entry_url=target_url,
                        rendered_urls=discovery.urls,
                        inventory_seeds=seed_sources.get("inventory_seeds") or None,
                        sitemap_urls=seed_sources.get("sitemap") or None,
                        historical_urls=seed_sources.get("historical") or None,
                        bfs_frontier_empty=bool(discovery.frontier_empty),
                    )
                    urls_for_audit = reconciled.urls
                    reconciliation_meta = reconciled.as_metadata()
                    reconciliation_meta.update(discovery.as_metadata())
                    reconciliation_meta["requested_page_target"] = int(
                        requested_page_target
                    )
                    reconciliation_meta["inventory_cache"] = {
                        "hit": cache_lookup.hit,
                        "seeded_urls": len(cache_lookup.seed_urls),
                        "invalidation_reason": cache_lookup.invalidation_reason,
                    }
                    cache.store(
                        entry_url=target_url,
                        policy_version="url_policy_v1",
                        sitemap_urls=seed_sources.get("sitemap") or (),
                        inventory_seeds=seed_sources.get("inventory_seeds") or (),
                        discovered_urls=reconciled.urls,
                    )
                    discovery_source = "cdp_bfs"
                    discovery_ledger_meta = self._persist_discovery_ledger(
                        audit_id=audit_id,
                        audit_session_id=audit_session_id,
                        urls=reconciled.urls,
                        orphan_candidates=reconciled.orphan_candidates,
                        failed_urls=discovery.failed,
                        excluded_urls=discovery.excluded,
                        discovery_source=discovery_source,
                    )
                    stamp_live_progress_counters(
                        audit_id=audit_id,
                        audit_session_id=audit_session_id,
                        total_urls=len(urls_for_audit),
                        completed_urls=0,
                        current_activity=(
                            f"Discovery complete — {len(urls_for_audit)} pages queued"
                        ),
                        scan_type=SCAN_TYPE_DEEP,
                        discovery_in_progress=False,
                        discovered_urls=list(urls_for_audit),
                        discovery_source=discovery_source,
                    )
                    logger.info(
                        "Deep Scan using CDP BFS discovery: %s URL(s) frontier_empty=%s",
                        len(urls_for_audit),
                        discovery.frontier_empty,
                    )
            except Exception as disc_err:
                logger.warning(
                    "CDP Deep discovery failed; using legacy crawler: %s", disc_err
                )
                urls_for_audit = None
                discovery_source = "legacy_http_crawler_fallback"
                stamp_live_progress_counters(
                    audit_id=audit_id,
                    audit_session_id=audit_session_id,
                    total_urls=1,
                    completed_urls=0,
                    current_activity="Discovering URLs (legacy crawler)…",
                    scan_type=SCAN_TYPE_DEEP,
                    discovery_in_progress=True,
                    discovered_urls=[target_url],
                    discovery_source=discovery_source,
                )

        runtime_session.stamp_request_metadata(
            journeys=journeys,
            inventory_seeds=inventory_seeds,
            discovery_source=discovery_source,
        )
        declared_urls = list(urls_for_audit or [target_url])
        runtime_session.record_declared_urls(
            declared_urls,
            discovery_source=discovery_source,
        )

        await service.create_comprehensive_audit(
            project_id=request.project_id,
            url=target_url,
            urls=urls_for_audit,
            audit_depth=audit_depth,
            audit_session_id=audit_session_id,
            audit_id=audit_id,
            audit_type=audit_type_val,
            interaction_scope=interaction_scope,
            show_infrastructure_issues=show_infrastructure_issues,
            discovery_mode=discovery_mode,
            persist_final_scenarios=False,
        )

        if journeys:
            try:
                from core.audit.deep_scan.journey_executor import execute_journeys_for_scan

                await execute_journeys_for_scan(
                    journeys=journeys,
                    entry_url=target_url,
                    audit_id=audit_id,
                    audit_session_id=audit_session_id,
                    ledger=runtime_session.ledger,
                    allow_risky_override=False,
                )
            except Exception as journey_err:
                logger.warning("Deep Scan journey execution failed: %s", journey_err)

        self._stamp_discovery_source(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            discovery_source=discovery_source,
            discovered_count=len(urls_for_audit) if urls_for_audit else None,
            reconciliation_meta=reconciliation_meta,
            durable_meta=durable_meta,
            discovery_ledger_meta=discovery_ledger_meta,
        )
        frontier_empty = True
        if isinstance(reconciliation_meta, dict):
            frontier_empty = bool(
                reconciliation_meta.get(
                    "bfs_frontier_empty",
                    reconciliation_meta.get("frontier_empty", True),
                )
            )
        runtime_session.finish(
            project_id=request.project_id,
            run_verification=True,
            emit_websocket=True,
            frontier_empty=frontier_empty,
        )

    def _maybe_enqueue_durable_deep_scan(
        self,
        *,
        request: AnalyticsPresenceAuditRequest,
        audit_session_id: str,
        audit_id: int,
        target_url: str,
        inventory_seeds: List[str],
        journeys: List[Any],
        interaction_scope: Optional[List[str]],
        audit_type_val: str,
        requested_page_target: int,
        runtime_session: RuntimeScanSession,
    ) -> Optional[Dict[str, Any]]:
        """Enqueue Celery orchestration when durable is on.

        Discovery is deferred to ``discover_urls`` unless the request already
        supplies an explicit URL list. Returns durable meta (enqueued or error);
        ``None`` when the durable flag is off.
        """
        from core.jobs.audit_task_config import durable_orchestration_enabled

        if not durable_orchestration_enabled():
            return None

        # Platforms/scope/page-cap are taken from ``request`` inside enqueue_scan_work.
        _ = (audit_type_val, requested_page_target, interaction_scope)

        try:
            from core.jobs.enqueue_scan import TRIGGER_MANUAL, enqueue_scan_work

            urls = explicit_request_urls(request)
            discovery_source = durable_discovery_source(urls)
            runtime_session.stamp_request_metadata(
                journeys=journeys,
                inventory_seeds=inventory_seeds,
                discovery_source=discovery_source,
            )
            declared_urls = list(urls or [target_url])
            runtime_session.record_declared_urls(
                declared_urls,
                discovery_source=discovery_source,
            )
            enqueued = enqueue_scan_work(
                request,
                audit_session_id,
                audit_id,
                trigger=TRIGGER_MANUAL,
            )
            if not enqueued or not enqueued.get("ok"):
                return {
                    "durable_orchestration": False,
                    "enqueued": False,
                    "fallback": "in_process_orchestrator",
                }
            durable_meta: Dict[str, Any] = {
                "durable_orchestration": True,
                "enqueued": True,
                "celery_task_id": enqueued.get("celery_task_id"),
                "mode": "celery_cutover",
                "page_count": len(declared_urls),
                "discovery_source": discovery_source,
                "discovery_deferred_to_celery": urls is None,
            }
            self._stamp_discovery_source(
                audit_id=audit_id,
                audit_session_id=audit_session_id,
                discovery_source=discovery_source,
                discovered_count=len(urls) if urls else None,
                reconciliation_meta=None,
                durable_meta=durable_meta,
                discovery_ledger_meta=None,
            )
            logger.info(
                "Deep Scan durable Celery enqueue session=%s task_id=%s "
                "pages=%s deferred_discovery=%s",
                audit_session_id,
                durable_meta.get("celery_task_id"),
                durable_meta.get("page_count"),
                durable_meta.get("discovery_deferred_to_celery"),
            )
            return durable_meta
        except Exception as durable_err:
            logger.warning(
                "Durable Deep Scan enqueue failed; falling back to in-process: %s",
                durable_err,
            )
            return {
                "durable_orchestration": False,
                "enqueued": False,
                "enqueue_error": str(durable_err),
                "fallback": "in_process_orchestrator",
            }

    def _persist_discovery_ledger(
        self,
        *,
        audit_id: int,
        audit_session_id: str,
        urls: List[str],
        orphan_candidates: Optional[List[str]] = None,
        failed_urls: Optional[dict] = None,
        excluded_urls: Optional[dict] = None,
        discovery_source: str = "cdp_bfs",
    ) -> Optional[dict]:
        """Persist discovery page states to audit_scan_pages (G-033)."""
        try:
            from database import get_db_session
            from core.audit.coverage.ledger_repository import LedgerRepository

            repo = LedgerRepository(audit_id=audit_id, audit_session_id=audit_session_id)
            with get_db_session() as db:
                return repo.persist_discovery_inventory(
                    db,
                    urls=list(urls or []),
                    discovery_source=discovery_source,
                    orphan_candidates=list(orphan_candidates or []),
                    failed_urls=dict(failed_urls or {}),
                    excluded_urls=dict(excluded_urls or {}),
                )
        except Exception as exc:
            logger.warning("Discovery ledger persist failed: %s", exc)
            return {"error": str(exc)}

    def _stamp_discovery_source(
        self,
        *,
        audit_id: int,
        audit_session_id: str,
        discovery_source: str,
        discovered_count: Optional[int],
        reconciliation_meta: Optional[dict] = None,
        durable_meta: Optional[dict] = None,
        discovery_ledger_meta: Optional[dict] = None,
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
                technical["discovery_source"] = discovery_source
                if discovered_count is not None:
                    technical["cdp_discovered_url_count"] = discovered_count
                if reconciliation_meta:
                    technical["inventory_reconciliation"] = reconciliation_meta
                    if "inventory_truncated" in reconciliation_meta:
                        technical["inventory_truncated"] = bool(
                            reconciliation_meta.get("inventory_truncated")
                        )
                    if reconciliation_meta.get("discovery_max_pages") is not None:
                        technical["discovery_max_pages"] = int(
                            reconciliation_meta["discovery_max_pages"]
                        )
                    if reconciliation_meta.get("requested_page_target") is not None:
                        technical["requested_page_target"] = int(
                            reconciliation_meta["requested_page_target"]
                        )
                if durable_meta and durable_meta.get("durable_orchestration"):
                    technical["durable_orchestration"] = True
                    task_id = durable_meta.get("celery_task_id")
                    if task_id:
                        technical["celery_task_id"] = task_id
                    mode = durable_meta.get("mode")
                    if mode:
                        technical["mode"] = mode
                    if durable_meta.get("discovery_deferred_to_celery"):
                        technical["discovery_deferred_to_celery"] = True
                if discovery_ledger_meta:
                    technical["discovery_ledger"] = discovery_ledger_meta
                audit.technical_details = technical
                flag_modified(audit, "technical_details")
                evidence = dict(audit.evidence_summary or {})
                evidence["discovery_source"] = discovery_source
                if durable_meta and durable_meta.get("durable_orchestration"):
                    evidence["durable_orchestration"] = True
                if reconciliation_meta is not None:
                    evidence["bfs_frontier_empty"] = bool(
                        reconciliation_meta.get("bfs_frontier_empty")
                    )
                    if "inventory_truncated" in reconciliation_meta:
                        evidence["inventory_truncated"] = bool(
                            reconciliation_meta.get("inventory_truncated")
                        )
                    if reconciliation_meta.get("discovery_max_pages") is not None:
                        evidence["discovery_max_pages"] = int(
                            reconciliation_meta["discovery_max_pages"]
                        )
                    if reconciliation_meta.get("requested_page_target") is not None:
                        evidence["requested_page_target"] = int(
                            reconciliation_meta["requested_page_target"]
                        )
                audit.evidence_summary = evidence
                flag_modified(audit, "evidence_summary")
                session.add(audit)
                session.commit()
        except Exception as exc:
            logger.warning("Failed to stamp discovery_source: %s", exc)
