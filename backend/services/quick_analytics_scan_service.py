#!/usr/bin/env python3
"""
Quick Adobe Analytics Scan Service — legacy shim.

Re-exports from services.quick_scan for backward compatibility.
"""

from services.quick_scan.runner import run_quick_scan_in_thread
from services.quick_scan.scanner import QuickAnalyticsScanService

# Preserve constant used by external imports
from services.quick_scan.config import AEP_WEBSDK_PATHS

__all__ = [
    "AEP_WEBSDK_PATHS",
    "QuickAnalyticsScanService",
    "run_quick_scan_in_thread",
]
