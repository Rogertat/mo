"""Configurable CDP screenshot policy (Phase 2 / E2-S6)."""

from __future__ import annotations

import base64
from typing import Any, Dict, Optional


def resolve_screenshot_mode(*, scan_type: str, enable_screenshots: Optional[bool]) -> str:
    if enable_screenshots is True:
        return "always"
    if enable_screenshots is False:
        return "disabled"
    return "failure_only" if str(scan_type or "").strip().lower() == "deep_scan" else "disabled"


def should_capture_screenshot(*, mode: str, status: str) -> bool:
    mode = str(mode or "disabled").strip().lower()
    status = str(status or "").strip().upper()
    if mode == "always":
        return True
    if mode == "failure_only":
        return status in {"FAIL", "WARN"}
    return False


async def capture_cdp_screenshot(
    tab: Any,
    *,
    mode: str,
    status: str,
    max_bytes: int = 2_000_000,
) -> Optional[Dict[str, Any]]:
    if not should_capture_screenshot(mode=mode, status=status):
        return None
    raw = await tab.evaluate(
        """
        (() => {
          const doc = document.documentElement || {};
          return JSON.stringify({
            width: Math.min(1600, doc.clientWidth || window.innerWidth || 1280),
            height: Math.min(3000, doc.clientHeight || window.innerHeight || 900)
          });
        })()
        """
    )
    # Keep implementation portable across nodriver versions: ask the page for dimensions,
    # then let the caller capture however its tab abstraction supports.
    width = 1280
    height = 900
    try:
        import json

        parsed = json.loads(raw) if isinstance(raw, str) else {}
        width = int(parsed.get("width") or width)
        height = int(parsed.get("height") or height)
    except Exception:
        pass

    if hasattr(tab, "save_screenshot"):
        payload = await tab.save_screenshot(format="png")
    elif hasattr(tab, "capture_screenshot"):
        payload = await tab.capture_screenshot()
    else:
        payload = ""
    data_b64 = payload if isinstance(payload, str) else ""
    est_bytes = int(len(data_b64) * 0.75) if data_b64 else 0
    if est_bytes > max_bytes:
        return {
            "captured": False,
            "reason": "max_bytes_exceeded",
            "estimated_bytes": est_bytes,
            "width": width,
            "height": height,
        }
    return {
        "captured": bool(data_b64),
        "mime_type": "image/png",
        "encoding": "base64",
        "data": data_b64[: max_bytes * 2],
        "estimated_bytes": est_bytes,
        "width": width,
        "height": height,
    }
