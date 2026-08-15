"""Project governance helpers (Step 1 extract from base_controller).

Uniqueness rules plus shared format/update helpers used by project routes.
HTTP/auth stay in controllers; this module holds the reusable project logic.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlmodel import Session

from core.constants.messages import DATE_FORMAT
from models import ProjectDB
from models.project_schemas import ProjectUpdate

__all__ = [
    "canonical_analytics_tool_key",
    "find_conflicting_project",
    "duplicate_project_detail",
    "normalize_project_url",
    "format_project_dict",
    "update_project_fields",
]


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

    from db.query.project_queries import list_active_projects_by_url_and_owner

    for candidate in list_active_projects_by_url_and_owner(
        db,
        domain_url=domain_url,
        owner_norm=owner_norm,
        exclude_project_id=exclude_project_id,
    ):
        if canonical_analytics_tool_key(candidate.project_analytics_tool) == tool_key:
            return candidate
    return None


def duplicate_project_detail(existing: ProjectDB, owner: str) -> str:
    tool_label = existing.project_analytics_tool or "unknown tool"
    return (
        f"A project with this URL and analytics tool already exists for owner '{owner}' "
        f"(project_id={existing.id}, tool='{tool_label}')."
    )


def normalize_project_url(url: Optional[str]) -> Optional[str]:
    """Strip scheme/www and empty strings for stored project URL fields."""
    if not url:
        return None
    if isinstance(url, str) and url.strip() == "":
        return None
    url = url.strip()
    if not url:
        return None
    if url.startswith("http://"):
        url = url[7:]
    elif url.startswith("https://"):
        url = url[8:]
    if url.startswith("www."):
        url = url[4:]
    return url


def format_project_dict(project: ProjectDB, industry_name: Optional[str] = None) -> Dict[str, Any]:
    """Format project as dictionary for API response."""
    import logging

    logging.getLogger(__name__).debug(
        "Project %s (%s): XDR=%s, TagXpert=%s",
        project.id,
        project.project_name,
        project.xdr_status,
        project.tagxpert_status,
    )
    return {
        "id": project.id,
        "title": project.title,
        "owner": project.owner,
        "created_date": project.created_date.strftime(DATE_FORMAT),
        "xdr_status": project.xdr_status,
        "tagxpert_status": project.tagxpert_status,
        "validate_status": project.validate_status,
        "project_type": project.project_type,
        "project_name": project.project_name,
        "project_description": project.project_description,
        "project_industry": project.project_industry,
        "project_platform": project.project_platform,
        "project_domain_url": project.project_domain_url,
        "project_dev_url": project.project_dev_url,
        "project_qa_url": project.project_qa_url,
        "project_environment": project.project_environment,
        "project_analytics_tool": project.project_analytics_tool,
        "project_detected_tools": project.project_detected_tools,
        "tag_management_type": project.tag_management_type,
        "has_details": False,  # Simplified - avoid relationship loading
        "project_industry_id": project.project_industry_id,
        "industry_name": industry_name,
    }


def update_project_fields(db_project: ProjectDB, project_update: ProjectUpdate) -> None:
    """Update project fields based on provided data.

    Uses exclude_unset semantics: omitted fields stay unchanged. URL fields that
    are explicitly set to null/empty are cleared (normalized to None).
    """
    try:
        payload = project_update.model_dump(exclude_unset=True)
    except Exception:
        payload = project_update.dict(exclude_unset=True)

    field_mappings = [
        ("title", "title"),
        ("owner", "owner"),
        ("xdr_status", "xdr_status"),
        ("tagxpert_status", "tagxpert_status"),
        ("validate_status", "validate_status"),
        ("project_type", "project_type"),
        ("project_name", "project_name"),
        ("project_description", "project_description"),
        ("project_industry", "project_industry"),
        ("project_platform", "project_platform"),
        ("project_domain_url", "project_domain_url"),
        ("project_dev_url", "project_dev_url"),
        ("project_qa_url", "project_qa_url"),
        ("project_environment", "project_environment"),
        ("project_analytics_tool", "project_analytics_tool"),
        ("project_detected_tools", "project_detected_tools"),
        ("tag_management_type", "tag_management_type"),
        ("is_active", "is_active"),
    ]

    url_fields = {"project_domain_url", "project_dev_url", "project_qa_url"}

    for update_field, db_field in field_mappings:
        if update_field not in payload:
            continue
        update_value = payload[update_field]
        if db_field in url_fields:
            setattr(db_project, db_field, normalize_project_url(update_value))
        elif update_value is not None:
            setattr(db_project, db_field, update_value)
