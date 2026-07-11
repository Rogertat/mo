"""Goals stage — interactions + platforms scope only (architecture §6.1).

KPI / metrics / events / project_complete_details belong in ``core.contract.xdr``.
Controllers own HTTP; this module is the Step 1 home for Goals helpers.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlmodel import Session

from core.audit.interaction_filter_service import (
    AuditInteractionFilterConfigError,
    get_audit_interaction_filters,
    update_audit_interaction_filters,
)

__all__ = [
    "GoalsManager",
    "get_goals_manager",
    "AuditInteractionFilterConfigError",
    "get_audit_interaction_filters",
    "update_audit_interaction_filters",
]


class GoalsManager:
    """Interaction + platform selection for the Define Goals stage."""

    def get_interaction_scope(self, session: Optional[Session] = None) -> Any:
        return get_audit_interaction_filters(session)

    def save_interaction_scope(self, session: Session, payload: Dict[str, Any]) -> Any:
        return update_audit_interaction_filters(session, payload)

    def save_platform_selection(
        self,
        *,
        project_id: int,
        platforms: List[str],
    ) -> Dict[str, Any]:
        """Seam for platform selection persistence (wired fully in Step 2)."""
        return {"project_id": project_id, "platforms": list(platforms or [])}


def get_goals_manager() -> GoalsManager:
    return GoalsManager()
