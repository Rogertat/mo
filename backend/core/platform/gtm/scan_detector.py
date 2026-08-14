"""GTM scan detector — IScanDetector wrapping quick_scan / dataLayer signals (Step 2)."""

from __future__ import annotations

import json
from typing import Any, Dict

from core.contract.data_layer_globals import NAMESPACE_DATA_LAYER

_DL_NS = json.dumps(NAMESPACE_DATA_LAYER)

_GTM_DETECT_JS = f"""() => ({{
    hasDataLayer: typeof window[{_DL_NS}] !== 'undefined',
    dataLayerLength: window[{_DL_NS}] ? window[{_DL_NS}].length : 0,
    hasGoogleTagManager: typeof window.google_tag_manager !== 'undefined',
    hasGtag: typeof window.gtag !== 'undefined',
}})"""


class GtmScanDetector:
    """IScanDetector — detect GTM / GA4 presence on a page-like object."""

    def detect(self, page: Any) -> dict:
        if page is None:
            return {"platform": "gtm", "detected": False, "reason": "missing_page"}
        if isinstance(page, dict):
            return self._from_dict(page)
        evaluate = getattr(page, "evaluate", None)
        if callable(evaluate):
            try:
                raw = evaluate(_GTM_DETECT_JS)
                if hasattr(raw, "__await__"):
                    return {
                        "platform": "gtm",
                        "detected": False,
                        "reason": "async_page_evaluate_unsupported_in_sync_detect",
                    }
                return self._from_dict(raw if isinstance(raw, dict) else {})
            except Exception as exc:  # noqa: BLE001
                return {"platform": "gtm", "detected": False, "reason": str(exc)}
        return {"platform": "gtm", "detected": False, "reason": "unsupported_page"}

    @staticmethod
    def _from_dict(data: Dict[str, Any]) -> dict:
        has_dl = bool(data.get("hasDataLayer") or data.get("has_data_layer"))
        has_gtm = bool(
            data.get("hasGoogleTagManager")
            or data.get("has_gtm")
            or data.get("gtm_seen")
            or data.get("gtm")
        )
        has_gtag = bool(data.get("hasGtag") or data.get("has_gtag") or data.get("ga_seen"))
        # dataLayer alone is NOT proof of GTM (any implementation can
        # create it); it is reported as a signal but only the
        # google_tag_manager / gtag globals or network evidence decide.
        detected = has_gtm or has_gtag or bool(data.get("detected"))
        return {
            "platform": "gtm",
            "detected": detected,
            "has_data_layer": has_dl,
            "has_gtm": has_gtm,
            "has_gtag": has_gtag,
            "signals": dict(data),
        }
