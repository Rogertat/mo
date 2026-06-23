"""Thread entrypoint for Quick Scan (Windows Proactor event loop)."""

from __future__ import annotations

import asyncio
import platform
import sys
from typing import Any, Dict, Optional

from services.quick_scan.scanner import QuickAnalyticsScanService


def run_quick_scan_in_thread(
    scan_url: str, scan_session_id: Optional[str]
) -> Dict[str, Any]:
    """
    Run the quick scan in a dedicated thread with its own event loop.
    On Windows, uses ProactorEventLoop so Playwright's create_subprocess_exec works.
    """
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        policy = asyncio.WindowsProactorEventLoopPolicy()
        loop = policy.new_event_loop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        scanner = QuickAnalyticsScanService()
        return loop.run_until_complete(scanner.scan(scan_url, scan_session_id))
    finally:
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        except Exception:
            pass
        loop.close()
