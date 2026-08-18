"""Nodriver Chromium pool for CDP-based audit interaction slices.

Each checkout owns a dedicated Chromium process / CDP WebSocket. Sharing one
browser across concurrent leases caused ``cannot call get() concurrently`` in
websockets (nodriver's background listener + another recv on the same socket).

Parallel audits stay parallel: N leases ⇒ N browsers (capped).
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
import threading
from dataclasses import dataclass
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def nodriver_enabled() -> bool:
    engine = os.getenv("AUDIT_BROWSER_ENGINE", "playwright").strip().lower()
    return engine in ("nodriver", "cdp", "cdp-nodriver")


def _max_concurrent_browsers() -> int:
    raw = os.getenv("AUDIT_NODRIVER_MAX_BROWSERS", "6").strip()
    try:
        value = int(raw)
    except ValueError:
        value = 6
    return max(1, value)


def _headless_enabled() -> bool:
    return os.getenv("AUDIT_NODRIVER_HEADLESS", "true").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def _checkout_timeout_s() -> float:
    try:
        from env_defaults import env_audit_browser_checkout_timeout_s

        return float(env_audit_browser_checkout_timeout_s())
    except Exception:
        return 120.0


def _teardown_timeout_s() -> float:
    try:
        from env_defaults import env_audit_browser_teardown_timeout_s

        return float(env_audit_browser_teardown_timeout_s())
    except Exception:
        return 10.0


def _browser_pid(browser: Any) -> Optional[int]:
    process = getattr(browser, "_process", None)
    if process is None:
        return None
    try:
        pid = getattr(process, "pid", None)
        return int(pid) if pid is not None else None
    except Exception:
        return None


def _kill_process_tree(pid: Optional[int]) -> None:
    """Terminate a Chromium root pid and its child processes (Windows /T)."""
    if pid is None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=15,
            )
            return
        except Exception:
            pass
    try:
        os.kill(pid, 9)
    except Exception:
        logger.warning("Failed to force-kill Chromium pid=%s", pid)


def _force_kill_browser(browser: Any) -> None:
    """Best-effort kill of the Chromium process tree after a wedged aclose()."""
    process = getattr(browser, "_process", None)
    pid = _browser_pid(browser)
    if process is not None:
        for method_name in ("kill", "terminate"):
            method = getattr(process, method_name, None)
            if not callable(method):
                continue
            try:
                method()
            except Exception:
                continue
    _kill_process_tree(pid)


def _invoke_browser_stop(browser: Any) -> None:
    """nodriver Browser.stop() terminates the subprocess synchronously."""
    stop = getattr(browser, "stop", None)
    if not callable(stop):
        return
    try:
        stop()
    except Exception:
        logger.debug("browser.stop() failed during teardown", exc_info=True)


async def teardown_chromium_browser(browser: Any) -> None:
    """Close a nodriver Chromium instance with timeout and force-kill fallback."""
    if browser is None:
        return
    _invoke_browser_stop(browser)
    timeout_s = max(0.5, _teardown_timeout_s())
    try:
        await asyncio.wait_for(
            asyncio.gather(browser.aclose(), return_exceptions=True),
            timeout=timeout_s,
        )
    except asyncio.TimeoutError:
        pid = _browser_pid(browser)
        logger.warning(
            "browser.aclose timed out after %.1fs; force-killing Chromium tree pid=%s",
            timeout_s,
            pid,
        )
        _force_kill_browser(browser)
    finally:
        process = getattr(browser, "_process", None)
        pid = _browser_pid(browser)
        if process is not None and getattr(process, "returncode", None) is None:
            try:
                process.terminate()
            except Exception:
                pass
            _kill_process_tree(pid)
        await asyncio.sleep(0.05)


@dataclass
class NodriverBrowserLease:
    """Handle returned by checkout(); must be passed to checkin()."""

    browser: Any
    loop_id: int
    lease_id: int
    chromium_pid: Optional[int] = None


class NodriverBrowserPool:
    """Dedicated nodriver Chromium per lease (isolated CDP WebSocket)."""

    _instance: Optional["NodriverBrowserPool"] = None
    _init_lock = threading.Lock()

    def __init__(self) -> None:
        self._thread_lock = threading.Lock()
        self._next_lease_id = 1
        # lease_id -> browser (active leases)
        self._active: Dict[int, Any] = {}
        # Process-wide slot cap (works across event-loop threads).
        self._slots = threading.BoundedSemaphore(_max_concurrent_browsers())
        self._max_slots = _max_concurrent_browsers()

    @classmethod
    def get(cls) -> "NodriverBrowserPool":
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @classmethod
    def reset_for_tests(cls) -> None:
        """Drop the singleton (unit tests only)."""
        with cls._init_lock:
            cls._instance = None

    @staticmethod
    def _loop_id() -> int:
        return id(asyncio.get_running_loop())

    def pool_diagnostics(self) -> Dict[str, Any]:
        with self._thread_lock:
            active = len(self._active)
        return {
            "active_leases": active,
            "max_slots": int(self._max_slots),
            "available_estimate": max(0, int(self._max_slots) - active),
        }

    async def _launch_browser(self) -> Any:
        import nodriver as uc

        headless = _headless_enabled()
        try:
            browser = await uc.start(headless=headless)
        except Exception as exc:
            detail = str(exc).strip() or repr(exc) or "empty_message"
            raise RuntimeError(
                f"nodriver Chromium start failed (headless={headless}): "
                f"{type(exc).__name__}: {detail}"
            ) from exc
        version = ""
        for attr in ("browser_version", "version", "product"):
            value = getattr(browser, attr, None)
            if value:
                version = str(value).strip()
                break
        if version:
            logger.info(
                "Nodriver audit pool: CDP engine active — launched Chromium "
                "(headless=%s, version=%s)",
                headless,
                version,
            )
        else:
            logger.info(
                "Nodriver audit pool: CDP engine active — launched Chromium (headless=%s)",
                headless,
            )
        return browser

    async def _teardown_browser(self, browser: Any) -> None:
        await teardown_chromium_browser(browser)

    async def checkout(self) -> NodriverBrowserLease:
        """Start a dedicated Chromium for this lease (bounded wait if at max browsers)."""
        from core.audit.cdp_slice.waits import BrowserPoolExhausted

        loop_id = self._loop_id()
        timeout_s = max(0.5, _checkout_timeout_s())
        # Acquire a process slot without blocking the event loop; fail if budget expires.
        acquired = await asyncio.to_thread(self._slots.acquire, True, timeout_s)
        if not acquired:
            raise BrowserPoolExhausted(
                timeout_s,
                diagnostics=self.pool_diagnostics(),
            )
        browser: Any = None
        try:
            browser = await self._launch_browser()
            with self._thread_lock:
                lease_id = self._next_lease_id
                self._next_lease_id += 1
                self._active[lease_id] = browser
            return NodriverBrowserLease(
                browser=browser,
                loop_id=loop_id,
                lease_id=lease_id,
                chromium_pid=_browser_pid(browser),
            )
        except Exception:
            if browser is not None:
                await self._teardown_browser(browser)
            self._slots.release()
            raise

    async def checkin(self, lease: Optional[NodriverBrowserLease]) -> None:
        """Close the lease's Chromium and free its concurrency slot."""
        if lease is None:
            return
        browser: Any = None
        with self._thread_lock:
            browser = self._active.pop(lease.lease_id, None)
        # Prefer the tracked browser; fall back to lease.browser if map missed.
        if browser is None:
            browser = lease.browser
        try:
            await self._teardown_browser(browser)
        finally:
            try:
                self._slots.release()
            except ValueError:
                # Already released or over-released — ignore.
                logger.warning(
                    "Nodriver pool: slot release ignored for lease_id=%s",
                    getattr(lease, "lease_id", None),
                )

    async def shutdown_all(self) -> None:
        with self._thread_lock:
            items = list(self._active.items())
            self._active.clear()
        for _, browser in items:
            await self._teardown_browser(browser)
            try:
                self._slots.release()
            except ValueError:
                pass
