#!/usr/bin/env python3
"""
Soft-delete every active project (same cleanup as DELETE /projects/{id}).

Usage (from backend/):
  python scripts/delete_all_projects.py          # dry-run
  python scripts/delete_all_projects.py --yes    # apply
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import delete, text
from sqlmodel import select

from database import DatabaseSessionManager
from models import (
    AnalyticsPresenceAuditDB,
    AnalyticsPresenceScenarioDB,
    AuditDB,
    AuditLogDB,
    AuditScheduleDB,
    AuditSessionLogDB,
    AutotagConfigureDB,
    AutotagDB,
    KpiStructuredDetailsDB,
    ProjectCompleteDetailsDB,
    ProjectDB,
)
from models.analytics_presence import AuditPageCollectionDB
from models.base import utc_now

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _purge_deploy_requests(db, project_id: int) -> None:
    db.execute(
        text(
            """
            DELETE dr FROM deploy_requests dr
            INNER JOIN autotag_configure ac ON dr.config_id = ac.id
            WHERE ac.project_id = :project_id
            """
        ),
        {"project_id": project_id},
    )
    db.execute(
        text("DELETE FROM deploy_requests WHERE project_id = :project_id"),
        {"project_id": project_id},
    )
    db.flush()


def soft_delete_project(db, project: ProjectDB) -> None:
    project_id = project.id
    assert project_id is not None

    db.exec(delete(KpiStructuredDetailsDB).where(KpiStructuredDetailsDB.project_id == project_id))
    _purge_deploy_requests(db, project_id)
    db.exec(delete(AutotagConfigureDB).where(AutotagConfigureDB.project_id == project_id))
    db.exec(delete(AuditDB).where(AuditDB.project_id == project_id))
    db.exec(delete(AuditLogDB).where(AuditLogDB.project_id == project_id))
    db.exec(delete(AuditSessionLogDB).where(AuditSessionLogDB.project_id == project_id))

    audit_ids = db.exec(
        select(AnalyticsPresenceAuditDB.id).where(AnalyticsPresenceAuditDB.project_id == project_id)
    ).all()
    if audit_ids:
        db.exec(
            delete(AuditPageCollectionDB).where(
                AuditPageCollectionDB.audit_id.in_(audit_ids)
            )
        )
        db.exec(
            delete(AnalyticsPresenceScenarioDB).where(
                AnalyticsPresenceScenarioDB.audit_id.in_(audit_ids)
            )
        )
    db.exec(delete(AnalyticsPresenceAuditDB).where(AnalyticsPresenceAuditDB.project_id == project_id))

    project.is_active = False

    for details in db.exec(
        select(ProjectCompleteDetailsDB).where(ProjectCompleteDetailsDB.project_id == project_id)
    ).all():
        details.is_active = False
        details.updated_date = utc_now()
        db.add(details)

    for autotag in db.exec(select(AutotagDB).where(AutotagDB.project_id == project_id)).all():
        autotag.is_active = False
        autotag.updated_at = utc_now()
        db.add(autotag)

    for schedule in db.exec(
        select(AuditScheduleDB).where(AuditScheduleDB.project_id == project_id)
    ).all():
        schedule.is_active = False
        schedule.last_status = "project_deleted"
        schedule.updated_date = utc_now()
        db.add(schedule)

    db.add(project)


def main() -> int:
    parser = argparse.ArgumentParser(description="Soft-delete all active projects")
    parser.add_argument("--yes", action="store_true", help="Actually delete (default is dry-run)")
    parser.add_argument(
        "--include-inactive",
        action="store_true",
        help="Also re-process projects already marked inactive",
    )
    args = parser.parse_args()

    with DatabaseSessionManager() as db:
        stmt = select(ProjectDB)
        if not args.include_inactive:
            stmt = stmt.where(ProjectDB.is_active == True)  # noqa: E712
        projects = list(db.exec(stmt).all())

        if not projects:
            logger.info("No projects to delete.")
        else:
            logger.info("Found %s project(s):", len(projects))
            for p in projects:
                name = p.project_name or p.title or f"Project {p.id}"
                logger.info("  id=%s name=%r active=%s", p.id, name, p.is_active)

            if not args.yes:
                logger.info("Dry-run only. Re-run with --yes to apply.")
            else:
                for p in projects:
                    soft_delete_project(db, p)
                    logger.info("Soft-deleted project_id=%s", p.id)

                db.commit()
                logger.info("Done. Soft-deleted %s project(s).", len(projects))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
