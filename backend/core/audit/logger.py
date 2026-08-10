#!/usr/bin/env python3
"""
Audit Logger Service
Provides structured logging for audit operations
"""

import logging
import json
import uuid
import threading
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional
from pathlib import Path

from core.audit.step_tracker import (
    AuditStepTracker,
    STATUS_FAILURE,
    STATUS_SKIPPED,
    STATUS_SUCCESS,
)

class AuditLogger:
    """Structured logger for audit operations"""
    
    def __init__(
        self,
        audit_session_id: str = None,
        project_id: int = None,
        task_id: str = None,
        audit_type: str = None,
    ):
        self.audit_session_id = audit_session_id or str(uuid.uuid4())
        self.project_id = project_id
        self.task_id = task_id
        self.audit_type = str(audit_type or "launch").strip().lower() or "launch"
        self.logs: List[Dict[str, Any]] = []
        self.start_time = datetime.now(timezone.utc)
        self.current_url = None
        self._step_trackers: Dict[str, AuditStepTracker] = {}
        self._step_tracker_lock = threading.Lock()
        self.log_file_path: Optional[Path] = None
        
        # Setup file logging
        self.setup_file_logging()

    def _tracker_key(self, url: Optional[str]) -> str:
        return (url or "").strip()

    def step_tracker_for(self, url: Optional[str] = None) -> AuditStepTracker:
        """Return the step tracker isolated to a single URL (safe for parallel audits)."""
        resolved_url = url if url is not None else self.current_url
        key = self._tracker_key(resolved_url)
        with self._step_tracker_lock:
            tracker = self._step_trackers.get(key)
            if tracker is None:
                tracker = AuditStepTracker()
                if resolved_url:
                    tracker.set_url(resolved_url)
                self._step_trackers[key] = tracker
            return tracker

    @property
    def step_tracker(self) -> AuditStepTracker:
        """Step tracker for the active URL (creates an empty tracker when unset)."""
        return self.step_tracker_for(self.current_url)

    def _resolve_log_url(
        self,
        url: Optional[str],
        data: Optional[Dict[str, Any]],
    ) -> Optional[str]:
        if url:
            return url
        if isinstance(data, dict):
            data_url = data.get("url")
            if isinstance(data_url, str) and data_url.strip():
                return data_url.strip()
        return self.current_url
    
    def _sanitize_message_for_db(self, message: Any, *, max_len: int = 1000) -> str:
        """
        Ensure the DB column constraints are respected.
        AuditSessionLogDB.message is limited (see models.py max_length=1000).
        """
        try:
            msg = "" if message is None else str(message)
            if len(msg) <= max_len:
                return msg
            # Keep a small suffix so it's obvious we truncated.
            return msg[: max_len - 3] + "..."
        except Exception:
            return "Unserializable log message"

    def _trim_data_for_db(self, value: Any, *, depth: int = 4, max_str_len: int = 300, max_list_items: int = 50) -> Any:
        """
        Trim oversized structured payloads so JSON inserts don't fail silently.
        This is defensive because we log network/crawler details that can get large.
        """
        if depth <= 0:
            try:
                return str(value)[:max_str_len]
            except Exception:
                return "<value-truncated>"

        if value is None:
            return None

        if isinstance(value, (str, bytes)):
            s = value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value
            return s[:max_str_len]

        if isinstance(value, (int, float, bool)):
            return value

        if isinstance(value, dict):
            out: Dict[str, Any] = {}
            # Cap number of keys to prevent pathological payloads.
            keys = list(value.keys())
            for k in keys[:200]:
                try:
                    out[str(k)] = self._trim_data_for_db(value[k], depth=depth - 1, max_str_len=max_str_len, max_list_items=max_list_items)
                except Exception:
                    out[str(k)] = "<value-trim-failed>"
            return out

        if isinstance(value, (list, tuple, set)):
            seq = list(value)
            trimmed = []
            for item in seq[:max_list_items]:
                try:
                    trimmed.append(self._trim_data_for_db(item, depth=depth - 1, max_str_len=max_str_len, max_list_items=max_list_items))
                except Exception:
                    trimmed.append("<item-trim-failed>")
            # If we truncated, keep a breadcrumb.
            if len(seq) > max_list_items:
                trimmed.append(f"<truncated {len(seq) - max_list_items} item(s)>")
            return trimmed

        # Fallback: make it string and trim
        try:
            return str(value)[:max_str_len]
        except Exception:
            return "<value-trim-failed>"

    def setup_file_logging(self):
        """Setup file logging under logs/main/<adobe|gtm|aep>_crawl/ by audit_type.

        Crawl ``.txt`` files are created only when both ``ENABLE_LOGS`` and
        ``INTERACTION_LOG`` are truthy (same gate as interaction-detection run
        logs). Console handler is always attached so INFO still appears when
        application logging is on.
        """
        from monitoring.logging_config import (
            SafeUnicodeStreamHandler,
            get_crawl_logs_dir,
            is_detail_file_logging_enabled,
        )

        self.logger = logging.getLogger(f"audit_{self.audit_session_id}")
        self.logger.setLevel(logging.INFO)
        self.logger.handlers.clear()
        self.logger.propagate = False

        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        console_handler = SafeUnicodeStreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)

        if not is_detail_file_logging_enabled():
            self.log_file_path = None
            return

        logs_dir = get_crawl_logs_dir(self.audit_type)
        date_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = logs_dir / f"audit_{date_str}_{self.audit_session_id}.txt"
        self.log_file_path = log_file

        # File handler (UTF-8 preserves page labels with symbols/emoji)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(formatter)
        self.logger.addHandler(file_handler)
    
    def log(
        self,
        level: str,
        message: str,
        data: Dict[str, Any] = None,
        *,
        url: Optional[str] = None,
    ):
        """Log a message with structured data"""
        effective_url = self._resolve_log_url(url, data)
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "audit_session_id": self.audit_session_id,
            "level": level.upper(),
            "message": message,
            "data": data or {},
            "url": effective_url,
        }
        
        self.logs.append(log_entry)

        # Mirror pipeline stage events into the per-run crawl log
        # (logs/main/<adobe|gtm|aep>_crawl/) so a run can be reviewed at a glance.
        self._mirror_to_interaction_detection_log(data)

        # Log to file
        log_message = f"{message}"
        if data:
            log_message += f" | Data: {json.dumps(data)}"
        
        if level.upper() == "INFO":
            self.logger.info(log_message)
        elif level.upper() == "WARNING":
            self.logger.warning(log_message)
        elif level.upper() == "ERROR":
            self.logger.error(log_message)
        elif level.upper() == "SUCCESS":
            self.logger.info(f"SUCCESS: {log_message}")
        else:
            self.logger.info(log_message)
        
        try:
            # Celery integration removed - this block is now a no-op
            pass
        except Exception:
            pass
        
        # Log to database for real-time access
        self.log_to_database(level, message, data, url=effective_url)
    
    def _mirror_to_interaction_detection_log(self, data: Optional[Dict[str, Any]]) -> None:
        """Copy interaction-crawl events into the per-run interaction-detection files.

        pipeline_stage events become stage lines (summary + detail); the other
        structured crawl events (scope_plan / collector_run / discovery_summary /
        probe_crawl) go into the detail file so a run can be diagnosed from it.
        """
        try:
            if not isinstance(data, dict) or not data.get("interaction_crawl"):
                return
            from core.interaction.detection_logger import get_interaction_detection_run

            run = get_interaction_detection_run(self.audit_session_id)
            if run is None:
                return
            if data.get("event") == "pipeline_stage":
                run.stage(
                    data.get("url"),
                    str(data.get("stage") or "stage"),
                    str(data.get("status") or ""),
                    interaction_count=data.get("interaction_count"),
                    skip_reason=data.get("skip_reason"),
                )
            else:
                run.detection_event(data, url=data.get("url"))
        except Exception:
            # Never let run-log mirroring break an audit.
            pass

    def log_to_database(
        self,
        level: str,
        message: str,
        data: Dict[str, Any] = None,
        *,
        url: Optional[str] = None,
    ):
        """Log to database for real-time access"""
        try:
            from models import AuditSessionLogDB
            from database import get_db_session
            
            effective_url = self._resolve_log_url(url, data)
            safe_message = self._sanitize_message_for_db(message, max_len=1000)
            safe_data = data
            if safe_data is not None:
                try:
                    # AuditSessionLogDB.data is stored as JSON; keep it reasonably sized.
                    if isinstance(safe_data, dict):
                        safe_data = self._trim_data_for_db(safe_data)
                    else:
                        # Some call sites might pass non-dict payloads; normalize defensively.
                        safe_data = self._trim_data_for_db({"value": safe_data})
                except Exception:
                    safe_data = None

            with get_db_session() as db:
                audit_log = AuditSessionLogDB(
                    audit_session_id=self.audit_session_id,
                    project_id=self.project_id,
                    level=level.upper(),
                    message=safe_message,
                    url=effective_url,
                    data=safe_data or None,
                )
                db.add(audit_log)
                # Session will be committed and closed automatically by context manager
            
            # Send WebSocket update for real-time progress
            self.send_websocket_update(level, message, data, url=effective_url)
            
        except Exception as e:
            # Don't fail the audit if database logging fails
            # We intentionally avoid raising here; failures would otherwise break the audit run.
            logging.error(f"Database logging failed: {e}")
            try:
                # Also record the failure in the audit's own file logger for easier debugging.
                self.logger.error(f"Database logging failed: {e}")
            except Exception:
                pass
    
    def send_websocket_update(
        self,
        level: str,
        message: str,
        data: Dict[str, Any] = None,
        *,
        url: Optional[str] = None,
    ):
        """Send real-time update via WebSocket"""
        try:
            from core.realtime.websocket_manager import websocket_manager

            effective_url = self._resolve_log_url(url, data)
            websocket_message = {
                "type": "audit_status_update",
                "payload": {
                    "level": level.upper(),
                    "message": message,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "audit_session_id": self.audit_session_id,
                    "project_id": self.project_id,
                    "url": effective_url,
                    "data": data or {},
                },
            }
            websocket_manager.notify_broadcast(self.audit_session_id, websocket_message)
        except Exception as e:
            logging.error(f"WebSocket update failed: {e}")
    
    def _coerce_message_and_data(
        self,
        message: str,
        *args: Any,
        data: Optional[Dict[str, Any]] = None,
    ) -> tuple[str, Optional[Dict[str, Any]]]:
        """Support logging-style message templates and legacy (message, data_dict) calls."""
        if data is not None:
            if args:
                message = message % args
            return message, data
        if len(args) == 1 and isinstance(args[0], dict) and "%" not in message:
            return message, args[0]
        if args:
            message = message % args
        return message, None

    def info(self, message: str, *args: Any, data: Dict[str, Any] = None, url: Optional[str] = None):
        """Log info message (supports ``message % args`` formatting)."""
        message, data = self._coerce_message_and_data(message, *args, data=data)
        self.log("INFO", message, data, url=url)

    def warning(self, message: str, *args: Any, data: Dict[str, Any] = None, url: Optional[str] = None):
        """Log warning message (supports ``message % args`` formatting)."""
        message, data = self._coerce_message_and_data(message, *args, data=data)
        self.log("WARNING", message, data, url=url)

    def error(self, message: str, *args: Any, data: Dict[str, Any] = None, url: Optional[str] = None):
        """Log error message (supports ``message % args`` formatting)."""
        message, data = self._coerce_message_and_data(message, *args, data=data)
        self.log("ERROR", message, data, url=url)

    def success(self, message: str, *args: Any, data: Dict[str, Any] = None, url: Optional[str] = None):
        """Log success message (supports ``message % args`` formatting)."""
        message, data = self._coerce_message_and_data(message, *args, data=data)
        self.log("SUCCESS", message, data, url=url)

    def set_current_url(self, url: Optional[str]) -> None:
        """Set the active URL for unstructured log rows (single-URL flows)."""
        self.current_url = url
        if url:
            self.step_tracker_for(url).set_url(url)

    def begin_audit_step(self, step: str, *, url: Optional[str] = None) -> None:
        """Mark the start of a major audit pipeline step."""
        resolved_url = url or self.current_url
        self.step_tracker_for(resolved_url).begin_step(step)

    def log_audit_step(
        self,
        step: str,
        *,
        status: str,
        url: Optional[str] = None,
        reason: Optional[str] = None,
        payload_samples: Optional[Dict[str, Any]] = None,
        evidence: Optional[Any] = None,
        emit_level: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Record a structured audit pipeline step (success, failure, or skipped)."""
        resolved_url = url or self.current_url
        tracker = self.step_tracker_for(resolved_url)
        record = tracker.record_step(
            step,
            status=status,
            reason=reason,
            payload_samples=payload_samples,
            evidence=evidence,
            url=resolved_url,
        )
        message = tracker.format_step_message(record)
        step_url = record.get("url") or resolved_url
        data = {
            "audit_step": True,
            "step": step,
            "step_label": record.get("label"),
            "status": status,
            "url": step_url,
            "timestamp": record.get("timestamp"),
            "reason": reason,
            "payload_samples": record.get("payload_samples"),
            "evidence": record.get("evidence"),
            "step_manifest": tracker.build_manifest(),
        }
        if emit_level is None:
            if status == STATUS_SUCCESS:
                emit_level = "SUCCESS"
            elif status == STATUS_FAILURE:
                emit_level = "ERROR"
            else:
                emit_level = "INFO"
        emit_level = emit_level.upper()
        if status == STATUS_FAILURE:
            context = tracker.build_failure_context(
                step,
                reason=reason or "Step failed",
                evidence=evidence,
            )
            data["failure_context"] = context
            self.error(message, data, url=step_url)
            self.error(tracker.format_failure_message(context), {
                "audit_step_failure": True,
                **context,
            }, url=step_url)
        elif emit_level == "SUCCESS":
            self.success(message, data, url=step_url)
        elif emit_level == "WARNING":
            self.warning(message, data, url=step_url)
        elif emit_level == "ERROR":
            self.error(message, data, url=step_url)
        else:
            self.info(message, data, url=step_url)
        return record

    def log_flow_failure(
        self,
        failing_step: str,
        *,
        reason: str,
        evidence: Optional[Any] = None,
        url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Log a top-level flow failure with last-successful-step context."""
        resolved_url = url or self.current_url
        tracker = self.step_tracker_for(resolved_url)
        tracker.record_step(
            failing_step,
            status=STATUS_FAILURE,
            reason=reason,
            evidence=evidence,
            url=resolved_url,
        )
        context = tracker.build_failure_context(
            failing_step,
            reason=reason,
            evidence=evidence,
        )
        message = tracker.format_failure_message(context)
        self.error(message, {"audit_flow_failure": True, **context}, url=resolved_url)
        return context

    def get_step_manifest(self, url: Optional[str] = None) -> Dict[str, Any]:
        """Return the structured step manifest for one audited URL."""
        return self.step_tracker_for(url or self.current_url).build_manifest()
    
    def start_audit(self, url: str, project_id: int):
        """Log audit start"""
        self.info("Starting analytics presence audit", {
            "url": url,
            "project_id": project_id,
            "audit_session_id": self.audit_session_id
        })
    
    def scenario_start(self, scenario_id: str, scenario_title: str):
        """Log scenario start"""
        self.info(f"Starting scenario: {scenario_title}", {
            "scenario_id": scenario_id,
            "scenario_title": scenario_title
        })
    
    def scenario_complete(self, scenario_id: str, status: str, evidence: List[str] = None):
        """Log scenario completion"""
        self.success(f"Scenario completed: {scenario_id}", {
            "scenario_id": scenario_id,
            "status": status,
            "evidence_count": len(evidence) if evidence else 0
        })
        
        # Send scenario update via WebSocket
        self.send_scenario_update(scenario_id, status, evidence)
    
    def send_scenario_update(self, scenario_id: str, status: str, evidence: List[str] = None):
        """Send scenario update via WebSocket"""
        try:
            from core.realtime.websocket_manager import websocket_manager

            scenario_message = {
                "type": "scenario_update",
                "payload": {
                    "scenario_id": scenario_id,
                    "status": status,
                    "evidence": evidence or [],
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "audit_session_id": self.audit_session_id,
                    "project_id": self.project_id,
                    "url": self.current_url,
                },
            }
            websocket_manager.notify_broadcast(self.audit_session_id, scenario_message)
        except Exception as e:
            logging.error(f"Scenario WebSocket update failed: {e}")
    
    def audit_complete(self, health_score: int, total_scenarios: int, passed: int, failed: int, warnings: int):
        """Log audit completion"""
        duration = (datetime.now(timezone.utc) - self.start_time).total_seconds()
        
        self.success("Analytics presence audit completed", {
            "health_score": health_score,
            "total_scenarios": total_scenarios,
            "passed_scenarios": passed,
            "failed_scenarios": failed,
            "warning_scenarios": warnings,
            "duration_seconds": duration
        })
        
        # Send audit completion via WebSocket
        self.send_audit_completion(health_score, total_scenarios, passed, failed, warnings, duration)
    
    def send_audit_completion(self, health_score: int, total_scenarios: int, passed: int, failed: int, warnings: int, duration: float):
        """Send audit completion via WebSocket"""
        try:
            from core.realtime.websocket_manager import websocket_manager

            completion_message = {
                "type": "audit_completed",
                "payload": {
                    "health_score": health_score,
                    "total_scenarios": total_scenarios,
                    "passed_scenarios": passed,
                    "failed_scenarios": failed,
                    "warning_scenarios": warnings,
                    "duration_seconds": duration,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "audit_session_id": self.audit_session_id,
                    "project_id": self.project_id,
                    "url": self.current_url,
                    "overall_status": "PASS" if failed == 0 else "FAIL" if warnings == 0 else "WARN",
                },
            }
            websocket_manager.notify_broadcast(self.audit_session_id, completion_message)
        except Exception as e:
            logging.error(f"Audit completion WebSocket update failed: {e}")
    
    def get_logs(self) -> List[Dict[str, Any]]:
        """Get all logs for this audit session"""
        return self.logs
    
    def get_summary(self) -> Dict[str, Any]:
        """Get audit summary"""
        duration = (datetime.now(timezone.utc) - self.start_time).total_seconds()
        
        return {
            "audit_session_id": self.audit_session_id,
            "start_time": self.start_time.isoformat(),
            "duration_seconds": duration,
            "total_logs": len(self.logs),
            "logs": self.logs
        }

class AuditLogManager:
    """Manager for audit logs across multiple sessions"""

    @staticmethod
    def _audit_file_search_dirs() -> List[Path]:
        """Crawl folders under logs/main/ plus legacy logs/audit/."""
        from monitoring.logging_config import CRAWL_LOG_FOLDERS, get_main_logs_dir

        main = get_main_logs_dir()
        dirs = [main / name for name in sorted(set(CRAWL_LOG_FOLDERS.values()))]
        dirs.append(Path("logs") / "audit")  # legacy flat location
        return dirs

    @staticmethod
    def _find_audit_log_files(audit_session_id: str) -> List[Path]:
        found: List[Path] = []
        for logs_dir in AuditLogManager._audit_file_search_dirs():
            if not logs_dir.exists():
                continue
            found.extend(logs_dir.glob(f"audit_*_{audit_session_id}.txt"))
            legacy = logs_dir / f"audit_{audit_session_id}.log"
            if legacy.exists():
                found.append(legacy)
        found.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return found
    
    @staticmethod
    def get_audit_logs(audit_session_id: str) -> List[Dict[str, Any]]:
        """Get logs for a specific audit session from database"""
        try:
            from models import AuditSessionLogDB
            from database import get_db_session
            from sqlmodel import select
            
            with get_db_session() as db:
                statement = select(AuditSessionLogDB).where(
                    AuditSessionLogDB.audit_session_id == audit_session_id
                ).order_by(AuditSessionLogDB.created_date)
                
                audit_logs = db.exec(statement).all()
                
                logs = []
                for log in audit_logs:
                    # Ensure timezone-aware UTC timestamps for consistent client rendering
                    ts = getattr(log, "created_date", None)
                    try:
                        if ts is not None:
                            # If tzinfo is missing (MySQL often strips tz), force UTC
                            if getattr(ts, "tzinfo", None) is None or ts.tzinfo.utcoffset(ts) is None:
                                from datetime import timezone as _tz
                                ts = ts.replace(tzinfo=_tz.utc)
                            ts_str = ts.isoformat()
                        else:
                            from datetime import datetime, timezone as _tz
                            ts_str = datetime.now(_tz.utc).isoformat()
                    except Exception:
                        from datetime import datetime, timezone as _tz
                        ts_str = datetime.now(_tz.utc).isoformat()

                    logs.append({
                        "timestamp": ts_str,
                        "level": log.level,
                        "message": log.message,
                        "url": log.url,
                        "data": getattr(log, "data", None) or None,
                    })
                
                return logs
            
        except Exception as e:
            logging.error(f"Error reading audit logs from database: {e}")
            # Fallback to file-based logging
            return AuditLogManager._get_audit_logs_from_file(audit_session_id)
    
    @staticmethod
    def _get_audit_logs_from_file(audit_session_id: str) -> List[Dict[str, Any]]:
        """Fallback method to get logs from platform crawl folders (or legacy audit/)."""
        candidates = AuditLogManager._find_audit_log_files(audit_session_id)
        if not candidates:
            return []
        log_file = candidates[0]
        
        logs = []
        try:
            with open(log_file, 'r', encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        # Parse log line (basic parsing)
                        parts = line.split(' - ', 3)
                        if len(parts) >= 4:
                            logs.append({
                                "timestamp": parts[0],
                                "logger": parts[1],
                                "level": parts[2],
                                "message": parts[3].strip()
                            })
        except Exception as e:
            logging.error(f"Error reading audit logs from file: {e}")
        
        return logs
    
    @staticmethod
    def cleanup_old_logs(days: int = 30):
        """Clean up audit logs older than specified days"""
        cutoff_time = datetime.now(timezone.utc).timestamp() - (days * 24 * 60 * 60)

        for logs_dir in AuditLogManager._audit_file_search_dirs():
            if not logs_dir.exists():
                continue
            for pattern in ("audit_*.txt", "audit_*.log"):
                for log_file in logs_dir.glob(pattern):
                    if log_file.stat().st_mtime < cutoff_time:
                        try:
                            log_file.unlink()
                            logging.info(f"Deleted old audit log: {log_file}")
                        except Exception as e:
                            logging.error(f"Error deleting log file {log_file}: {e}")
    
    @staticmethod
    def get_recent_audits(limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent audit sessions"""
        audit_files = []
        for logs_dir in AuditLogManager._audit_file_search_dirs():
            if not logs_dir.exists():
                continue
            for pattern in ("audit_*.txt", "audit_*.log"):
                for log_file in logs_dir.glob(pattern):
                    stat = log_file.stat()
                    audit_files.append({
                        "audit_session_id": log_file.stem.replace("audit_", ""),
                        "file_path": str(log_file),
                        "created_time": datetime.fromtimestamp(stat.st_ctime, timezone.utc).isoformat(),
                        "modified_time": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                        "size_bytes": stat.st_size
                    })
        
        # Sort by modification time (newest first)
        audit_files.sort(key=lambda x: x["modified_time"], reverse=True)
        
        return audit_files[:limit]
