"""API routes for Interaction Management (Default + Domain/Tier profiles)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from core.governance.deploy_authz import require_admin
from core.interaction_management.defaults import normalize_selected_profile, profile_catalog
from core.interaction_management.service import (
    bootstrap_interaction_management,
    create_domain_record,
    create_interaction,
    list_audit_interaction_scope,
    list_profile_interactions,
    move_category_to_tier,
    move_interaction_to_tier,
    patch_interaction,
    remove_interaction,
    set_interaction_active,
)
from database import get_db
from db.query.interaction_management_queries import list_domains
from middleware.jwt_auth import get_current_user
from models import UserDB
from models.interaction_management import PROFILE_TYPE_DEFAULT, VALID_PROFILE_TYPES, domain_to_dict
from models.interaction_management_api_schemas import (
    InteractionDomainCreatePayload,
    InteractionEntryCreatePayload,
    InteractionEntryPatchPayload,
    InteractionMoveCategoryTierPayload,
    InteractionMoveTierPayload,
)

router = APIRouter(prefix="/api/interaction-management", tags=["Interaction Management"])


def _resolve_profile(
    profile_type: Optional[str],
    profile_key: Optional[str] = None,
    *,
    domain_key: Optional[str] = None,
    tier_key: Optional[str] = None,
) -> Dict[str, str]:
    cleaned_type = (profile_type or PROFILE_TYPE_DEFAULT).strip().lower()
    if cleaned_type == "tier":
        cleaned_type = "domain"
    if cleaned_type not in VALID_PROFILE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid profile_type. Expected one of: {', '.join(sorted(VALID_PROFILE_TYPES))}",
        )
    return normalize_selected_profile(
        cleaned_type,
        profile_key,
        domain_key=domain_key,
        tier_key=tier_key,
    )


@router.get("/profiles", response_model=Dict[str, Any])
def read_profiles(
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    domains = [domain_to_dict(row) for row in list_domains(db, active_only=True)]
    return profile_catalog(domains)


@router.post("/domains", response_model=Dict[str, Any])
def create_domain_entry(
    payload: InteractionDomainCreatePayload,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    try:
        return create_domain_record(db, payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/interactions", response_model=Dict[str, Any])
def read_interactions(
    profile_type: str = Query(default=PROFILE_TYPE_DEFAULT),
    profile_key: Optional[str] = Query(default=None),
    domain_key: Optional[str] = Query(default=None),
    tier_key: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    selected = _resolve_profile(
        profile_type,
        profile_key,
        domain_key=domain_key,
        tier_key=tier_key,
    )
    return list_profile_interactions(
        db,
        profile_type=selected["profile_type"],
        profile_key=selected["profile_key"],
        domain_key=selected.get("domain_key") or None,
        tier_key=selected.get("tier_key") or None,
    )


@router.get("/audit-scope", response_model=Dict[str, Any])
def read_audit_scope(
    mode: str = Query(default="default", description="default | tier"),
    tier_key: Optional[str] = Query(default=None),
    tier_keys: Optional[List[str]] = Query(
        default=None,
        description="One or more tier keys for multi-tier audits (tier_1,tier_2,…)",
    ),
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    """Active interaction keys for Default or Tier-based audits (any authenticated user)."""
    _ = current_user
    return list_audit_interaction_scope(
        db, mode=mode, tier_key=tier_key, tier_keys=tier_keys
    )


@router.post("/interactions", response_model=Dict[str, Any])
def create_interaction_entry(
    payload: InteractionEntryCreatePayload,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    selected = _resolve_profile(
        payload.profile_type,
        payload.profile_key,
        domain_key=payload.domain_key,
        tier_key=payload.tier_key,
    )
    data = payload.model_dump()
    data.update(selected)
    try:
        return create_interaction(db, data)
    except ValueError as exc:
        status = 409 if "already exists" in str(exc).lower() or "unknown domain" in str(exc).lower() else 400
        if "unknown domain" in str(exc).lower():
            status = 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc


@router.patch("/interactions/{entry_id}", response_model=Dict[str, Any])
def patch_interaction_entry(
    entry_id: int,
    payload: InteractionEntryPatchPayload,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    updated = patch_interaction(db, entry_id, payload.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail=f"Interaction entry '{entry_id}' not found")
    return updated


@router.post("/interactions/{entry_id}/enable", response_model=Dict[str, Any])
def enable_interaction_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    updated = set_interaction_active(db, entry_id, is_active=True)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Interaction entry '{entry_id}' not found")
    return updated


@router.post("/interactions/{entry_id}/disable", response_model=Dict[str, Any])
def disable_interaction_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    updated = set_interaction_active(db, entry_id, is_active=False)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Interaction entry '{entry_id}' not found")
    return updated


@router.post("/interactions/{entry_id}/move-tier", response_model=Dict[str, Any])
def move_interaction_tier(
    entry_id: int,
    payload: InteractionMoveTierPayload,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    """Switch a Tier-catalog interaction to another tier (Default catalog is untouched)."""
    require_admin(current_user)
    try:
        return move_interaction_to_tier(db, entry_id, target_tier_key=payload.tier_key)
    except ValueError as exc:
        message = str(exc)
        status = 404 if "not found" in message.lower() else 400
        raise HTTPException(status_code=status, detail=message) from exc


@router.post("/interactions/move-category-tier", response_model=Dict[str, Any])
def move_category_tier(
    payload: InteractionMoveCategoryTierPayload,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    """Move an entire category/family of Tier interactions to another tier."""
    require_admin(current_user)
    try:
        return move_category_to_tier(
            db,
            category_key=payload.category_key,
            from_tier_key=payload.from_tier_key,
            target_tier_key=payload.tier_key,
        )
    except ValueError as exc:
        message = str(exc)
        status = 404 if "not found" in message.lower() else 400
        raise HTTPException(status_code=status, detail=message) from exc


@router.delete("/interactions/{entry_id}")
def delete_interaction_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, str]:
    require_admin(current_user)
    if not remove_interaction(db, entry_id):
        raise HTTPException(status_code=404, detail=f"Interaction entry '{entry_id}' not found")
    return {"status": "deleted", "id": str(entry_id)}


@router.post("/bootstrap")
def bootstrap_entries(
    current_user: UserDB = Depends(get_current_user),
) -> Dict[str, Any]:
    require_admin(current_user)
    inserted = bootstrap_interaction_management()
    return {"inserted": inserted}
