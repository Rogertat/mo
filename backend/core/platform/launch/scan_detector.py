"""Launch scan detector — IScanDetector wrapping quick_scan / page signals (Step 2)."""

from __future__ import annotations

from typing import Any, Dict


_LAUNCH_DETECT_JS = """() => ({
    hasSatellite: typeof window._satellite !== 'undefined',
    hasAppMeasurement: typeof window.AppMeasurement !== 'undefined',
    hasS: typeof window.s !== 'undefined',
    satelliteBuild: (window._satellite && window._satellite.buildInfo)
        ? (window._satellite.buildInfo.buildDate || null) : null,
})"""


class LaunchScanDetector:
    """IScanDetector — detect Adobe Launch / Analytics presence on a page-like object."""

    def detect(self, page: Any) -> dict:
        if page is None:
            return {"platform": "launch", "detected": False, "reason": "missing_page"}
        if isinstance(page, dict):
            return self._from_dict(page)
        evaluate = getattr(page, "evaluate", None)
        if callable(evaluate):
            try:
                raw = evaluate(_LAUNCH_DETECT_JS)
                if hasattr(raw, "__await__"):
                    # Sync Protocol surface — callers with async pages should pass dict signals.
                    return {
                        "platform": "launch",
                        "detected": False,
                        "reason": "async_page_evaluate_unsupported_in_sync_detect",
                    }
                return self._from_dict(raw if isinstance(raw, dict) else {})
            except Exception as exc:  # noqa: BLE001
                return {"platform": "launch", "detected": False, "reason": str(exc)}
        return {"platform": "launch", "detected": False, "reason": "unsupported_page"}

    @staticmethod
    def _from_dict(data: Dict[str, Any]) -> dict:
        has_sat = bool(data.get("hasSatellite") or data.get("has_satellite") or data.get("adobe_launch"))
        has_s = bool(data.get("hasS") or data.get("has_s") or data.get("hasAppMeasurement"))
        detected = has_sat or has_s or bool(data.get("detected"))
        return {
            "platform": "launch",
            "detected": detected,
            "has_satellite": has_sat,
            "has_appmeasurement": has_s,
            "signals": dict(data),
        }
