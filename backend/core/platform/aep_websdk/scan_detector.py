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


def aep_websdk_present(*, has_alloy: bool, has_launch: bool, has_interact_ee: bool) -> bool:
    """Authoritative 'AEP Web SDK present' verdict shared by both detection engines.

    The alloy global (or __alloyNS registry) alone is sufficient. Otherwise, a Launch/_satellite
    context PLUS a live strict /ee Edge call is required (Launch alone is not — it commonly means
    classic Analytics)."""
    return bool(has_alloy or (has_launch and has_interact_ee))
