#!/usr/bin/env python3
"""
Quick Scan Status Manager — legacy shim.

Re-exports from core.quick_scan.status_manager for backward compatibility.
"""

from core.quick_scan.status_manager import QuickScanStatusManager, scan_status_manager

__all__ = ["QuickScanStatusManager", "scan_status_manager"]
