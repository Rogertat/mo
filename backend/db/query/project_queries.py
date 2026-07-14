"""Project + project_complete_details query helpers (architecture §15.4)."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from sqlalchemy import func
from sqlmodel import Session, desc, select

from models import Industry, ProjectCompleteDetailsDB, ProjectDB


def build_project_filter_statement(
    *,
    owner: Optional[str] = None,
    project_type: Optional[str] = None,
    industry: Optional[str] = None,
    platform: Optional[str] = None,
    environment: Optional[str] = None,
    analytics_tool: Optional[str] = None,
    is_active: Optional[bool] = True,
):
    """Build project list SELECT with optional filters (newest first)."""
    statement = select(ProjectDB)

    if owner:
        statement = statement.where(ProjectDB.owner == owner)
    if project_type:
        statement = statement.where(ProjectDB.project_type == project_type)
    if industry:
        statement = statement.where(ProjectDB.project_industry == industry)
    if platform:
        statement = statement.where(ProjectDB.project_platform == platform)
    if environment:
        statement = statement.where(ProjectDB.project_environment == environment)
    if analytics_tool:
        statement = statement.where(ProjectDB.project_analytics_tool == analytics_tool)
    if is_active is not None:
        statement = statement.where(ProjectDB.is_active == is_active)

    return statement.order_by(desc(ProjectDB.created_date))


def list_projects(
    db: Session,
    *,
    owner: Optional[str] = None,
    project_type: Optional[str] = None,
    industry: Optional[str] = None,
    platform: Optional[str] = None,
    environment: Optional[str] = None,
    analytics_tool: Optional[str] = None,
    is_active: Optional[bool] = True,
) -> List[ProjectDB]:
    statement = build_project_filter_statement(
        owner=owner,
        project_type=project_type,
        industry=industry,
        platform=platform,
        environment=environment,
        analytics_tool=analytics_tool,
        is_active=is_active,
    )
    return list(db.exec(statement).all())


def get_project_by_id(db: Session, project_id: int) -> Optional[ProjectDB]:
    return db.get(ProjectDB, project_id)


def list_projects_by_ids(db: Session, project_ids: Sequence[int]) -> List[ProjectDB]:
    ids = [int(i) for i in project_ids if i is not None]
    if not ids:
        return []
    statement = select(ProjectDB).where(ProjectDB.id.in_(ids))
    return list(db.exec(statement).all())


def get_industry_lookup(db: Session, projects: List[ProjectDB]) -> Dict[int, str]:
    """Map industry_id → name for the given projects."""
    industry_lookup: Dict[int, str] = {}
    if not projects:
        return industry_lookup
    industry_ids = [p.project_industry_id for p in projects if p.project_industry_id]
    if not industry_ids:
        return industry_lookup
    industries = db.exec(select(Industry).where(Industry.id.in_(industry_ids))).all()
    return {ind.id: ind.name for ind in industries}


def list_active_projects_by_url_and_owner(
    db: Session,
    *,
    domain_url: str,
    owner_norm: str,
    exclude_project_id: Optional[int] = None,
) -> List[ProjectDB]:
    """Active projects matching domain URL + owner (case-insensitive)."""
    query = db.query(ProjectDB).filter(
        ProjectDB.project_domain_url == domain_url,
        func.lower(func.trim(ProjectDB.owner)) == owner_norm,
        ProjectDB.is_active == True,  # noqa: E712
    )
    if exclude_project_id is not None:
        query = query.filter(ProjectDB.id != exclude_project_id)
    return list(query.all())


def get_complete_details_by_project(
    db: Session,
    project_id: int,
    *,
    active_only: bool = False,
) -> Optional[ProjectCompleteDetailsDB]:
    statement = select(ProjectCompleteDetailsDB).where(
        ProjectCompleteDetailsDB.project_id == project_id
    )
    if active_only:
        statement = statement.where(
            ProjectCompleteDetailsDB.is_active == True  # noqa: E712
        ).order_by(ProjectCompleteDetailsDB.updated_date.desc())
    return db.exec(statement).first()


def list_complete_details_by_project(
    db: Session,
    project_id: int,
) -> List[ProjectCompleteDetailsDB]:
    statement = select(ProjectCompleteDetailsDB).where(
        ProjectCompleteDetailsDB.project_id == project_id
    )
    return list(db.exec(statement).all())
