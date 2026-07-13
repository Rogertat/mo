"""One-off: backfill missing event_trigger_type on project 367 Define Goals."""

from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy.orm.attributes import flag_modified
from sqlmodel import select

from database import DatabaseSessionManager
from models import ProjectCompleteDetailsDB
from core.platform.launch.trigger_types import normalize_goals_missing_event_trigger_types


def main() -> int:
    project_id = 367
    with DatabaseSessionManager() as db:
        rows = db.exec(
            select(ProjectCompleteDetailsDB).where(
                ProjectCompleteDetailsDB.project_id == project_id,
            )
        ).all()
        if not rows:
            print(f"No complete-details for project {project_id}")
            return 1

        total_fixed = 0
        for row in rows:
            if not isinstance(row.project_data, dict):
                continue
            goals = row.project_data.get("goals")
            if not isinstance(goals, list):
                continue
            fixed = normalize_goals_missing_event_trigger_types(goals)
            if fixed <= 0:
                continue
            row.project_data = deepcopy({**row.project_data, "goals": goals})
            flag_modified(row, "project_data")
            db.add(row)
            total_fixed += fixed

        if total_fixed <= 0:
            print("No missing event_trigger_type values to fix")
            return 0

        db.commit()
        print(f"Fixed {total_fixed} event_trigger_type value(s) across project {project_id} rows")
        return 0


if __name__ == "__main__":
    sys.exit(main())
