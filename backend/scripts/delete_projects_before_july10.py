#!/usr/bin/env python3
"""
Soft-delete active projects created before 2026-07-10 on the test DB.

Requires TEST_DB_PASSWORD (or DB_PASSWORD). Optional TEST_DB_* host/user/name.
Usage (from backend/):
  python scripts/delete_projects_before_july10.py          # dry-run
  python scripts/delete_projects_before_july10.py --yes    # apply
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import create_engine, delete, text
from sqlmodel import Session, select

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
from models.base import utc_now

# Test DB — password from TEST_DB_PASSWORD / DB_PASSWORD (never commit secrets)
DB_HOST = os.getenv("TEST_DB_HOST", "10.100.21.234")
DB_PORT = int(os.getenv("TEST_DB_PORT", "3306"))
DB_USER = os.getenv("TEST_DB_USER", "jothi")
DB_PASSWORD = str(os.getenv("TEST_DB_PASSWORD") or os.getenv("DB_PASSWORD") or "").strip()
DB_NAME = os.getenv("TEST_DB_NAME", "acc_xdr")

CUTOFF = datetime(2026, 7, 10)  # exclusive: created_date < July 10 2026

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _purge_deploy_requests(db: Session, project_id: int) -> None:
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


def soft_delete_project(db: Session, project: ProjectDB) -> None:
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
    parser = argparse.ArgumentParser(
        description=f"Soft-delete active projects with created_date < {CUTOFF.date()} on test DB"
    )
    parser.add_argument("--yes", action="store_true", help="Actually delete (default is dry-run)")
    args = parser.parse_args()

    if not DB_PASSWORD:
        raise SystemExit(
            "Missing TEST_DB_PASSWORD (or DB_PASSWORD). Set it in the shell or backend/.env."
        )

    url = (
        f"mysql+pymysql://{quote_plus(DB_USER)}:{quote_plus(DB_PASSWORD)}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )
    engine = create_engine(url, pool_pre_ping=True)

    logger.info("Connecting to %s@%s:%s/%s", DB_USER, DB_HOST, DB_PORT, DB_NAME)
    logger.info("Cutoff: created_date < %s (active projects only)", CUTOFF.isoformat())

    with Session(engine) as db:
        projects = list(
            db.exec(
                select(ProjectDB).where(
                    ProjectDB.is_active == True,  # noqa: E712
                    ProjectDB.created_date < CUTOFF,
                )
            ).all()
        )

        if not projects:
            logger.info("No matching projects to delete.")
        else:
            logger.info("Found %s project(s) to soft-delete:", len(projects))
            for p in projects:
                name = p.project_name or p.title or f"Project {p.id}"
                logger.info(
                    "  id=%s name=%r created_date=%s",
                    p.id,
                    name,
                    p.created_date,
                )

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
