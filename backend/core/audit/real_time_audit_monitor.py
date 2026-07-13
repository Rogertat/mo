"""Compat shim — module renamed to real_time_monitor."""

from .real_time_monitor import RealTimeAuditMonitor, get_audit_monitor

__all__ = ["RealTimeAuditMonitor", "get_audit_monitor"]
