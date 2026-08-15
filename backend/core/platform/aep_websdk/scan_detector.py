"""Single source of truth for 'is the AEP Web SDK present on this page?'.

Fix 3: two detection engines historically answered this differently for the SAME site —
``quick_scan/detection.py`` (permissive: the alloy global alone counts) and
``aep_websdk_audit_engine.py`` (strict: Launch AND alloy AND a live /ee call, all three). So a site
quick-scan flagged as AEP could read as 'not detected' in the deep audit. This module encodes ONE
authoritative definition both engines import, so they can no longer disagree.

Authoritative definition (the quick_scan one — the 'good' engine; see its design comment):

    present  ==  has_alloy  OR  (has_launch AND has_interact_ee)

  * ``has_alloy``        — window.alloy OR the window.__alloyNS instance registry (set by the base
                           snippet even for custom instance names). This is a SPECIFIC, reliable Web
                           SDK signal that attaches early, so it is sufficient on its own.
  * ``has_launch``       — a Launch loader script OR window._satellite. NOT sufficient alone: Launch
                           very commonly deploys classic Adobe Analytics, which must not be misread
                           as AEP — hence it only counts alongside a live Edge call.
  * ``has_interact_ee``  — a strict Adobe Edge /ee/…/v{N}/(interact|collect) call fired (runtime
                           proof; it can fire late, ~8s on some sites — see aep_xdm_utils).
"""

from __future__ import annotations

from typing import Any, Dict


def aep_websdk_present(*, has_alloy: bool, has_launch: bool, has_interact_ee: bool) -> bool:
    """Authoritative 'AEP Web SDK present' verdict shared by both detection engines.

    The alloy global (or __alloyNS registry) alone is sufficient. Otherwise, a Launch/_satellite
    context PLUS a live strict /ee Edge call is required (Launch alone is not — it commonly means
    classic Analytics)."""
    return bool(has_alloy or (has_launch and has_interact_ee))


class AepScanDetector:
    """IScanDetector — detect AEP Web SDK via shared ``aep_websdk_present`` rule."""

    def detect(self, page: Any) -> dict:
        if page is None:
            return {"platform": "aep_websdk", "detected": False, "reason": "missing_page"}
        if isinstance(page, dict):
            return self._from_dict(page)
        evaluate = getattr(page, "evaluate", None)
        if callable(evaluate):
            try:
                raw = evaluate(
                    """() => ({
                        hasAlloy: typeof window.alloy !== 'undefined'
                            || (Array.isArray(window.__alloyNS) && window.__alloyNS.length > 0),
                        hasLaunch: typeof window._satellite !== 'undefined',
                    })"""
                )
                if hasattr(raw, "__await__"):
                    return {
                        "platform": "aep_websdk",
                        "detected": False,
                        "reason": "async_page_evaluate_unsupported_in_sync_detect",
                    }
                data = raw if isinstance(raw, dict) else {}
                data.setdefault("has_interact_ee", False)
                return self._from_dict(data)
            except Exception as exc:  # noqa: BLE001
                return {"platform": "aep_websdk", "detected": False, "reason": str(exc)}
        return {"platform": "aep_websdk", "detected": False, "reason": "unsupported_page"}

    @staticmethod
    def _from_dict(data: Dict[str, Any]) -> dict:
        has_alloy = bool(data.get("hasAlloy") or data.get("has_alloy") or data.get("alloy"))
        has_launch = bool(
            data.get("hasLaunch") or data.get("has_launch") or data.get("adobe_launch")
        )
        has_ee = bool(
            data.get("has_interact_ee")
            or data.get("hasInteractEe")
            or data.get("interact_ee")
        )
        detected = aep_websdk_present(
            has_alloy=has_alloy, has_launch=has_launch, has_interact_ee=has_ee
        ) or bool(data.get("detected"))
        return {
            "platform": "aep_websdk",
            "detected": detected,
            "has_alloy": has_alloy,
            "has_launch": has_launch,
            "has_interact_ee": has_ee,
            "signals": dict(data),
        }
