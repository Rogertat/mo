"""Delete ALL audit_schedules rows (active, completed, cancelled, running, etc.)."""

from __future__ import annotations

import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from sqlmodel import Session, select, desc

from db.engine import engine
from models import AnalyticsPresenceAuditDB, AuditScheduleDB

try:
    from core.audit.orchestrator import AuditOrchestrator
except Exception:  # pragma: no cover
    AuditOrchestrator = None  # type: ignore

RUNNING = {
    "RUNNING",
    "IN_PROGRESS",
    "IN PROGRESS",
    "QUEUED",
    "STARTED",
    "PENDING",
}


def _cancel_linked_audits(db: Session, schedules: list[AuditScheduleDB]) -> int:
    cancelled = 0
    if AuditOrchestrator is None:
        return 0
    for schedule in schedules:
        session_id = str(getattr(schedule, "last_audit_session_id", None) or "").strip()
        running = None
        if session_id:
            linked = db.exec(
                select(AnalyticsPresenceAuditDB).where(
                    AnalyticsPresenceAuditDB.audit_session_id == session_id
                )
            ).first()
            if linked and str(linked.overall_status or "").strip().upper() in RUNNING:
                running = linked
        if running is None:
            running = db.exec(
                select(AnalyticsPresenceAuditDB)
                .where(
                    AnalyticsPresenceAuditDB.project_id == schedule.project_id,
                    AnalyticsPresenceAuditDB.overall_status.in_(list(RUNNING)),
                )
                .order_by(desc(AnalyticsPresenceAuditDB.created_date))
                .limit(1)
            ).first()
        if running is None:
            continue
        try:
            AuditOrchestrator.cancel_audit(running.audit_session_id)
        except Exception as exc:
            print(f"cancel_signal_failed session={running.audit_session_id}: {exc}")
        running.overall_status = "CANCELLED"
        running.recommendations = ["Audit cancelled while deleting all schedules"]
        db.add(running)
        cancelled += 1
    return cancelled


def main() -> None:
    with Session(engine) as db:
        rows = list(db.exec(select(AuditScheduleDB)).all())
        print(f"before_count={len(rows)}")
        by_status: dict[str, int] = {}
        for row in rows:
            key = str(row.last_status or "null").strip().lower() or "null"
            by_status[key] = by_status.get(key, 0) + 1
        print(f"by_status={by_status}")

        cancelled_audits = _cancel_linked_audits(db, rows)
        for row in rows:
            db.delete(row)
        db.commit()

        after = list(db.exec(select(AuditScheduleDB)).all())
        print(f"after_count={len(after)}")
        print(f"deleted_total={len(rows)}")
        print(f"cancelled_running_audits={cancelled_audits}")


if __name__ == "__main__":
    main()
