"""DB-backed session progress for quick scan."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

from sqlalchemy import text
from sqlmodel import Session

from database import engine

logger = logging.getLogger(__name__)


class QuickScanStatusManager:
    """Thread-safe manager backed by MySQL table `quick_scan_sessions`."""

    _instance = None
    _lock = threading.Lock()
    _duration_column: Optional[bool] = None
    # In-memory cancel flags so the Playwright worker stops quickly without
    # waiting for the next DB read (mirrors AuditOrchestrator.cancel_audit).
    _cancellation_flags: Dict[str, bool] = {}

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def _has_duration_column(self) -> bool:
        if self._duration_column is not None:
            return self._duration_column
        try:
            from sqlalchemy import inspect as sa_inspect

            with Session(engine) as session:
                connection = session.connection()
                columns = {
                    col.get("name")
                    for col in sa_inspect(connection).get_columns("quick_scan_sessions")
                }
                self._duration_column = "scan_duration_seconds" in columns
        except Exception:
            self._duration_column = False
        return self._duration_column

    @staticmethod
    def _now_utc_naive() -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None)

    def create_scan_session(self, project_id: int, url: str) -> str:
        """Create a new scan session and return session ID."""
        scan_session_id = f"scan_{uuid.uuid4()}"
        now = self._now_utc_naive()

        with Session(engine) as session:
            if self._has_duration_column():
                session.execute(
                    text(
                        """
                        INSERT INTO quick_scan_sessions (
                            scan_session_id, project_id, url, status,
                            progress_percentage, current_phase, current_activity,
                            error, results_json, scan_duration_seconds,
                            start_time, completed_time, last_update
                        ) VALUES (
                            :scan_session_id, :project_id, :url, :status,
                            :progress_percentage, :current_phase, :current_activity,
                            :error, :results_json, :scan_duration_seconds,
                            :start_time, :completed_time, :last_update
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
                        "scan_duration_seconds": None,
                        "start_time": now,
                        "completed_time": None,
                        "last_update": now,
                    },
                )
            else:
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

    def cancel_scan(self, scan_session_id: str) -> Dict[str, str]:
        """Request cancellation of a running scan.

        Returns ``{status, message}``:
        - ``cancelled`` when a running scan was marked CANCELLED
        - ``already_completed`` when the scan already finished
        - ``not_found`` when the session id is unknown
        """
        self._cancellation_flags[scan_session_id] = True
        now = self._now_utc_naive()
        with Session(engine) as session:
            row = session.execute(
                text(
                    """
                    SELECT status FROM quick_scan_sessions
                    WHERE scan_session_id = :scan_session_id
                    LIMIT 1
                    """
                ),
                {"scan_session_id": scan_session_id},
            ).mappings().first()
            if not row:
                return {"status": "not_found", "message": "Scan session not found"}
            current = str(row.get("status") or "").upper()
            if current in ("COMPLETED", "FAILED", "CANCELLED"):
                return {
                    "status": "already_completed",
                    "message": f"Scan is already {current.lower()}",
                }
            session.execute(
                text(
                    """
                    UPDATE quick_scan_sessions
                    SET status = :status,
                        current_phase = :current_phase,
                        current_activity = :current_activity,
                        error = :error,
                        completed_time = :completed_time,
                        last_update = :last_update
                    WHERE scan_session_id = :scan_session_id
                    """
                ),
                {
                    "scan_session_id": scan_session_id,
                    "status": "CANCELLED",
                    "current_phase": "cancelled",
                    "current_activity": "Scan cancelled by user",
                    "error": "Scan cancelled by user",
                    "completed_time": now,
                    "last_update": now,
                },
            )
            session.commit()
        logger.info("Quick scan cancelled: %s", scan_session_id)
        return {"status": "cancelled", "message": "Scan cancelled successfully"}

    def cancel_running_scans_for_project(self, project_id: int) -> list[str]:
        """Cancel every RUNNING quick scan for a project; returns cancelled session ids."""
        now = self._now_utc_naive()
        cancelled_ids: list[str] = []
        with Session(engine) as session:
            rows = session.execute(
                text(
                    """
                    SELECT scan_session_id FROM quick_scan_sessions
                    WHERE project_id = :project_id
                      AND status = 'RUNNING'
                    """
                ),
                {"project_id": int(project_id)},
            ).mappings().all()
            session_ids = [
                str(r.get("scan_session_id") or "").strip()
                for r in rows
                if r.get("scan_session_id")
            ]
            for sid in session_ids:
                self._cancellation_flags[sid] = True
                session.execute(
                    text(
                        """
                        UPDATE quick_scan_sessions
                        SET status = :status,
                            current_phase = :current_phase,
                            current_activity = :current_activity,
                            error = :error,
                            completed_time = :completed_time,
                            last_update = :last_update
                        WHERE scan_session_id = :scan_session_id
                          AND status = 'RUNNING'
                        """
                    ),
                    {
                        "scan_session_id": sid,
                        "status": "CANCELLED",
                        "current_phase": "cancelled",
                        "current_activity": "Scan cancelled because the project was deleted",
                        "error": "Scan cancelled because the project was deleted",
                        "completed_time": now,
                        "last_update": now,
                    },
                )
                cancelled_ids.append(sid)
            if cancelled_ids:
                session.commit()
        return cancelled_ids

    def is_scan_cancelled(self, scan_session_id: Optional[str]) -> bool:
        """True when the user (or delete path) requested cancel for this session."""
        if not scan_session_id:
            return False
        if self._cancellation_flags.get(scan_session_id):
            return True
        status = self.get_status(scan_session_id)
        if status and str(status.get("status") or "").upper() == "CANCELLED":
            self._cancellation_flags[scan_session_id] = True
            return True
        return False

    def clear_cancellation(self, scan_session_id: str) -> None:
        """Drop the in-memory cancel flag after the worker exits."""
        self._cancellation_flags.pop(scan_session_id, None)

    def update_progress(
        self,
        scan_session_id: str,
        progress_percentage: int,
        current_phase: str,
        current_activity: str,
    ) -> None:
        """Update scan progress (no-op once CANCELLED)."""
        if self.is_scan_cancelled(scan_session_id):
            return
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
                      AND status = 'RUNNING'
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

    def complete_scan(self, scan_session_id: str, results: Dict) -> None:
        """Mark scan as completed and store results (skipped if CANCELLED)."""
        if self.is_scan_cancelled(scan_session_id):
            logger.info(
                "Skipping complete_scan for cancelled session %s", scan_session_id
            )
            return
        now = self._now_utc_naive()
        duration = (results or {}).get("scan_duration_seconds")
        with Session(engine) as session:
            if self._has_duration_column():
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
                            results_json = CAST(:results_json AS JSON),
                            scan_duration_seconds = :scan_duration_seconds
                        WHERE scan_session_id = :scan_session_id
                          AND status = 'RUNNING'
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
                        "scan_duration_seconds": duration,
                    },
                )
            else:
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
                          AND status = 'RUNNING'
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

    def fail_scan(
        self,
        scan_session_id: str,
        error: str,
        results: Optional[Dict] = None,
    ) -> None:
        """Mark scan as failed; persist partial duration when available."""
        if self.is_scan_cancelled(scan_session_id):
            return
        now = self._now_utc_naive()
        duration = (results or {}).get("scan_duration_seconds")
        with Session(engine) as session:
            params: Dict = {
                "scan_session_id": scan_session_id,
                "status": "FAILED",
                "error": error,
                "completed_time": now,
                "last_update": now,
            }
            if self._has_duration_column():
                params["scan_duration_seconds"] = duration
            if results:
                params["results_json"] = json.dumps(results)
                duration_clause = (
                    ", scan_duration_seconds = :scan_duration_seconds"
                    if self._has_duration_column()
                    else ""
                )
                session.execute(
                    text(
                        f"""
                        UPDATE quick_scan_sessions
                        SET status = :status,
                            error = :error,
                            completed_time = :completed_time,
                            last_update = :last_update,
                            results_json = CAST(:results_json AS JSON)
                            {duration_clause}
                        WHERE scan_session_id = :scan_session_id
                          AND status = 'RUNNING'
                        """
                    ),
                    params,
                )
            else:
                duration_clause = (
                    ", scan_duration_seconds = :scan_duration_seconds"
                    if self._has_duration_column()
                    else ""
                )
                if self._has_duration_column():
                    params["scan_duration_seconds"] = duration
                session.execute(
                    text(
                        f"""
                        UPDATE quick_scan_sessions
                        SET status = :status,
                            error = :error,
                            completed_time = :completed_time,
                            last_update = :last_update
                            {duration_clause}
                        WHERE scan_session_id = :scan_session_id
                          AND status = 'RUNNING'
                        """
                    ),
                    params,
                )
            session.commit()

    def get_status(self, scan_session_id: str) -> Optional[Dict]:
        """Get current scan status."""
        with Session(engine) as session:
            duration_col = (
                ", scan_duration_seconds"
                if self._has_duration_column()
                else ""
            )
            row = session.execute(
                text(
                    f"""
                    SELECT
                        scan_session_id, project_id, url, status,
                        progress_percentage, current_phase, current_activity,
                        start_time, completed_time, last_update, error
                        {duration_col}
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
            "scan_duration_seconds": row.get("scan_duration_seconds"),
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
                logger.warning(
                    "Invalid JSON in quick_scan_sessions.results_json for %s",
                    scan_session_id,
                )
                return None

        return None

    def cleanup_old_sessions(self, max_age_hours: int = 24) -> None:
        """Clean up old scan sessions by last_update."""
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


scan_status_manager = QuickScanStatusManager()
