"""Dashboard aggregate query helpers (SQLModel ORM — no raw SQL)."""

from __future__ import annotations

from typing import Dict, Optional

from sqlalchemy import func
from sqlmodel import Session, select

from models import AutotagConfigureDB, ProjectCompleteDetailsDB, ProjectDB


def _scalar_int(db: Session, statement) -> int:
    return int(db.exec(statement).one() or 0)


def _apply_owner_filter(statement, owner: Optional[str]):
    if owner:
        return statement.where(ProjectDB.owner == owner)
    return statement


def count_active_projects(db: Session, *, owner: Optional[str] = None) -> int:
    statement = (
        select(func.count())
        .select_from(ProjectDB)
        .where(ProjectDB.is_active == True)  # noqa: E712
    )
    return _scalar_int(db, _apply_owner_filter(statement, owner))


def count_goals_completed_projects(db: Session, *, owner: Optional[str] = None) -> int:
    statement = (
        select(func.count())
        .select_from(ProjectDB)
        .where(
            ProjectDB.is_active == True,  # noqa: E712
            ProjectDB.xdr_status == 100,
        )
    )
    return _scalar_int(db, _apply_owner_filter(statement, owner))


def count_active_websites(db: Session, *, owner: Optional[str] = None) -> int:
    statement = (
        select(func.count())
        .select_from(ProjectDB)
        .where(
            ProjectDB.project_domain_url.isnot(None),
            ProjectDB.project_domain_url != "",
            ProjectDB.is_active == True,  # noqa: E712
        )
    )
    return _scalar_int(db, _apply_owner_filter(statement, owner))


def get_dashboard_counts(db: Session, *, owner: Optional[str] = None) -> Dict[str, int]:
    return {
        "total_websites": count_active_websites(db, owner=owner),
        "total_projects": count_active_projects(db, owner=owner),
        "total_goals": count_goals_completed_projects(db, owner=owner),
    }


def count_completed_deploy_configurations(
    db: Session, *, owner: Optional[str] = None
) -> int:
    statement = (
        select(func.count(func.distinct(AutotagConfigureDB.project_id)))
        .select_from(AutotagConfigureDB)
        .join(
            ProjectCompleteDetailsDB,
            AutotagConfigureDB.project_id == ProjectCompleteDetailsDB.project_id,
        )
        .join(ProjectDB, AutotagConfigureDB.project_id == ProjectDB.id)
        .where(
            ProjectCompleteDetailsDB.is_active == True,  # noqa: E712
            ProjectDB.is_active == True,  # noqa: E712
            AutotagConfigureDB.auto_tag_status == "completed",
        )
    )
    return _scalar_int(db, _apply_owner_filter(statement, owner))


def count_auto_tags_initiated(db: Session, *, owner: Optional[str] = None) -> int:
    statement = (
        select(func.count())
        .select_from(ProjectDB)
        .where(
            ProjectDB.is_active == True,  # noqa: E712
            ProjectDB.xdr_status == 100,
        )
    )
    return _scalar_int(db, _apply_owner_filter(statement, owner))


def count_successful_integrations(db: Session, *, owner: Optional[str] = None) -> int:
    statement = (
        select(func.count())
        .select_from(ProjectDB)
        .where(
            ProjectDB.is_active == True,  # noqa: E712
            ProjectDB.xdr_status == 100,
            ProjectDB.tagxpert_status == 100,
        )
    )
    return _scalar_int(db, _apply_owner_filter(statement, owner))


def count_integration_errors(db: Session, *, owner: Optional[str] = None) -> int:
    statement = (
        select(func.count(func.distinct(AutotagConfigureDB.project_id)))
        .select_from(AutotagConfigureDB)
        .join(
            ProjectCompleteDetailsDB,
            AutotagConfigureDB.project_id == ProjectCompleteDetailsDB.project_id,
        )
        .join(ProjectDB, AutotagConfigureDB.project_id == ProjectDB.id)
        .where(
            ProjectCompleteDetailsDB.is_active == True,  # noqa: E712
            ProjectDB.is_active == True,  # noqa: E712
            AutotagConfigureDB.auto_tag_status == "failed",
        )
    )
    return _scalar_int(db, _apply_owner_filter(statement, owner))


def get_autotag_statistics(db: Session, *, owner: Optional[str] = None) -> Dict[str, int]:
    return {
        "auto_tags_initiated": count_auto_tags_initiated(db, owner=owner),
        "successful_integrations": count_successful_integrations(db, owner=owner),
        "integration_errors": count_integration_errors(db, owner=owner),
    }


def count_validation_initiated(db: Session, *, owner: Optional[str] = None) -> int:
    statement = (
        select(func.count())
        .select_from(ProjectDB)
        .where(
            ProjectDB.is_active == True,  # noqa: E712
            ProjectDB.xdr_status == 100,
            ProjectDB.tagxpert_status == 100,
        )
    )
    return _scalar_int(db, _apply_owner_filter(statement, owner))


def count_validated_projects(db: Session, *, owner: Optional[str] = None) -> int:
    statement = (
        select(func.count())
        .select_from(ProjectDB)
        .where(
            ProjectDB.is_active == True,  # noqa: E712
            ProjectDB.validate_status == 100,
        )
    )
    return _scalar_int(db, _apply_owner_filter(statement, owner))


def get_xrapper_validated_counts(
    db: Session, *, owner: Optional[str] = None
) -> Dict[str, int]:
    return {
        "validation_initiated_count": count_validation_initiated(db, owner=owner),
        "validated_projects_count": count_validated_projects(db, owner=owner),
    }
