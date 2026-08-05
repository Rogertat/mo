"""Shared CDP page collection helpers for Page Scan and durable Deep page tasks."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


async def collect_page_via_cdp(
    url: str,
    *,
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Async CDP page collection for one URL."""
    from core.browser.nodriver_pool import nodriver_enabled

    platform = "launch"
    if platforms:
        platform = str(platforms[0] or "launch").strip().lower() or "launch"

    if not nodriver_enabled():
        return {
            "ok": True,
            "mode": "stub_no_browser",
            "url": url,
            "scenario_count": 0,
            "scenarios": [],
            "inventory": [],
        }

    from core.audit.cdp_slice.runner import run_cdp_interaction_slice
    from core.audit.cdp_slice.waits import PageBudgetExceeded, page_budget_exceeded_scenarios

    inventory: List[Dict[str, Any]] = []
    try:
        scenarios = await run_cdp_interaction_slice(
            url,
            platform,
            interaction_scope=interaction_scope,
            inventory_sink=inventory,
        )
    except PageBudgetExceeded as budget_exc:
        scenarios = page_budget_exceeded_scenarios(
            url, timeout_s=budget_exc.timeout_s, platform_id=platform
        )
    # Collection success ≠ interaction accuracy. Scenario FAILs are accuracy gaps and
    # must not mark the URL as a failed page (that collapsed presence with accuracy and
    # tripped completeness "too_many_failed_urls" when any click mismatched).
    failed = [
        s for s in (scenarios or []) if str(s.get("status") or "").upper() == "FAIL"
    ]
    passed = [
        s for s in (scenarios or []) if str(s.get("status") or "").upper() == "PASS"
    ]
    info = [
        s for s in (scenarios or []) if str(s.get("status") or "").upper() == "INFO"
    ]
    warn = [
        s for s in (scenarios or []) if str(s.get("status") or "").upper() == "WARN"
    ]
    budget_hit = any(
        str(s.get("blocked_reason") or "") == "page_budget_exceeded"
        or str(s.get("scenario_id") or "") == "page_budget_exceeded"
        for s in (scenarios or [])
    )
    return {
        "ok": True,
        "mode": "cdp_slice",
        "url": url,
        "scenario_count": len(scenarios or []),
        "failed_count": len(failed),
        "passed_count": len(passed),
        "info_count": len(info),
        "warn_count": len(warn),
        "scenarios": list(scenarios or []),
        "inventory": list(inventory),
        "blocked_reason": "page_budget_exceeded" if budget_hit else None,
    }


def execute_page_collection(
    url: str,
    *,
    platforms: Optional[List[str]] = None,
    interaction_scope: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Sync wrapper for Celery workers. Prefer ``collect_page_via_cdp`` in async code."""
    import asyncio

    return asyncio.run(
        collect_page_via_cdp(
            url,
            platforms=platforms,
            interaction_scope=interaction_scope,
        )
    )


def persist_page_result_to_db(
    *,
    audit_id: int,
    audit_session_id: str,
    url: str,
    status: str,
    error_message: str = "",
    discovery_source: str = "durable_page_task",
) -> None:
    if not audit_id:
        return
    try:
        from database import get_db_session
        from core.audit.coverage.ledger_repository import LedgerRepository

        repo = LedgerRepository(audit_id=audit_id, audit_session_id=audit_session_id)
        with get_db_session() as db:
            repo.persist_url_discovered(
                db,
                normalized_url=url,
                discovery_sources=[discovery_source],
            )
            state = "audited" if status == "completed" else "failed"
            repo.persist_page_result(
                db,
                normalized_url=url,
                state=state,
                error_code=None if status == "completed" else "page_task_failed",
                error_message=error_message or None,
            )
    except Exception as exc:
        logger.debug("page result DB persist skipped: %s", exc)


def persist_page_collection_to_audit(
    *,
    audit_id: int,
    audit_session_id: str,
    url: str,
    scenarios: List[Dict[str, Any]],
    inventory: List[Dict[str, Any]],
    ok: bool = True,
) -> None:
    """Stash page scenarios/inventory on technical_details for Phase 6 EV."""
    if not audit_id:
        return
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
            collections = dict(technical.get("page_collections") or {})
            collections[url] = {
                "url": url,
                "scenarios": list(scenarios or []),
                "inventory": list(inventory or []),
                "ok": bool(ok),
                "scenario_count": len(scenarios or []),
                "failed_count": sum(
                    1
                    for s in (scenarios or [])
                    if isinstance(s, dict) and str(s.get("status") or "").upper() == "FAIL"
                ),
                "passed_count": sum(
                    1
                    for s in (scenarios or [])
                    if isinstance(s, dict) and str(s.get("status") or "").upper() == "PASS"
                ),
            }
            technical["page_collections"] = collections
            requested = list(technical.get("requested_urls") or [])
            if url not in requested:
                requested.append(url)
            technical["requested_urls"] = requested
            if ok:
                successful = list(technical.get("successful_urls") or [])
                if url not in successful:
                    successful.append(url)
                technical["successful_urls"] = successful
            else:
                failed = list(technical.get("failed_urls") or [])
                if url not in failed:
                    failed.append(url)
                technical["failed_urls"] = failed
            all_inventory: List[Dict[str, Any]] = []
            for entry in collections.values():
                if isinstance(entry, dict):
                    all_inventory.extend(list(entry.get("inventory") or []))
            technical["discovered_interactions"] = all_inventory
            audit.technical_details = technical
            flag_modified(audit, "technical_details")
            session.add(audit)
            session.commit()
    except Exception as exc:
        logger.debug("page collection audit persist skipped: %s", exc)


# Backward-compatible private aliases used by older callers/tests.
_persist_page_result_to_db = persist_page_result_to_db
_persist_page_collection_to_audit = persist_page_collection_to_audit
