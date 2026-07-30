"""Deep Scan orchestration service."""

from __future__ import annotations

import logging
from typing import List, Optional

from core.audit.coverage.stamp import stamp_runtime_scan_metadata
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

        # Default: legacy HTTP/sitemap crawl inside orchestrator (urls=None, depth=all).
        # Opt-in: CDP rendered BFS when AUDIT_DEEP_CDP_DISCOVERY is enabled.
        urls_for_audit = None
        audit_depth = "all"
        discovery_source = "legacy_http_crawler"

        from core.audit.deep_scan.cdp_bfs_crawler import (
            cdp_deep_discovery_enabled,
            discover_urls_cdp_bfs,
        )
        from core.browser.nodriver_pool import nodriver_enabled

        reconciliation_meta = None
        durable_meta = None
        if cdp_deep_discovery_enabled() and nodriver_enabled():
            try:
                inventory_seeds = list(getattr(request, "inventory_seeds", None) or [])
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
                    seed_sources["historical"] = list(seed_sources.get("historical") or []) + list(
                        cache_lookup.seed_urls
                    )
                frontier_seeds = []
                for group in ("inventory_seeds", "sitemap", "historical"):
                    frontier_seeds.extend(seed_sources.get(group) or [])
                discovered = await discover_urls_cdp_bfs(
                    target_url,
                    audit_session_id=audit_session_id,
                    seed_urls=frontier_seeds or None,
                )
                if discovered:
                    reconciled = reconcile_inventory(
                        entry_url=target_url,
                        rendered_urls=discovered,
                        inventory_seeds=seed_sources.get("inventory_seeds") or None,
                        sitemap_urls=seed_sources.get("sitemap") or None,
                        historical_urls=seed_sources.get("historical") or None,
                        bfs_frontier_empty=True,
                    )
                    urls_for_audit = reconciled.urls
                    reconciliation_meta = reconciled.as_metadata()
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
                    # Keep depth=all for scoring metadata, but pass explicit URLs so
                    # orchestrator does not re-crawl when interaction_scope is set.
                    discovery_source = "cdp_bfs"
                    logger.info(
                        "Deep Scan using CDP BFS discovery: %s URL(s)",
                        len(urls_for_audit),
                    )
            except Exception as disc_err:
                logger.warning(
                    "CDP Deep discovery failed; using legacy crawler: %s", disc_err
                )
                urls_for_audit = None
                discovery_source = "legacy_http_crawler_fallback"

        # Phase 4: optional durable state + page ledger (default OFF).
        # Still runs the existing in-process audit until page-task cutover.
        try:
            from core.audit.deep_scan.orchestrator import (
                prepare_durable_deep_scan,
            )
            from core.jobs.audit_task_config import durable_orchestration_enabled

            if durable_orchestration_enabled():
                durable_meta = prepare_durable_deep_scan(
                    audit_session_id=audit_session_id,
                    urls=urls_for_audit,
                )
        except Exception as durable_err:
            logger.warning("Durable Deep Scan prepare failed: %s", durable_err)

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
        )

        if durable_meta and durable_meta.get("durable_orchestration"):
            try:
                from core.audit.deep_scan.orchestrator import mark_durable_scan_finished

                finished = mark_durable_scan_finished(
                    audit_session_id=audit_session_id,
                    success=True,
                    reason="legacy_orchestrator_completed",
                )
                durable_meta = {**durable_meta, "finished": finished}
            except Exception as finish_err:
                logger.warning("Durable Deep Scan finish failed: %s", finish_err)

        stamp_runtime_scan_metadata(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            scan_type=SCAN_TYPE_DEEP,
        )
        self._stamp_discovery_source(
            audit_id=audit_id,
            audit_session_id=audit_session_id,
            discovery_source=discovery_source,
            discovered_count=len(urls_for_audit) if urls_for_audit else None,
            reconciliation_meta=reconciliation_meta,
            durable_meta=durable_meta,
        )

    def _stamp_discovery_source(
        self,
        *,
        audit_id: int,
        audit_session_id: str,
        discovery_source: str,
        discovered_count: Optional[int],
        reconciliation_meta: Optional[dict] = None,
        durable_meta: Optional[dict] = None,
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
                if durable_meta:
                    technical["durable_orchestration"] = durable_meta
                audit.technical_details = technical
                flag_modified(audit, "technical_details")
                evidence = dict(audit.evidence_summary or {})
                evidence["discovery_source"] = discovery_source
                if durable_meta and durable_meta.get("durable_orchestration"):
                    evidence["durable_orchestration"] = True
                audit.evidence_summary = evidence
                flag_modified(audit, "evidence_summary")
                session.add(audit)
                session.commit()
        except Exception as exc:
            logger.warning("Failed to stamp discovery_source: %s", exc)
