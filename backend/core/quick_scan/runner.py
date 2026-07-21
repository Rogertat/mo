"""Persistent event-loop worker for Quick Scan Playwright operations."""

from __future__ import annotations

import asyncio
import concurrent.futures
import platform
import sys
import threading
from typing import Any, Dict, Optional

from core.quick_scan.scanner import QuickAnalyticsScanService


def _new_event_loop() -> asyncio.AbstractEventLoop:
    """Create a loop supporting Playwright subprocesses on Windows."""
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        return asyncio.WindowsProactorEventLoopPolicy().new_event_loop()
    return asyncio.new_event_loop()


class _QuickScanWorker:
    """Keep the shared browser and its event loop alive together."""

    def __init__(self) -> None:
        self._ready = threading.Event()
        self._state_lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._startup_error: Optional[BaseException] = None
        self._stopping = False
        self._futures: set[concurrent.futures.Future[Dict[str, Any]]] = set()
        self._thread = threading.Thread(
            target=self._run,
            name="quick-scan-playwright",
            daemon=True,
        )
        self._thread.start()
        self._ready.wait()
        if self._startup_error is not None:
            raise RuntimeError(
                "Failed to start Quick Scan worker"
            ) from self._startup_error

    def _run(self) -> None:
        loop: Optional[asyncio.AbstractEventLoop] = None
        try:
            loop = _new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop
        except Exception as exc:
            self._startup_error = exc
            self._ready.set()
            return

        self._ready.set()
        try:
            loop.run_forever()
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            finally:
                loop.close()

    async def _scan(
        self, scan_url: str, scan_session_id: Optional[str]
    ) -> Dict[str, Any]:
        scanner = QuickAnalyticsScanService()
        return await scanner.scan(scan_url, scan_session_id)

    def submit(
        self, scan_url: str, scan_session_id: Optional[str]
    ) -> Dict[str, Any]:
        with self._state_lock:
            if self._stopping or self._loop is None:
                raise RuntimeError("Quick Scan worker is shutting down")
            future = asyncio.run_coroutine_threadsafe(
                self._scan(scan_url, scan_session_id),
                self._loop,
            )
            self._futures.add(future)

        def discard_completed(
            completed: concurrent.futures.Future[Dict[str, Any]],
        ) -> None:
            with self._state_lock:
                self._futures.discard(completed)

        future.add_done_callback(discard_completed)
        return future.result()

    def shutdown(self) -> None:
        """Finish scans, close Playwright on its loop, then stop."""
        with self._state_lock:
            if self._stopping:
                return
            self._stopping = True
            active_futures = tuple(self._futures)
            loop = self._loop

        if loop is None:
            return

        if active_futures:
            concurrent.futures.wait(active_futures)

        from core.quick_scan.browser_pool import browser_pool

        shutdown_future = asyncio.run_coroutine_threadsafe(
            browser_pool.shutdown(),
            loop,
        )
        try:
            shutdown_future.result()
        finally:
            loop.call_soon_threadsafe(loop.stop)
            self._thread.join()


_worker: Optional[_QuickScanWorker] = None
_worker_lock = threading.Lock()


def _get_worker() -> _QuickScanWorker:
    global _worker
    with _worker_lock:
        if _worker is None:
            _worker = _QuickScanWorker()
        return _worker


def run_quick_scan_in_thread(
    scan_url: str, scan_session_id: Optional[str]
) -> Dict[str, Any]:
    """
    Submit a scan to the persistent Playwright loop and wait for its result.

    This function is called from FastAPI's executor, so blocking here does not
    block the application event loop.
    """
    return _get_worker().submit(scan_url, scan_session_id)


def shutdown_quick_scan_worker() -> None:
    """Close the shared browser and loop during application shutdown."""
    global _worker
    with _worker_lock:
        worker = _worker
        _worker = None
    if worker is not None:
        worker.shutdown()
