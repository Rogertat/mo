"""Project + project_complete_details query helpers (architecture §15.4)."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from sqlalchemy import and_, func, or_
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
    q: Optional[str] = None,
    require_domain_url: bool = False,
    require_analytics_tool: bool = False,
    exclude_stages: Optional[Sequence[str]] = None,
    include_stages: Optional[Sequence[str]] = None,
    xdr_goal_status: Optional[str] = None,
    sort: str = "newest",
):
    """Build project list SELECT with optional filters."""
    statement = select(ProjectDB)

    if owner:
        statement = statement.where(ProjectDB.owner == owner)
    if project_type:
        statement = statement.where(ProjectDB.project_type == project_type)
    if industry:
        statement = statement.where(ProjectDB.project_industry == industry)
    if platform:
        # FE uses "web"/"mobile"; DB stores "Web"/"Mobile"
        platform_norm = str(platform).strip().lower()
        if platform_norm == "web":
            statement = statement.where(
                or_(
                    ProjectDB.project_platform == "Web",
                    ProjectDB.project_platform.is_(None),
                    ProjectDB.project_platform == "",
                )
            )
        elif platform_norm == "mobile":
            statement = statement.where(ProjectDB.project_platform == "Mobile")
        else:
            statement = statement.where(ProjectDB.project_platform == platform)
    if environment:
        statement = statement.where(ProjectDB.project_environment == environment)
    if analytics_tool:
        tool = str(analytics_tool).strip().lower()
        if tool == "google tag manager" or tool == "gtm":
            statement = statement.where(
                or_(
                    func.lower(ProjectDB.project_analytics_tool).contains("google tag manager"),
                    func.lower(ProjectDB.project_analytics_tool) == "gtm",
                )
            )
        elif tool in {"adobe experience platform web sdk", "aep", "aep web sdk"}:
            statement = statement.where(
                or_(
                    func.lower(ProjectDB.project_analytics_tool).contains("web sdk"),
                    func.lower(ProjectDB.project_analytics_tool).contains("aep"),
                )
            )
        elif tool == "adobe analytics":
            statement = statement.where(
                func.lower(ProjectDB.project_analytics_tool).contains("adobe analytics")
            )
        elif tool == "no analytics":
            statement = statement.where(
                func.lower(ProjectDB.project_analytics_tool).contains("no analytics")
            )
        else:
            statement = statement.where(ProjectDB.project_analytics_tool == analytics_tool)
    if is_active is not None:
        statement = statement.where(ProjectDB.is_active == is_active)

    if require_domain_url:
        statement = statement.where(
            ProjectDB.project_domain_url.is_not(None),
            ProjectDB.project_domain_url != "",
        )
    if require_analytics_tool:
        statement = statement.where(
            ProjectDB.project_analytics_tool.is_not(None),
            ProjectDB.project_analytics_tool != "",
        )

    search = (q or "").strip()
    if search:
        like = f"%{search}%"
        statement = statement.where(
            or_(
                ProjectDB.title.ilike(like),
                ProjectDB.project_name.ilike(like),
                ProjectDB.project_domain_url.ilike(like),
                ProjectDB.project_analytics_tool.ilike(like),
                ProjectDB.project_platform.ilike(like),
            )
        )

    stage_clause = _stage_filter_clause(include_stages=include_stages, exclude_stages=exclude_stages)
    if stage_clause is not None:
        statement = statement.where(stage_clause)

    if xdr_goal_status:
        status_norm = str(xdr_goal_status).strip().lower()
        if status_norm in {"goal defined", "goal_defined"}:
            statement = statement.where(ProjectDB.xdr_status == 100)
        elif status_norm in {"in progress", "in_progress"}:
            statement = statement.where(
                or_(ProjectDB.xdr_status.is_(None), ProjectDB.xdr_status != 100)
            )

    sort_norm = (sort or "newest").strip().lower()
    if sort_norm == "oldest":
        statement = statement.order_by(ProjectDB.created_date.asc())
    else:
        statement = statement.order_by(desc(ProjectDB.created_date))

    return statement


def _stage_filter_clause(
    *,
    include_stages: Optional[Sequence[str]] = None,
    exclude_stages: Optional[Sequence[str]] = None,
):
    """Map product stage labels onto xdr/tagxpert/validate status columns."""
    include = {str(s).strip().lower() for s in (include_stages or []) if str(s).strip()}
    exclude = {str(s).strip().lower() for s in (exclude_stages or []) if str(s).strip()}
    if not include and not exclude:
        return None

    def clause_for(stage: str):
        if stage == "design":
            return or_(ProjectDB.xdr_status.is_(None), ProjectDB.xdr_status < 100)
        if stage == "deploy":
            return and_(
                ProjectDB.xdr_status == 100,
                or_(ProjectDB.tagxpert_status.is_(None), ProjectDB.tagxpert_status < 100),
            )
        if stage == "validate":
            return and_(
                ProjectDB.xdr_status == 100,
                ProjectDB.tagxpert_status == 100,
                or_(ProjectDB.validate_status.is_(None), ProjectDB.validate_status < 100),
            )
        if stage == "complete":
            return and_(
                ProjectDB.xdr_status == 100,
                ProjectDB.tagxpert_status == 100,
                ProjectDB.validate_status == 100,
            )
        return None

    if include:
        parts = [clause_for(s) for s in include]
        parts = [p for p in parts if p is not None]
        if not parts:
            return None
        return or_(*parts) if len(parts) > 1 else parts[0]

    # exclude: NOT (excluded stages)
    parts = [clause_for(s) for s in exclude]
    parts = [p for p in parts if p is not None]
    if not parts:
        return None
    excluded = or_(*parts) if len(parts) > 1 else parts[0]
    return ~excluded


def count_projects_matching(db: Session, statement) -> int:
    """Count rows for a project filter statement (ignores ORDER BY)."""
    count_stmt = select(func.count()).select_from(statement.order_by(None).subquery())
    return int(db.exec(count_stmt).one() or 0)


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
    q: Optional[str] = None,
    require_domain_url: bool = False,
    require_analytics_tool: bool = False,
    exclude_stages: Optional[Sequence[str]] = None,
    include_stages: Optional[Sequence[str]] = None,
    xdr_goal_status: Optional[str] = None,
    sort: str = "newest",
    offset: Optional[int] = None,
    limit: Optional[int] = None,
) -> List[ProjectDB]:
    statement = build_project_filter_statement(
        owner=owner,
        project_type=project_type,
        industry=industry,
        platform=platform,
        environment=environment,
        analytics_tool=analytics_tool,
        is_active=is_active,
        q=q,
        require_domain_url=require_domain_url,
        require_analytics_tool=require_analytics_tool,
        exclude_stages=exclude_stages,
        include_stages=include_stages,
        xdr_goal_status=xdr_goal_status,
        sort=sort,
    )
    if offset is not None and offset > 0:
        statement = statement.offset(offset)
    if limit is not None:
        statement = statement.limit(limit)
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
