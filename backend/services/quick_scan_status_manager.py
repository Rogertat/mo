#!/usr/bin/env python3
"""
Quick Scan Status Manager
DB-backed storage for quick scan progress/results.
"""
import json
import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from sqlmodel import Session
from sqlalchemy import text

from database import engine

logger = logging.getLogger(__name__)


class QuickScanStatusManager:
    """Thread-safe manager backed by MySQL table `quick_scan_sessions`."""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    @staticmethod
    def _now_utc_naive() -> datetime:
        # MySQL DATETIME columns generally store timezone-naive UTC timestamps.
        return datetime.now(timezone.utc).replace(tzinfo=None)

    def create_scan_session(self, project_id: int, url: str) -> str:
        """Create a new scan session and return session ID."""
        scan_session_id = f"scan_{uuid.uuid4()}"
        now = self._now_utc_naive()

        with Session(engine) as session:
            session.execute(
                text(
                    """
                    INSERT INTO quick_scan_sessions (
                        scan_session_id, project_id, url, status,
                        progress_percentage, current_phase, current_activity,
                        error, results_json, start_time, completed_time, last_update
                    ) VALUES (
                        :scan_session_id, :project_id, :url, :status,
                        :progress_percentage, :current_phase, :current_activity,
                        :error, :results_json, :start_time, :completed_time, :last_update
                    )
                    """
                ),
                {
                    "scan_session_id": scan_session_id,
                    "project_id": int(project_id),
                    "url": url,
                    "status": "RUNNING",
                    "progress_percentage": 0,
                    "current_phase": "initializing",
                    "current_activity": "Initializing browser...",
                    "error": None,
                    "results_json": None,
                    "start_time": now,
                    "completed_time": None,
                    "last_update": now,
                },
            )
            session.commit()

        return scan_session_id

    def update_progress(
        self,
        scan_session_id: str,
        progress_percentage: int,
        current_phase: str,
        current_activity: str,
    ):
        """Update scan progress."""
        with Session(engine) as session:
            session.execute(
                text(
                    """
                    UPDATE quick_scan_sessions
                    SET progress_percentage = :progress_percentage,
                        current_phase = :current_phase,
                        current_activity = :current_activity,
                        last_update = :last_update
                    WHERE scan_session_id = :scan_session_id
                    """
                ),
                {
                    "scan_session_id": scan_session_id,
                    "progress_percentage": max(0, min(100, int(progress_percentage))),
                    "current_phase": current_phase,
                    "current_activity": current_activity,
                    "last_update": self._now_utc_naive(),
                },
            )
            session.commit()

    def complete_scan(self, scan_session_id: str, results: Dict):
        """Mark scan as completed and store results."""
        now = self._now_utc_naive()
        with Session(engine) as session:
            session.execute(
                text(
                    """
                    UPDATE quick_scan_sessions
                    SET status = :status,
                        progress_percentage = :progress_percentage,
                        current_phase = :current_phase,
                        current_activity = :current_activity,
                        completed_time = :completed_time,
                        last_update = :last_update,
                        results_json = CAST(:results_json AS JSON)
                    WHERE scan_session_id = :scan_session_id
                    """
                ),
                {
                    "scan_session_id": scan_session_id,
                    "status": "COMPLETED",
                    "progress_percentage": 100,
                    "current_phase": "completed",
                    "current_activity": "Scan complete",
                    "completed_time": now,
                    "last_update": now,
                    "results_json": json.dumps(results or {}),
                },
            )
            session.commit()

    def fail_scan(self, scan_session_id: str, error: str):
        """Mark scan as failed."""
        now = self._now_utc_naive()
        with Session(engine) as session:
            session.execute(
                text(
                    """
                    UPDATE quick_scan_sessions
                    SET status = :status,
                        error = :error,
                        completed_time = :completed_time,
                        last_update = :last_update
                    WHERE scan_session_id = :scan_session_id
                    """
                ),
                {
                    "scan_session_id": scan_session_id,
                    "status": "FAILED",
                    "error": error,
                    "completed_time": now,
                    "last_update": now,
                },
            )
            session.commit()

    def get_status(self, scan_session_id: str) -> Optional[Dict]:
        """Get current scan status."""
        with Session(engine) as session:
            row = session.execute(
                text(
                    """
                    SELECT
                        scan_session_id, project_id, url, status,
                        progress_percentage, current_phase, current_activity,
                        start_time, completed_time, last_update, error
                    FROM quick_scan_sessions
                    WHERE scan_session_id = :scan_session_id
                    LIMIT 1
                    """
                ),
                {"scan_session_id": scan_session_id},
            ).mappings().first()

        if not row:
            return None

        return {
            "scan_session_id": row.get("scan_session_id"),
            "project_id": row.get("project_id"),
            "url": row.get("url"),
            "status": row.get("status"),
            "progress_percentage": row.get("progress_percentage"),
            "current_phase": row.get("current_phase"),
            "current_activity": row.get("current_activity"),
            "start_time": row.get("start_time").isoformat() if row.get("start_time") else None,
            "completed_time": row.get("completed_time").isoformat() if row.get("completed_time") else None,
            "last_update": row.get("last_update").isoformat() if row.get("last_update") else None,
            "error": row.get("error"),
        }

    def get_results(self, scan_session_id: str) -> Optional[Dict]:
        """Get scan results."""
        with Session(engine) as session:
            row = session.execute(
                text(
                    """
                    SELECT results_json
                    FROM quick_scan_sessions
                    WHERE scan_session_id = :scan_session_id
                    LIMIT 1
                    """
                ),
                {"scan_session_id": scan_session_id},
            ).mappings().first()

        if not row:
            return None

        raw = row.get("results_json")
        if raw is None:
            return None

        if isinstance(raw, dict):
            return raw
        if isinstance(raw, (bytes, bytearray)):
            raw = raw.decode("utf-8", errors="ignore")
        if isinstance(raw, str):
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                logger.warning("Invalid JSON in quick_scan_sessions.results_json for %s", scan_session_id)
                return None

        return None

    def cleanup_old_sessions(self, max_age_hours: int = 24):
        """Clean up old scan sessions."""
        cutoff = self._now_utc_naive() - timedelta(hours=max_age_hours)
        with Session(engine) as session:
            session.execute(
                text(
                    """
                    DELETE FROM quick_scan_sessions
                    WHERE last_update < :cutoff
                    """
                ),
                {"cutoff": cutoff},
            )
            session.commit()


# Global instance
scan_status_manager = QuickScanStatusManager()

