"""Project uniqueness rules: owner + domain URL + analytics tool."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import func
from sqlmodel import Session

from models import ProjectDB


def canonical_analytics_tool_key(tool: Optional[str]) -> Optional[str]:
    """Normalize analytics tool labels to a stable comparison key."""
    if tool is None:
        return None
    normalized = str(tool).strip().lower()
    if not normalized or normalized in {"none", "not detected", "no analytics implemented"}:
        return None
    # Multi-tool wizard selections are stored as comma-separated catalog labels.
    if "," in normalized:
        return f"multi:{normalized}"
    if "google tag manager" in normalized or normalized == "gtm":
        return "gtm"
    if "google analytics" in normalized or normalized == "ga":
        return "google_analytics"
    if (
        "experience platform web sdk" in normalized
        or "aep web sdk" in normalized
        or normalized in {"aep", "aep websdk", "websdk"}
    ):
        return "aep_websdk"
    if "tealium" in normalized:
        return "tealium"
    if "adobe launch" in normalized or "adobe analytics" in normalized or normalized == "launch":
        return "adobe_launch"
    return normalized


def find_conflicting_project(
    db: Session,
    *,
    owner: str,
    domain_url: Optional[str],
    analytics_tool: Optional[str],
    exclude_project_id: Optional[int] = None,
) -> Optional[ProjectDB]:
    """
    Return an active project that already uses the same owner + URL + tool key.

    When analytics_tool is empty/unknown, no conflict is raised (tool is assigned after scan).
    """
    if not domain_url:
        return None

    tool_key = canonical_analytics_tool_key(analytics_tool)
    if not tool_key:
        return None

    owner_norm = str(owner or "").strip().lower()
    if not owner_norm:
        return None

    query = db.query(ProjectDB).filter(
        ProjectDB.project_domain_url == domain_url,
        func.lower(func.trim(ProjectDB.owner)) == owner_norm,
        ProjectDB.is_active == True,
    )
    if exclude_project_id is not None:
        query = query.filter(ProjectDB.id != exclude_project_id)

    for candidate in query.all():
        if canonical_analytics_tool_key(candidate.project_analytics_tool) == tool_key:
            return candidate
    return None


def duplicate_project_detail(existing: ProjectDB, owner: str) -> str:
    tool_label = existing.project_analytics_tool or "unknown tool"
    return (
        f"A project with this URL and analytics tool already exists for owner '{owner}' "
        f"(project_id={existing.id}, tool='{tool_label}')."
    )
