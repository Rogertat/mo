"""Registry mapping proof_driver_key → Playwright interaction scripts."""

from __future__ import annotations

import re
from typing import Any, Awaitable, Callable, Dict, Mapping, Optional

from core.heal.launch.core.proof_drivers.scripts import (
    click_interaction,
    form_interaction,
    gesture_interaction,
    hover_interaction,
    neutral_scroll_interaction,
    page_load_interaction,
    scroll_interaction,
    search_interaction,
    video_interaction,
)
from core.heal.launch.interactions.registry import get_profile_for_row

InteractionFn = Callable[[Any, Dict[str, Any]], Awaitable[None]]

PROOF_DRIVER_KEYS = frozenset(
    {"page_load", "click", "scroll", "search", "form", "hover", "video", "gesture"}
)

# Auth family heals deploy as Core Click inject; Form proof (focus) never clicks submit.
_AUTH_CLICK_PROOF_FILTER_KEYS = frozenset(
    {
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
    }
)
_AUTH_CLICK_PROOF_SCENARIO_IDS = frozenset(
    {
        "login_tracking",
        "signup_tracking",
        "password_toggle_tracking",
        "otp_verification_tracking",
        "forgot_password_tracking",
        "social_login_tracking",
    }
)

_COARSE_BUCKET_TO_DRIVER_KEY: Dict[str, str] = {
    "Page Load": "page_load",
    "Click": "click",
    "Scroll": "scroll",
    "Search": "search",
    "Form": "form",
    "Hover": "hover",
    "Video": "video",
    "Gesture": "gesture",
}

_DRIVER_REGISTRY: Dict[str, InteractionFn] = {
    "page_load": page_load_interaction,
    "click": click_interaction,
    "scroll": scroll_interaction,
    "search": search_interaction,
    "form": form_interaction,
    "hover": hover_interaction,
    "video": video_interaction,
    "gesture": gesture_interaction,
}


def _is_gesture_proof_row(row: Mapping[str, Any]) -> bool:
    """Swipe/drag/pinch heals must drag, not click or hover."""
    filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
    try:
        from core.heal.launch.core.launch_rule_scope import is_gesture_interaction

        if is_gesture_interaction(filter_key):
            return True
    except Exception:
        if filter_key in {
            "swipe",
            "drag_and_drop",
            "pinch_zoom",
            "pull_to_refresh",
            "long_press",
        }:
            return True
    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    return any(
        token in scenario_id
        for token in (
            "swipe",
            "gesture",
            "drag_and_drop",
            "pinch_zoom",
            "pull_to_refresh",
            "long_press",
        )
    )


_HOVER_PROOF_FILTER_KEYS = frozenset(
    {"hover", "hover_tooltip", "hover_dropdown", "hover_zoom", "hover_animation"}
)
_SCROLL_PROOF_FILTER_KEYS = frozenset(
    {
        "scroll",
        "horizontal_scroll",
        "infinite_scroll",
        "sticky_scroll",
        "scroll_reveal_animation",
        "parallax_scroll",
    }
)
_FORM_PROOF_FILTER_KEYS = frozenset(
    {
        "form",
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
        "sort_selection",
        "multi_select_dropdown",
    }
)
_SEARCH_PROOF_FILTER_KEYS = frozenset({"search"})
_VIDEO_PROOF_FILTER_KEYS = frozenset({"video_play_pause"})
_PAGE_LOAD_PROOF_FILTER_KEYS = frozenset({"page_load", "pageload"})
_CDP_SCENARIO_PREFIXES = (
    "cdp_launch_",
    "cdp_gtm_",
    "cdp_aep_websdk_",
    "cdp_aep_",
)


def filter_key_from_heal_row(row: Mapping[str, Any]) -> str:
    """Resolve the interaction filter key from the row or a CDP scenario id.

    ``cdp_launch_hamburger_menu_1`` must map to ``hamburger_menu`` even when the
    heal row is categorized as Tag Presence (which would otherwise page-load).
    """
    key = str(row.get("interaction_filter_key") or "").strip().lower()
    if key:
        return key
    scenario = str(row.get("scenario_id") or "").strip().lower()
    if not scenario:
        return ""
    try:
        from core.heal.launch.core.scenario_registry import (
            interaction_filter_key_for_scenario,
        )

        resolved = str(interaction_filter_key_for_scenario(scenario) or "").strip().lower()
        if resolved:
            return resolved
    except Exception:
        pass
    for prefix in _CDP_SCENARIO_PREFIXES:
        if scenario.startswith(prefix):
            return re.sub(r"_\d+$", "", scenario[len(prefix) :])
    return ""


