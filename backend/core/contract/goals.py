"""Goals stage — interactions + platforms scope only (architecture §6.1).

KPI / metrics / events / project_complete_details belong in ``core.contract.xdr``.
Controllers own HTTP; this module is the Step 1 home for Goals helpers.

Platform selection persists on ``projects.project_analytics_tool`` (no new migration):
comma-separated catalog labels matching the Define Goals / audit wizard UI.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from sqlmodel import Session

from core.audit.diagnosis_capabilities import normalize_audit_types
from core.audit.interaction_filter_service import (
    AuditInteractionFilterConfigError,
    get_audit_interaction_filters,
    update_audit_interaction_filters,
)
from core.platform.ids import (
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    PLATFORM_LAUNCH,
    normalize_platform_id,
)
from models import ProjectDB

__all__ = [
    "GoalsManager",
    "get_goals_manager",
    "AuditInteractionFilterConfigError",
    "get_audit_interaction_filters",
    "update_audit_interaction_filters",
    "platforms_from_analytics_tool",
    "analytics_tool_from_platforms",
]

# Labels aligned with frontend audit wizard catalog / project-analytics-tool helpers.
_PLATFORM_TO_LABEL = {
    PLATFORM_LAUNCH: "Adobe Analytics",
    PLATFORM_GTM: "GTM & GA4",
    PLATFORM_AEP_WEBSDK: "AEP Web SDK",
}

_LABEL_ORDER = (PLATFORM_LAUNCH, PLATFORM_GTM, PLATFORM_AEP_WEBSDK)


def platforms_from_analytics_tool(tool_raw: Optional[str]) -> List[str]:
    """Infer canonical platform ids from ``project_analytics_tool`` text."""
    tool = str(tool_raw or "").strip().lower()
    if not tool:
        return []

    found: List[str] = []
    # Split multi-select ("GTM & GA4, Adobe Analytics") then also scan whole string.
    segments = [s.strip() for s in tool.split(",") if s.strip()] or [tool]
    for segment in segments:
        key = normalize_platform_id(segment, default="")
        if key in _PLATFORM_TO_LABEL and key not in found:
            found.append(key)
            continue
        # Label / free-text heuristics (same idea as frontend inferAllowedAuditTypes).
        if (
            "google tag manager" in segment
            or segment == "gtm"
            or "gtm" in segment
            or "ga4" in segment
        ):
            if PLATFORM_GTM not in found:
                found.append(PLATFORM_GTM)
        if (
            "web sdk" in segment
            or "aep" in segment
            or "experience platform" in segment
        ):
            if PLATFORM_AEP_WEBSDK not in found:
                found.append(PLATFORM_AEP_WEBSDK)
        if (
            "adobe launch" in segment
            or "adobe analytics" in segment
            or segment == "launch"
            or ("launch" in segment and "tealium" not in segment)
        ):
            if PLATFORM_LAUNCH not in found:
                found.append(PLATFORM_LAUNCH)

    # Stable product order
    return [p for p in _LABEL_ORDER if p in found]


def analytics_tool_from_platforms(platforms: Sequence[str]) -> str:
    """Build ``project_analytics_tool`` label string from canonical platform ids."""
    normalized = normalize_audit_types(list(platforms))
    labels = [_PLATFORM_TO_LABEL[p] for p in _LABEL_ORDER if p in normalized]
    return ", ".join(labels)


class GoalsManager:
    """Interaction + platform selection for the Define Goals stage."""

    def get_interaction_scope(self, session: Optional[Session] = None) -> Any:
        return get_audit_interaction_filters(session)

    def save_interaction_scope(self, session: Session, payload: Dict[str, Any]) -> Any:
        return update_audit_interaction_filters(session, payload)

    def get_platform_selection(
        self,
        session: Session,
        *,
        project_id: int,
    ) -> Dict[str, Any]:
        project = session.get(ProjectDB, project_id)
        if project is None:
            raise ValueError(f"Project with ID {project_id} not found")
        platforms = platforms_from_analytics_tool(project.project_analytics_tool)
        return {
            "project_id": project_id,
            "platforms": platforms,
            "project_analytics_tool": project.project_analytics_tool,
        }

    def save_platform_selection(
        self,
        session: Session,
        *,
        project_id: int,
        platforms: List[str],
    ) -> Dict[str, Any]:
        """Persist Goals platform picker onto ``projects.project_analytics_tool``."""
        project = session.get(ProjectDB, project_id)
        if project is None:
            raise ValueError(f"Project with ID {project_id} not found")

        normalized = normalize_audit_types(list(platforms or []))
        # Stable product order (launch, gtm, aep_websdk) independent of request order.
        ordered = [p for p in _LABEL_ORDER if p in normalized]
        label = analytics_tool_from_platforms(ordered)
        project.project_analytics_tool = label
        session.add(project)
        session.commit()
        session.refresh(project)

        return {
            "project_id": project_id,
            "platforms": ordered,
            "project_analytics_tool": project.project_analytics_tool,
        }


def get_goals_manager() -> GoalsManager:
    return GoalsManager()
