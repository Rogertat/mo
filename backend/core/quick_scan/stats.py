"""Duration statistics from quick_scan_sessions (p50/p95 reporting)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlmodel import Session

from database import engine

logger = logging.getLogger(__name__)


def _percentile(sorted_values: List[float], pct: float) -> Optional[float]:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)
    rank = (len(sorted_values) - 1) * pct
    low = int(rank)
    high = min(low + 1, len(sorted_values) - 1)
    weight = rank - low
    value = sorted_values[low] * (1 - weight) + sorted_values[high] * weight
    return round(value, 2)


def get_duration_stats(hours: int = 24, slow_threshold_s: float = 20.0) -> Dict[str, Any]:
    """
    Aggregate scan_duration_seconds for completed scans in the last N hours.
    Falls back to JSON_EXTRACT when the denormalized column is absent.
    """
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=hours)

    with Session(engine) as session:
        has_column = _has_duration_column(session)
        if has_column:
            rows = session.execute(
                text(
                    """
                    SELECT scan_duration_seconds
                    FROM quick_scan_sessions
                    WHERE status = 'COMPLETED'
                      AND scan_duration_seconds IS NOT NULL
                      AND completed_time >= :cutoff
                    ORDER BY scan_duration_seconds ASC
                    """
                ),
                {"cutoff": cutoff},
            ).fetchall()
            durations = [float(r[0]) for r in rows if r[0] is not None]
        else:
            rows = session.execute(
                text(
                    """
                    SELECT results_json
                    FROM quick_scan_sessions
                    WHERE status = 'COMPLETED'
                      AND results_json IS NOT NULL
                      AND completed_time >= :cutoff
                    """
                ),
                {"cutoff": cutoff},
            ).fetchall()
            durations = []
            for row in rows:
                raw = row[0]
                if isinstance(raw, dict):
                    val = raw.get("scan_duration_seconds")
                else:
                    continue
                if val is not None:
                    durations.append(float(val))
            durations.sort()

        slow_rows = []
        if has_column:
            slow_rows = session.execute(
                text(
                    """
                    SELECT scan_session_id, project_id, url, scan_duration_seconds, completed_time
                    FROM quick_scan_sessions
                    WHERE status = 'COMPLETED'
                      AND scan_duration_seconds > :threshold
                      AND completed_time >= :cutoff
                    ORDER BY completed_time DESC
                    LIMIT 20
                    """
                ),
                {"cutoff": cutoff, "threshold": slow_threshold_s},
            ).mappings().all()

    count = len(durations)
    avg = round(sum(durations) / count, 2) if count else None

    return {
        "window_hours": hours,
        "sample_count": count,
        "avg_seconds": avg,
        "p50_seconds": _percentile(durations, 0.50),
        "p95_seconds": _percentile(durations, 0.95),
        "min_seconds": round(durations[0], 2) if durations else None,
        "max_seconds": round(durations[-1], 2) if durations else None,
        "slow_scans": [
            {
                "scan_session_id": r.get("scan_session_id"),
                "project_id": r.get("project_id"),
                "url": r.get("url"),
                "scan_duration_seconds": r.get("scan_duration_seconds"),
                "completed_time": r.get("completed_time").isoformat()
                if r.get("completed_time")
                else None,
            }
            for r in slow_rows
        ],
        "uses_duration_column": has_column,
    }


def _has_duration_column(session: Session) -> bool:
    try:
        from sqlalchemy import inspect as sa_inspect

        connection = session.connection()
        columns = {
            col.get("name")
            for col in sa_inspect(connection).get_columns("quick_scan_sessions")
        }
        return "scan_duration_seconds" in columns
    except Exception as exc:
        logger.debug("Could not inspect quick_scan_sessions columns: %s", exc)
        return False
