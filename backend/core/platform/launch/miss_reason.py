"""Exact fail-reason taxonomy for Adobe Launch CTA (and related) miss paths.

Mirrors the spirit of ``describe_aep_cta_miss_reason``: distinguish empty
window vs page-view-only vs wrong-shape beacons. Does not change PASS/FAIL
thresholds — only explains FAIL.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from core.platform.launch.analytics_beacon import (
    BEACON_KIND_INTERACTION,
    BEACON_KIND_PAGE_VIEW,
    check_link_tracking_in_payload,
)

# Cross-platform vocabulary (Launch messages differ from GTM/AEP).
REASON_CLICK_FAILED = "click_failed"
REASON_NO_TRACKING_REQUEST = "no_tracking_request"
REASON_TRACKING_NOT_INTERACTION = "tracking_not_interaction"
REASON_TRACKING_WRONG_SHAPE = "tracking_wrong_shape"
REASON_NAVIGATED_BEFORE_CAPTURE = "navigated_before_capture"
REASON_POPUP_BLOCKED = "popup_blocked"
REASON_ATTEMPT_TIMEOUT = "attempt_timeout"
REASON_PROBE_ERROR = "probe_error"


def _call_kind(call: Dict[str, Any]) -> str:
    classification = call.get("classification") or {}
    if isinstance(classification, dict):
        kind = str(classification.get("kind") or "").strip().upper()
        if kind:
            return kind
    url = str(call.get("url") or "")
    post = str(call.get("post_data") or "")
    has_link, _ = check_link_tracking_in_payload(url, post)
    return BEACON_KIND_INTERACTION if has_link else BEACON_KIND_PAGE_VIEW


def _pe_values(calls: List[Dict[str, Any]]) -> List[str]:
    pes: List[str] = []
    for call in calls:
        classification = call.get("classification") or {}
        if isinstance(classification, dict):
            pe = str(classification.get("pe") or "").strip()
            if pe:
                pes.append(pe)
    return pes


def describe_launch_cta_miss_reason(
    interaction_calls: Optional[List[Dict[str, Any]]] = None,
    *,
    click_error: Optional[str] = None,
    timed_out: bool = False,
    navigated: bool = False,
    popup_blocked: bool = False,
) -> Tuple[str, str]:
    """Return ``(reason_code, human_message)`` for a Launch CTA miss window.

    Call when no qualifying s.tl() link INTERACTION proof was found.
    """
    if click_error:
        snippet = str(click_error).strip()
        if len(snippet) > 220:
            snippet = snippet[:217] + "..."
        code = REASON_CLICK_FAILED
        if timed_out or "timeout" in snippet.lower():
            code = REASON_CLICK_FAILED
        return code, f"Playwright could not complete the CTA click ({snippet})."

    if popup_blocked:
        return (
            REASON_POPUP_BLOCKED,
            "A popup/overlay intercepted the CTA click before tracking could be verified.",
        )

    calls = [c for c in (interaction_calls or []) if isinstance(c, dict)]
    if not calls:
        if navigated:
            return (
                REASON_NAVIGATED_BEFORE_CAPTURE,
                "Navigation/restore may have truncated the click window; "
                "no Adobe Analytics `/b/ss/` call was captured.",
            )
        return (
            REASON_NO_TRACKING_REQUEST,
            "No Adobe Analytics `/b/ss/` call in the click window.",
        )

    interactionish = [c for c in calls if _call_kind(c) == BEACON_KIND_INTERACTION]
    if not interactionish:
        return (
            REASON_TRACKING_NOT_INTERACTION,
            "Only page-view/non-link `/b/ss/` beacons observed; "
            "expected s.tl() lnk_o/lnk_d/lnk_e.",
        )

    # INTERACTION-classified calls present but none pass link-shape check.
    link_ok = False
    pe_seen = _pe_values(interactionish)
    for call in interactionish:
        ok, _ = check_link_tracking_in_payload(
            str(call.get("url") or ""),
            str(call.get("post_data") or ""),
        )
        if ok:
            link_ok = True
            break
    if not link_ok:
        pe_detail = ", ".join(pe_seen[:5]) if pe_seen else "missing pe"
        return (
            REASON_TRACKING_WRONG_SHAPE,
            f"Interaction-ish `/b/ss/` call(s) observed but link shape check failed "
            f"(pe={pe_detail}); expected pe=lnk_o/lnk_d/lnk_e.",
        )

    # Defensive: caller asked for miss reason despite a qualifying beacon.
    return (
        REASON_TRACKING_WRONG_SHAPE,
        "Tracking calls observed but no qualifying CTA link proof in the click window.",
    )


def launch_window_has_qualifying_link(interaction_calls: List[Dict[str, Any]]) -> bool:
    """True when any captured `/b/ss/` call is INTERACTION with link proof."""
    for call in interaction_calls or []:
        if not isinstance(call, dict):
            continue
        if _call_kind(call) != BEACON_KIND_INTERACTION:
            continue
        ok, _ = check_link_tracking_in_payload(
            str(call.get("url") or ""),
            str(call.get("post_data") or ""),
        )
        if ok:
            return True
    return False
