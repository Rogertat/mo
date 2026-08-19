"""Soft-deactivate all active audit schedules.

Usage (from backend/):
  venv1\\Scripts\\python.exe -m scripts.deactivate_all_audit_schedules
"""

from __future__ import annotations

import sys


def main() -> int:
    from sqlmodel import Session, select

    from controllers.base_controller import _soft_deactivate_audit_schedule
    from db.engine import engine
    from models import AuditScheduleDB, UserDB

    with Session(engine) as session:
        actor = session.exec(select(UserDB).where(UserDB.role == "admin").limit(1)).first()
        if actor is None:
            actor = session.exec(select(UserDB).limit(1)).first()
        if actor is None:
            print("ERROR: no user found to attribute schedule deactivation")
            return 1

        schedules = list(
            session.exec(
                select(AuditScheduleDB).where(AuditScheduleDB.is_active == True)  # noqa: E712
            ).all()
        )
        if not schedules:
            print("No active schedules to deactivate")
            return 0

        deactivated = 0
        for schedule in schedules:
            if not schedule.is_active:
                continue
            _soft_deactivate_audit_schedule(session, schedule, current_user=actor)
            deactivated += 1

        print(f"Deactivated {deactivated} schedule(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
