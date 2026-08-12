"""DB queries for Interaction Management domains and entries."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlmodel import Session, select

from core.interaction_management.defaults import (
    CANONICAL_INTERACTION_KEYS,
    is_retired_interaction_key,
)
from models.interaction_management import (
    InteractionManagementDomainDB,
    InteractionManagementEntryDB,
    PROFILE_TYPE_DEFAULT,
    PROFILE_TYPE_DOMAIN,
    make_domain_tier_key,
    parse_domain_tier_key,
)


def list_domains(session: Session, *, active_only: bool = True) -> List[InteractionManagementDomainDB]:
    stmt = select(InteractionManagementDomainDB).order_by(
        InteractionManagementDomainDB.sort_order,
        InteractionManagementDomainDB.name,
    )
    if active_only:
        stmt = stmt.where(InteractionManagementDomainDB.is_active == True)  # noqa: E712
    return list(session.exec(stmt).all())


def get_domain_by_key(session: Session, key: str) -> Optional[InteractionManagementDomainDB]:
    return session.exec(
        select(InteractionManagementDomainDB).where(InteractionManagementDomainDB.key == key)
    ).first()


def create_domain(session: Session, payload: Dict[str, Any]) -> InteractionManagementDomainDB:
    now = datetime.now(timezone.utc)
    row = InteractionManagementDomainDB(
        key=str(payload["key"]).strip().lower(),
        name=str(payload.get("name") or payload["key"]).strip(),
        industry=(str(payload["industry"]).strip().lower() if payload.get("industry") else None),
        description=payload.get("description"),
        is_active=bool(payload.get("is_active", True)),
        sort_order=int(payload.get("sort_order") or 0),
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def seed_domains_if_empty(session: Session, seed_rows: List[Dict[str, Any]]) -> int:
    existing = {row.key for row in list_domains(session, active_only=False)}
    now = datetime.now(timezone.utc)
    inserted = 0
    for item in seed_rows:
        key = str(item["key"]).strip().lower()
        if key in existing:
            continue
        session.add(
            InteractionManagementDomainDB(
                key=key,
                name=str(item.get("name") or key),
                industry=(str(item["industry"]).strip().lower() if item.get("industry") else None),
                description=item.get("description"),
                is_active=bool(item.get("is_active", True)),
                sort_order=int(item.get("sort_order") or 0),
                created_at=now,
                updated_at=now,
            )
        )
        inserted += 1
    if inserted:
        session.commit()
    return inserted


def list_entries(
    session: Session,
    *,
    profile_type: str = PROFILE_TYPE_DEFAULT,
    profile_key: Optional[str] = "default",
) -> List[InteractionManagementEntryDB]:
    stmt = (
        select(InteractionManagementEntryDB)
        .where(InteractionManagementEntryDB.profile_type == profile_type)
        .order_by(
            InteractionManagementEntryDB.category,
            InteractionManagementEntryDB.sort_order,
            InteractionManagementEntryDB.name,
        )
    )
    if profile_key is not None:
        stmt = stmt.where(InteractionManagementEntryDB.profile_key == profile_key)
    return list(session.exec(stmt).all())


def count_entries(
    session: Session,
    *,
    profile_type: str = PROFILE_TYPE_DEFAULT,
    profile_key: str = "default",
) -> int:
    return len(list_entries(session, profile_type=profile_type, profile_key=profile_key))


def list_interaction_keys_for_profile_type(
    session: Session,
    *,
    profile_type: str,
) -> set[str]:
    """All interaction_key values present for a profile type (any profile_key)."""
    rows = list_entries(session, profile_type=profile_type, profile_key=None)
    return {
        str(row.interaction_key).strip()
        for row in rows
        if str(row.interaction_key or "").strip()
    }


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


def _entry_domain_fields(payload: Dict[str, Any]) -> Dict[str, Optional[str]]:
    profile_type = str(payload.get("profile_type") or PROFILE_TYPE_DEFAULT)
    profile_key = str(payload.get("profile_key") or "default")
    if profile_type != PROFILE_TYPE_DOMAIN:
        return {"domain_key": None, "tier_key": None, "profile_key": "default"}

    domain_key = (payload.get("domain_key") or "").strip().lower() or None
    tier_key = (payload.get("tier_key") or "").strip().lower() or None
    if not tier_key:
        parsed_domain, parsed_tier = parse_domain_tier_key(profile_key)
        domain_key = domain_key or parsed_domain
        tier_key = parsed_tier or "tier_1"
    composed = make_domain_tier_key(str(domain_key or ""), str(tier_key))
    return {"domain_key": domain_key, "tier_key": tier_key, "profile_key": composed}


def create_entry(session: Session, payload: Dict[str, Any]) -> InteractionManagementEntryDB:
    now = datetime.now(timezone.utc)
    domain_fields = _entry_domain_fields(payload)
    row = InteractionManagementEntryDB(
        profile_type=str(payload.get("profile_type") or PROFILE_TYPE_DEFAULT),
        profile_key=str(domain_fields["profile_key"] or "default"),
        domain_key=domain_fields["domain_key"],
        tier_key=domain_fields["tier_key"],
        interaction_key=str(payload["interaction_key"]).strip(),
        name=str(payload.get("name") or payload["interaction_key"]).strip(),
        category=payload.get("category"),
        category_key=payload.get("category_key"),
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
    if "profile_key" in payload and payload["profile_key"] is not None:
        row.profile_key = str(payload["profile_key"]).strip().lower()
    if "tier_key" in payload:
        row.tier_key = (
            str(payload["tier_key"]).strip().lower() if payload["tier_key"] else None
        )
    if "domain_key" in payload:
        row.domain_key = (
            str(payload["domain_key"]).strip().lower() if payload["domain_key"] else None
        )
    row.updated_at = datetime.now(timezone.utc)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def delete_entry(session: Session, row: InteractionManagementEntryDB) -> None:
    session.delete(row)
    session.commit()


def backfill_entry_domain_tier_fields(session: Session) -> int:
    """Fill domain_key/tier_key on legacy domain rows from profile_key."""
    updated = 0
    now = datetime.now(timezone.utc)
    rows = session.exec(
        select(InteractionManagementEntryDB).where(
            InteractionManagementEntryDB.profile_type == PROFILE_TYPE_DOMAIN
        )
    ).all()
    for row in rows:
        domain_key, tier_key = parse_domain_tier_key(row.profile_key)
        if row.domain_key == domain_key and row.tier_key == tier_key:
            continue
        row.domain_key = domain_key
        row.tier_key = tier_key
        row.updated_at = now
        session.add(row)
        updated += 1
    if updated:
        session.commit()
    return updated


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
                domain_key=item.get("domain_key"),
                tier_key=item.get("tier_key"),
                interaction_key=str(item["interaction_key"]),
                name=str(item.get("name") or item["interaction_key"]),
                category=item.get("category"),
                category_key=item.get("category_key"),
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


def seed_entries_for_profiles_if_empty(
    session: Session,
    seed_rows: List[Dict[str, Any]],
    *,
    profile_type: str,
    profile_key: str,
) -> int:
    """Insert seed rows for one profile when that profile has no entries yet."""
    if count_entries(session, profile_type=profile_type, profile_key=profile_key) > 0:
        return 0
    now = datetime.now(timezone.utc)
    inserted = 0
    for item in seed_rows:
        if str(item.get("profile_type") or "") != profile_type:
            continue
        if str(item.get("profile_key") or "") != profile_key:
            continue
        session.add(
            InteractionManagementEntryDB(
                profile_type=profile_type,
                profile_key=profile_key,
                domain_key=item.get("domain_key"),
                tier_key=item.get("tier_key"),
                interaction_key=str(item["interaction_key"]),
                name=str(item.get("name") or item["interaction_key"]),
                category=item.get("category"),
                category_key=item.get("category_key"),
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


def sync_missing_tier_entries(session: Session, seed_rows: List[Dict[str, Any]]) -> int:
    """Insert missing registry keys into their seeded tier profile.

    Never re-seed a key that already exists on *any* tier profile (so moving
    Tier 1 → Tier 2 does not recreate the row under Tier 1 on the next list).
    """
    now = datetime.now(timezone.utc)
    inserted = 0
    by_profile: Dict[str, List[Dict[str, Any]]] = {}
    for item in seed_rows:
        if str(item.get("profile_type") or "") != PROFILE_TYPE_DOMAIN:
            continue
        profile_key = str(item.get("profile_key") or "").strip().lower()
        if not profile_key:
            continue
        by_profile.setdefault(profile_key, []).append(item)

    # Keys already assigned to any tier catalog (including after user moves).
    assigned_anywhere = list_interaction_keys_for_profile_type(
        session, profile_type=PROFILE_TYPE_DOMAIN
    )

    for profile_key, rows in by_profile.items():
        existing = {
            row.interaction_key
            for row in list_entries(
                session, profile_type=PROFILE_TYPE_DOMAIN, profile_key=profile_key
            )
        }
        for item in rows:
            key = str(item["interaction_key"])
            if is_retired_interaction_key(key) or key not in CANONICAL_INTERACTION_KEYS:
                continue
            if key in existing or key in assigned_anywhere:
                continue
            session.add(
                InteractionManagementEntryDB(
                    profile_type=PROFILE_TYPE_DOMAIN,
                    profile_key=profile_key,
                    domain_key=None,
                    tier_key=item.get("tier_key") or profile_key,
                    interaction_key=key,
                    name=str(item.get("name") or key),
                    category=item.get("category"),
                    category_key=item.get("category_key"),
                    is_active=bool(item.get("is_active", True)),
                    sort_order=int(item.get("sort_order") or 0),
                    description=item.get("description"),
                    created_at=now,
                    updated_at=now,
                )
            )
            inserted += 1
            existing.add(key)
            assigned_anywhere.add(key)
    if inserted:
        session.commit()
    return inserted


def enforce_unique_tier_interaction_keys(session: Session) -> int:
    """Keep each interaction_key in at most one Tier profile.

    If duplicates exist (e.g. sync re-seeded after a move), prefer the row that
    is *not* on the seeded default tier; otherwise keep the newest updated_at.
    """
    from core.interaction_management.defaults import default_tier_for_interaction_key

    rows = list_entries(session, profile_type=PROFILE_TYPE_DOMAIN, profile_key=None)
    by_key: Dict[str, List[InteractionManagementEntryDB]] = {}
    for row in rows:
        key = str(row.interaction_key or "").strip()
        if not key:
            continue
        by_key.setdefault(key, []).append(row)

    removed = 0
    for key, group in by_key.items():
        if len(group) <= 1:
            continue
        seed_tier = default_tier_for_interaction_key(key)
        non_seed = [
            row
            for row in group
            if str(row.profile_key or "").strip().lower() != seed_tier
            and str(row.tier_key or "").strip().lower() != seed_tier
        ]
        candidates = non_seed or group

        def _sort_key(row: InteractionManagementEntryDB) -> datetime:
            return row.updated_at or row.created_at or datetime.min.replace(tzinfo=timezone.utc)

        keep = max(candidates, key=_sort_key)
        for row in group:
            if row.id == keep.id:
                continue
            session.delete(row)
            removed += 1
    if removed:
        session.commit()
    return removed


def purge_retired_interaction_entries(session: Session) -> int:
    """Delete Interaction Management rows for retired keys (e.g. legacy ``cta``)."""
    from core.interaction_management.defaults import RETIRED_INTERACTION_KEYS

    if not RETIRED_INTERACTION_KEYS:
        return 0
    rows = session.exec(select(InteractionManagementEntryDB)).all()
    removed = 0
    for row in rows:
        key = str(row.interaction_key or "").strip().lower()
        if key not in RETIRED_INTERACTION_KEYS:
            continue
        session.delete(row)
        removed += 1
    if removed:
        session.commit()
    return removed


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
                domain_key=None,
                tier_key=None,
                interaction_key=key,
                name=str(item.get("name") or key),
                category=item.get("category"),
                category_key=item.get("category_key"),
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
