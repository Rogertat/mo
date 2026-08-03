"""DB queries for Interaction Management entries."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlmodel import Session, select

from models.interaction_management import (
    DEFAULT_PLATFORMS,
    InteractionManagementEntryDB,
    PROFILE_TYPE_DEFAULT,
    normalize_platforms,
)


def list_entries(
    session: Session,
    *,
    profile_type: str = PROFILE_TYPE_DEFAULT,
    profile_key: str = "default",
) -> List[InteractionManagementEntryDB]:
    return list(
        session.exec(
            select(InteractionManagementEntryDB)
            .where(InteractionManagementEntryDB.profile_type == profile_type)
            .where(InteractionManagementEntryDB.profile_key == profile_key)
            .order_by(
                InteractionManagementEntryDB.sort_order,
                InteractionManagementEntryDB.name,
            )
        ).all()
    )


def count_entries(
    session: Session,
    *,
    profile_type: str = PROFILE_TYPE_DEFAULT,
    profile_key: str = "default",
) -> int:
    return len(list_entries(session, profile_type=profile_type, profile_key=profile_key))


def get_entry(
    session: Session,
    *,
    profile_type: str,
    profile_key: str,
    interaction_key: str,
) -> Optional[InteractionManagementEntryDB]:
    return session.exec(
        select(InteractionManagementEntryDB)
        .where(InteractionManagementEntryDB.profile_type == profile_type)
        .where(InteractionManagementEntryDB.profile_key == profile_key)
        .where(InteractionManagementEntryDB.interaction_key == interaction_key)
    ).first()


def get_entry_by_id(session: Session, entry_id: int) -> Optional[InteractionManagementEntryDB]:
    return session.get(InteractionManagementEntryDB, entry_id)


def create_entry(session: Session, payload: Dict[str, Any]) -> InteractionManagementEntryDB:
    now = datetime.now(timezone.utc)
    scan_types = payload.get("scan_types") or {}
    row = InteractionManagementEntryDB(
        profile_type=str(payload.get("profile_type") or PROFILE_TYPE_DEFAULT),
        profile_key=str(payload.get("profile_key") or "default"),
        interaction_key=str(payload["interaction_key"]).strip(),
        name=str(payload.get("name") or payload["interaction_key"]).strip(),
        category=payload.get("category"),
        category_key=payload.get("category_key"),
        scan_page=bool(scan_types.get("page_scan", payload.get("scan_page", True))),
        scan_deep=bool(scan_types.get("deep_scan", payload.get("scan_deep", True))),
        scan_tag=bool(scan_types.get("tag_scan", payload.get("scan_tag", True))),
        platforms=normalize_platforms(payload.get("platforms") or DEFAULT_PLATFORMS),
        is_active=bool(payload.get("is_active", True)),
        sort_order=int(payload.get("sort_order") or 0),
        description=payload.get("description"),
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def update_entry(
    session: Session,
    row: InteractionManagementEntryDB,
    payload: Dict[str, Any],
) -> InteractionManagementEntryDB:
    if "name" in payload and payload["name"] is not None:
        row.name = str(payload["name"]).strip()
    if "category" in payload:
        row.category = payload["category"]
    if "category_key" in payload:
        row.category_key = payload["category_key"]
    if "description" in payload:
        row.description = payload["description"]
    if "is_active" in payload and payload["is_active"] is not None:
        row.is_active = bool(payload["is_active"])
    if "sort_order" in payload and payload["sort_order"] is not None:
        row.sort_order = int(payload["sort_order"])
    if "platforms" in payload and payload["platforms"] is not None:
        row.platforms = normalize_platforms(payload["platforms"])
    scan_types = payload.get("scan_types")
    if isinstance(scan_types, dict):
        if "page_scan" in scan_types:
            row.scan_page = bool(scan_types["page_scan"])
        if "deep_scan" in scan_types:
            row.scan_deep = bool(scan_types["deep_scan"])
        if "tag_scan" in scan_types:
            row.scan_tag = bool(scan_types["tag_scan"])
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def delete_entry(session: Session, row: InteractionManagementEntryDB) -> None:
    session.delete(row)
    session.commit()


def seed_entries_if_empty(session: Session, seed_rows: List[Dict[str, Any]]) -> int:
    """Insert seed rows for Default profile when the table has no default entries."""
    if count_entries(session, profile_type=PROFILE_TYPE_DEFAULT, profile_key="default") > 0:
        return 0
    now = datetime.now(timezone.utc)
    inserted = 0
    for item in seed_rows:
        session.add(
            InteractionManagementEntryDB(
                profile_type=str(item.get("profile_type") or PROFILE_TYPE_DEFAULT),
                profile_key=str(item.get("profile_key") or "default"),
                interaction_key=str(item["interaction_key"]),
                name=str(item.get("name") or item["interaction_key"]),
                category=item.get("category"),
                category_key=item.get("category_key"),
                scan_page=bool(item.get("scan_page", True)),
                scan_deep=bool(item.get("scan_deep", True)),
                scan_tag=bool(item.get("scan_tag", True)),
                platforms=normalize_platforms(item.get("platforms") or DEFAULT_PLATFORMS),
                is_active=bool(item.get("is_active", True)),
                sort_order=int(item.get("sort_order") or 0),
                description=item.get("description"),
                created_at=now,
                updated_at=now,
            )
        )
        inserted += 1
    if inserted:
        session.commit()
    return inserted


def sync_missing_default_entries(session: Session, seed_rows: List[Dict[str, Any]]) -> int:
    """Insert any registry keys that are missing from the Default profile."""
    existing = {
        row.interaction_key
        for row in list_entries(session, profile_type=PROFILE_TYPE_DEFAULT, profile_key="default")
    }
    now = datetime.now(timezone.utc)
    inserted = 0
    for item in seed_rows:
        key = str(item["interaction_key"])
        if key in existing:
            continue
        session.add(
            InteractionManagementEntryDB(
                profile_type=PROFILE_TYPE_DEFAULT,
                profile_key="default",
                interaction_key=key,
                name=str(item.get("name") or key),
                category=item.get("category"),
                category_key=item.get("category_key"),
                scan_page=bool(item.get("scan_page", True)),
                scan_deep=bool(item.get("scan_deep", True)),
                scan_tag=bool(item.get("scan_tag", True)),
                platforms=normalize_platforms(item.get("platforms") or DEFAULT_PLATFORMS),
                is_active=bool(item.get("is_active", True)),
                sort_order=int(item.get("sort_order") or 0),
                description=item.get("description"),
                created_at=now,
                updated_at=now,
            )
        )
        inserted += 1
    if inserted:
        session.commit()
    return inserted
