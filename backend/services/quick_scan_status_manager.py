#!/usr/bin/env python3
"""
Quick Scan Status Manager
In-memory storage for quick scan progress tracking
"""
import uuid
from typing import Dict, Optional
from datetime import datetime
import threading

class QuickScanStatusManager:
    """Thread-safe in-memory storage for quick scan status"""
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._statuses: Dict[str, Dict] = {}
                    cls._instance._results: Dict[str, Dict] = {}
        return cls._instance
    
    def create_scan_session(self, project_id: int, url: str) -> str:
        """Create a new scan session and return session ID"""
        scan_session_id = f"scan_{uuid.uuid4()}"
        self._statuses[scan_session_id] = {
            "scan_session_id": scan_session_id,
            "project_id": project_id,
            "url": url,
            "status": "RUNNING",
            "progress_percentage": 0,
            "current_phase": "initializing",
            "current_activity": "Initializing browser...",
            "start_time": datetime.now().isoformat(),
            "error": None
        }
        return scan_session_id
    
    def update_progress(
        self,
        scan_session_id: str,
        progress_percentage: int,
        current_phase: str,
        current_activity: str
    ):
        """Update scan progress"""
        if scan_session_id in self._statuses:
            self._statuses[scan_session_id].update({
                "progress_percentage": max(0, min(100, progress_percentage)),
                "current_phase": current_phase,
                "current_activity": current_activity,
                "last_update": datetime.now().isoformat()
            })
    
    def complete_scan(self, scan_session_id: str, results: Dict):
        """Mark scan as completed and store results"""
        if scan_session_id in self._statuses:
            self._statuses[scan_session_id].update({
                "status": "COMPLETED",
                "progress_percentage": 100,
                "current_phase": "completed",
                "current_activity": "Scan complete",
                "completed_time": datetime.now().isoformat()
            })
            self._results[scan_session_id] = results
    
    def fail_scan(self, scan_session_id: str, error: str):
        """Mark scan as failed"""
        if scan_session_id in self._statuses:
            self._statuses[scan_session_id].update({
                "status": "FAILED",
                "error": error,
                "completed_time": datetime.now().isoformat()
            })
    
    def get_status(self, scan_session_id: str) -> Optional[Dict]:
        """Get current scan status"""
        return self._statuses.get(scan_session_id)
    
    def get_results(self, scan_session_id: str) -> Optional[Dict]:
        """Get scan results"""
        return self._results.get(scan_session_id)
    
    def cleanup_old_sessions(self, max_age_hours: int = 24):
        """Clean up old scan sessions (optional maintenance)"""
        # Implementation for cleanup if needed
        pass

# Global instance
scan_status_manager = QuickScanStatusManager()

