#!/usr/bin/env python3
"""
Real-time Audit Monitor Service
Provides real-time monitoring and status updates for audit operations
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional
from sqlmodel import Session, select
from models import AuditSessionLogDB, AnalyticsPresenceAuditDB

logger = logging.getLogger(__name__)

class RealTimeAuditMonitor:
    """Real-time monitor for audit operations"""
    
    def __init__(self, db: Optional[Session] = None):
        self.db = db
        self.active_audits: Dict[str, Dict[str, Any]] = {}
    
    def start_monitoring(self, audit_session_id: str, project_id: int, url: str):
        """Start monitoring an audit session"""
        self.active_audits[audit_session_id] = {
            "project_id": project_id,
            "url": url,
            "start_time": datetime.now(timezone.utc),
            "status": "RUNNING",
            "progress_percentage": 0,
            "current_activity": "Initializing audit...",
            "scenarios_completed": 0,
            "total_scenarios": 10,
            "last_update": datetime.now(timezone.utc)
        }
        
        logger.info(f"Started monitoring audit session: {audit_session_id}")
    
    def update_progress(self, audit_session_id: str, progress_data: Dict[str, Any]):
        """Update audit progress"""
        if audit_session_id in self.active_audits:
            self.active_audits[audit_session_id].update(progress_data)
            self.active_audits[audit_session_id]["last_update"] = datetime.now(timezone.utc)
            
            logger.info(f"Updated progress for {audit_session_id}: {progress_data}")
    
    def complete_audit(self, audit_session_id: str, final_results: Dict[str, Any]):
        """Mark audit as completed"""
        if audit_session_id in self.active_audits:
            self.active_audits[audit_session_id].update({
                "status": "COMPLETED",
                "progress_percentage": 100,
                "current_activity": "Audit completed",
                "completion_time": datetime.now(timezone.utc),
                "final_results": final_results
            })
            
            logger.info(f"Completed audit session: {audit_session_id}")
    
    def get_audit_status(self, audit_session_id: str) -> Dict[str, Any]:
        """Get current audit status"""
        if audit_session_id in self.active_audits:
            return self.active_audit[audit_session_id].copy()
        
        # Fallback to database lookup
        return self._get_audit_status_from_db(audit_session_id)
    
    def _get_audit_status_from_db(self, audit_session_id: str) -> Dict[str, Any]:
        """Get audit status from database"""
        if self.db is None:
            return {
                "audit_session_id": audit_session_id,
                "status": "UNKNOWN",
                "progress_percentage": 0,
                "current_activity": "No database session available",
            }
        try:
            # Get audit logs
            statement = select(AuditSessionLogDB).where(
                AuditSessionLogDB.audit_session_id == audit_session_id
            ).order_by(AuditSessionLogDB.created_date)
            
            logs = self.db.exec(statement).all()
            
            # Get audit record
            audit_statement = select(AnalyticsPresenceAuditDB).where(
                AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
            )
            audit = self.db.exec(audit_statement).first()
            
            # Build status from logs and audit record
            status = {
                "audit_session_id": audit_session_id,
                "status": "UNKNOWN",
                "progress_percentage": 0,
                "current_activity": "No activity recorded",
                "total_logs": len(logs),
                "last_activity": None,
                "start_time": None
            }
            
            if logs:
                status["start_time"] = logs[0].created_date.isoformat()
                status["last_activity"] = logs[-1].message
                
                # Extract progress from logs
                for log in reversed(logs):
                    if hasattr(log, 'data') and log.data:
                        try:
                            data = json.loads(log.data) if isinstance(log.data, str) else log.data
                            if "progress_percentage" in data:
                                status["progress_percentage"] = data["progress_percentage"]
                            if "current_activity" in data:
                                status["current_activity"] = data["current_activity"]
                        except Exception as e:
                            # Continue if status extraction fails
                            pass
            
            if audit:
                status.update({
                    "status": audit.overall_status,
                    "health_score": audit.health_score,
                    "total_scenarios": audit.total_scenarios,
                    "passed_scenarios": audit.passed_scenarios,
                    "failed_scenarios": audit.failed_scenarios,
                    "warning_scenarios": audit.warning_scenarios
                })
                
                if audit.overall_status in ["PASS", "WARN", "FAIL"]:
                    status["status"] = "COMPLETED"
                    status["progress_percentage"] = 100
                    status["current_activity"] = "Audit completed"
            
            return status
            
        except Exception as e:
            logger.error(f"Error getting audit status from database: {e}")
            return {
                "audit_session_id": audit_session_id,
                "status": "ERROR",
                "error": str(e)
            }
    
    def get_all_active_audits(self) -> List[Dict[str, Any]]:
        """Get all active audit sessions"""
        return list(self.active_audits.values())
    
    def cleanup_completed_audits(self, max_age_hours: int = 24):
        """Clean up completed audits older than specified hours"""
        cutoff_time = datetime.now(timezone.utc).timestamp() - (max_age_hours * 3600)
        
        to_remove = []
        for audit_session_id, audit_data in self.active_audits.items():
            if audit_data.get("status") == "COMPLETED":
                completion_time = audit_data.get("completion_time")
                if completion_time and completion_time.timestamp() < cutoff_time:
                    to_remove.append(audit_session_id)
        
        for audit_session_id in to_remove:
            del self.active_audits[audit_session_id]
            logger.info(f"Cleaned up completed audit: {audit_session_id}")

class RealTimeAuditWebSocket:
    """WebSocket handler for real-time audit updates"""
    
    def __init__(self, monitor: RealTimeAuditMonitor):
        self.monitor = monitor
        self.connections: Dict[str, List[Any]] = {}
    
    async def connect(self, audit_session_id: str, websocket):
        """Connect a WebSocket to an audit session"""
        if audit_session_id not in self.connections:
            self.connections[audit_session_id] = []
        
        self.connections[audit_session_id].append(websocket)
        logger.info(f"WebSocket connected to audit session: {audit_session_id}")
    
    async def disconnect(self, audit_session_id: str, websocket):
        """Disconnect a WebSocket from an audit session"""
        if audit_session_id in self.connections:
            if websocket in self.connections[audit_session_id]:
                self.connections[audit_session_id].remove(websocket)
            
            if not self.connections[audit_session_id]:
                del self.connections[audit_session_id]
        
        logger.info(f"WebSocket disconnected from audit session: {audit_session_id}")
    
    async def broadcast_update(self, audit_session_id: str, update_data: Dict[str, Any]):
        """Broadcast update to all connected WebSockets"""
        if audit_session_id in self.connections:
            message = json.dumps({
                "type": "audit_update",
                "audit_session_id": audit_session_id,
                "data": update_data,
                "timestamp": datetime.now(timezone.utc).isoformat()
            })
            
            disconnected = []
            for websocket in self.connections[audit_session_id]:
                try:
                    await websocket.send_text(message)
                except Exception as e:
                    logger.error(f"Error sending WebSocket message: {e}")
                    disconnected.append(websocket)
            
            # Remove disconnected WebSockets
            for websocket in disconnected:
                await self.disconnect(audit_session_id, websocket)
    
    async def broadcast_completion(self, audit_session_id: str, final_results: Dict[str, Any]):
        """Broadcast audit completion"""
        completion_data = {
            "type": "audit_completed",
            "audit_session_id": audit_session_id,
            "data": final_results,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        if audit_session_id in self.connections:
            message = json.dumps(completion_data)
            
            disconnected = []
            for websocket in self.connections[audit_session_id]:
                try:
                    await websocket.send_text(message)
                except Exception as e:
                    logger.error(f"Error sending completion message: {e}")
                    disconnected.append(websocket)
            
            # Remove disconnected WebSockets
            for websocket in disconnected:
                await self.disconnect(audit_session_id, websocket)

# Global monitor instance
_global_monitor: Optional[RealTimeAuditMonitor] = None

def get_audit_monitor(db: Session) -> RealTimeAuditMonitor:
    """Get or create global audit monitor"""
    global _global_monitor
    if _global_monitor is None:
        _global_monitor = RealTimeAuditMonitor(db)
    return _global_monitor
