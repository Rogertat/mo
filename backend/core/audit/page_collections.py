"""Per-page audit collection storage (Phase 12 — O(page) persistence)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from models.base import utc_now

logger = logging.getLogger(__name__)

_TABLE_ENSURED = False


def ensure_audit_page_collections_table(engine=None) -> None:
    """Create ``audit_page_collections`` if missing (additive; create_all-safe)."""
    global _TABLE_ENSURED
    if _TABLE_ENSURED:
        return
    try:
        from sqlmodel import SQLModel

        from models.analytics_presence import AuditPageCollectionDB

        if engine is None:
            from database import engine as _engine

            engine = _engine
        SQLModel.metadata.create_all(
            engine, tables=[AuditPageCollectionDB.__table__]
        )
        _TABLE_ENSURED = True
    except Exception as exc:
        logger.warning("ensure_audit_page_collections_table failed: %s", exc)


def upsert_page_collection(
    session,
    *,
    audit_id: int,
    audit_session_id: str,
    source_url: str,
    scenarios: Optional[List[Dict[str, Any]]] = None,
    inventory: Optional[List[Dict[str, Any]]] = None,
    ok: bool = True,
) -> Any:
    """Insert or update one page row. Does not touch the audit JSON blob."""
    from sqlmodel import select

    from models.analytics_presence import AuditPageCollectionDB

    ensure_audit_page_collections_table()
    url = str(source_url or "").strip()
    scenarios_list = list(scenarios or [])
    inventory_list = list(inventory or [])
    passed = sum(
        1
        for s in scenarios_list
        if isinstance(s, dict) and str(s.get("status") or "").upper() == "PASS"
    )
    failed = sum(
        1
        for s in scenarios_list
        if isinstance(s, dict) and str(s.get("status") or "").upper() == "FAIL"
    )
    status = "completed" if ok else "failed"

    existing = session.exec(
        select(AuditPageCollectionDB).where(
            AuditPageCollectionDB.audit_id == audit_id,
            AuditPageCollectionDB.source_url == url,
        )
    ).first()
    if existing is None:
        row = AuditPageCollectionDB(
            audit_id=audit_id,
            audit_session_id=str(audit_session_id or ""),
            source_url=url,
            scenarios_json=scenarios_list,
            inventory_json=inventory_list,
            status=status,
            scenario_count=len(scenarios_list),
            passed_count=passed,
            failed_count=failed,
        )
        session.add(row)
        return row

    existing.audit_session_id = str(audit_session_id or existing.audit_session_id)
    existing.scenarios_json = scenarios_list
    existing.inventory_json = inventory_list
    existing.status = status
    existing.scenario_count = len(scenarios_list)
    existing.passed_count = passed
    existing.failed_count = failed
    existing.updated_date = utc_now()
    session.add(existing)
    return existing


def list_page_collections(
    session,
    *,
    audit_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
    source_url: Optional[str] = None,
    offset: int = 0,
    limit: Optional[int] = None,
) -> List[Any]:
    """Load page-collection rows for an audit.

    Do **not** ``ORDER BY`` large JSON columns on MySQL: selecting
    ``scenarios_json`` / ``inventory_json`` with ``ORDER BY id`` forces a filesort
    of the blob payload and raises OperationalError 1038 (out of sort memory) on
    constrained servers. Sort ids in Python after fetch instead.
    """
    from sqlmodel import select

    from models.analytics_presence import AuditPageCollectionDB

    ensure_audit_page_collections_table()
    stmt = select(AuditPageCollectionDB)
    if audit_id is not None:
        stmt = stmt.where(AuditPageCollectionDB.audit_id == int(audit_id))
    if audit_session_id:
        stmt = stmt.where(
            AuditPageCollectionDB.audit_session_id == str(audit_session_id)
        )
    if source_url:
        stmt = stmt.where(AuditPageCollectionDB.source_url == str(source_url).strip())
    rows = list(session.exec(stmt).all())
    rows.sort(key=lambda row: int(getattr(row, "id", 0) or 0))
    if offset or limit is not None:
        end = None if limit is None else int(offset) + int(limit)
        rows = rows[int(offset) : end]
    return rows


def aggregate_inventory_from_rows(
    rows: List[Any],
    *,
    page_url: Optional[str] = None,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    normalized = (page_url or "").strip().rstrip("/")
    for row in rows:
        inv = getattr(row, "inventory_json", None) or []
        if not isinstance(inv, list):
            continue
        for item in inv:
            if not isinstance(item, dict):
                continue
            if normalized:
                item_url = str(item.get("page_url") or "").strip().rstrip("/")
                if item_url != normalized:
                    continue
            items.append(item)
    return items


def aggregate_scenarios_from_rows(rows: List[Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for row in rows:
        scenarios = getattr(row, "scenarios_json", None) or []
        if isinstance(scenarios, list):
            out.extend([s for s in scenarios if isinstance(s, dict)])
    return out


def page_collections_as_legacy_dict(rows: List[Any]) -> Dict[str, Any]:
    """Shape compatible with historical ``technical_details.page_collections``."""
    collections: Dict[str, Any] = {}
    for row in rows:
        url = str(getattr(row, "source_url", "") or "")
        if not url:
            continue
        collections[url] = {
            "url": url,
            "scenarios": list(getattr(row, "scenarios_json", None) or []),
            "inventory": list(getattr(row, "inventory_json", None) or []),
            "ok": str(getattr(row, "status", "") or "").lower() == "completed",
            "scenario_count": int(getattr(row, "scenario_count", 0) or 0),
            "passed_count": int(getattr(row, "passed_count", 0) or 0),
            "failed_count": int(getattr(row, "failed_count", 0) or 0),
        }
    return collections


def load_discovered_interactions_for_audit(
    session,
    *,
    audit_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
    page_url: Optional[str] = None,
    offset: int = 0,
    limit: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """Return ``(items, total_pages)`` from page-collection rows."""
    rows = list_page_collections(
        session,
        audit_id=audit_id,
        audit_session_id=audit_session_id,
    )
    total_pages = len(rows)
    if page_url:
        rows = [
            r
            for r in rows
            if str(getattr(r, "source_url", "") or "").strip().rstrip("/")
            == page_url.strip().rstrip("/")
        ]
    if offset or limit is not None:
        end = None if limit is None else offset + int(limit)
        rows = rows[offset:end]
    return aggregate_inventory_from_rows(rows, page_url=page_url), total_pages
