"""Registry mapping proof_driver_key → Playwright interaction scripts."""

from __future__ import annotations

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
            "otp",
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
    if _is_gesture_proof_row(context if isinstance(context, dict) else {}):
        driver_key = "gesture"
    script = get_interaction_script(driver_key)
    await script(page, context)


__all__ = [
    "PROOF_DRIVER_KEYS",
    "get_interaction_script",
    "get_proof_driver_key_for_row",
    "perform_proof_interaction",
    "resolve_proof_driver_key",
]