def _driver_key_from_filter_key(filter_key: Any) -> Optional[str]:
    """Map an interaction filter key to a proof driver.

    CDP heal rows are often categorized as Tag Presence, which would otherwise
    resolve to page_load and never click hamburger/menu/CTA. Filter key wins.
    """
    key = str(filter_key or "").strip().lower()
    if not key or key in _PAGE_LOAD_PROOF_FILTER_KEYS:
        return None
    try:
        from core.heal.launch.core.launch_rule_scope import is_gesture_interaction

        if is_gesture_interaction(key):
            return "gesture"
    except Exception:
        if key in {
            "swipe",
            "drag_and_drop",
            "pinch_zoom",
            "pull_to_refresh",
            "long_press",
        }:
            return "gesture"
    if key in _HOVER_PROOF_FILTER_KEYS:
        return "hover"
    if key in _SCROLL_PROOF_FILTER_KEYS:
        return "scroll"
    if key in _SEARCH_PROOF_FILTER_KEYS:
        return "search"
    if key in _FORM_PROOF_FILTER_KEYS:
        return "form"
    if key in _VIDEO_PROOF_FILTER_KEYS:
        return "video"
    return "click"


def _is_auth_click_proof_row(row: Mapping[str, Any]) -> bool:
    filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
    if filter_key in _AUTH_CLICK_PROOF_FILTER_KEYS:
        return True
    scenario_id = str(row.get("scenario_id") or "").strip().lower()
    if scenario_id in _AUTH_CLICK_PROOF_SCENARIO_IDS:
        return True
    if "authentication" in str(row.get("category") or "").strip().lower():
        return True
    if scenario_id.startswith("cdp_launch_") and any(
        token in scenario_id
        for token in (
            "login",
            "signup",
            "password_toggle",
            "otp_verification",
            "forgot_password",
            "social_login",
        )
    ):
        return True
    return False


def resolve_proof_driver_key(
    row: Mapping[str, Any],
    *,
    proof_driver_key: Optional[str] = None,
) -> str:
    """Resolve the proof driver key from row fields or coarse bucket."""
    # Auth inject heals must click (submit/toggle), never Form focus proof.
    if _is_auth_click_proof_row(row):
        return "click"
    # Gesture inject listens for real swipe/drag — Hover/Click proof never fires it.
    if _is_gesture_proof_row(row):
        return "gesture"
    from_filter = _driver_key_from_filter_key(filter_key_from_heal_row(row))
    if from_filter:
        return from_filter

    explicit = str(proof_driver_key or row.get("proof_driver_key") or "").strip().lower()
    if explicit in PROOF_DRIVER_KEYS:
        return explicit
    coarse = str(row.get("coarse_bucket") or row.get("interaction_type") or "").strip()
    mapped = _COARSE_BUCKET_TO_DRIVER_KEY.get(coarse)
    if mapped:
        return mapped
    lowered = coarse.lower().replace(" ", "_")
    if lowered in PROOF_DRIVER_KEYS:
        return lowered
    return "click"


def get_proof_driver_key_for_row(row: Mapping[str, Any]) -> str:
    """Resolve proof driver key via interaction profile when possible."""
    if _is_auth_click_proof_row(row):
        return "click"
    if _is_gesture_proof_row(row):
        return "gesture"
    from_filter = _driver_key_from_filter_key(filter_key_from_heal_row(row))
    if from_filter:
        return from_filter
    try:
        profile = get_profile_for_row(row)
        return profile.proof_driver_key
    except (KeyError, ValueError):
        return resolve_proof_driver_key(row)


def get_interaction_script(driver_key: str) -> InteractionFn:
    """Return the Playwright interaction function for a proof driver key."""
    key = str(driver_key or "").strip().lower()
    script = _DRIVER_REGISTRY.get(key)
    if script is None:
        raise KeyError(f"Unknown proof driver key: {driver_key!r}")
    return script


async def perform_proof_interaction(
    page: Any,
    driver_key: str,
    context: Dict[str, Any],
    *,
    negative_control: bool = False,
) -> None:
    """Run the bucket-specific interaction (or neutral action for negative control)."""
    if negative_control:
        await neutral_scroll_interaction(page, context)
        return
    ctx = dict(context) if isinstance(context, dict) else {}
    filter_key = filter_key_from_heal_row(ctx)
    if filter_key and not str(ctx.get("interaction_filter_key") or "").strip():
        ctx["interaction_filter_key"] = filter_key
    if _is_gesture_proof_row(ctx):
        driver_key = "gesture"
    else:
        from_filter = _driver_key_from_filter_key(filter_key)
        if from_filter:
            driver_key = from_filter
    script = get_interaction_script(driver_key)
    await script(page, ctx)


__all__ = [
    "PROOF_DRIVER_KEYS",
    "filter_key_from_heal_row",
    "get_interaction_script",
    "get_proof_driver_key_for_row",
    "perform_proof_interaction",
    "resolve_proof_driver_key",
]
