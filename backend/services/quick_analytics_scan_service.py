#!/usr/bin/env python3
"""
Quick Adobe Analytics Scan Service — legacy shim.

Re-exports from services.quick_scan for backward compatibility.
"""

from services.quick_scan.runner import run_quick_scan_in_thread
from services.quick_scan.scanner import QuickAnalyticsScanService

__all__ = [
    "QuickAnalyticsScanService",
    "run_quick_scan_in_thread",
]
