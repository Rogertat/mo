#!/usr/bin/env python3
"""
Quick Adobe Analytics Scan Service — legacy shim.

Re-exports from core.quick_scan for backward compatibility.
"""

from core.quick_scan.runner import run_quick_scan_in_thread
from core.quick_scan.scanner import QuickAnalyticsScanService

__all__ = [
    "QuickAnalyticsScanService",
    "run_quick_scan_in_thread",
]
