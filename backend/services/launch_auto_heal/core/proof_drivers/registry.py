"""Registry mapping proof_driver_key → Playwright interaction scripts."""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, Mapping, Optional

from services.launch_auto_heal.core.proof_drivers.scripts import (
    click_interaction,
    form_interaction,
    hover_interaction,
    neutral_scroll_interaction,
    page_load_interaction,
    scroll_interaction,
    search_interaction,
    video_interaction,
)
from services.launch_auto_heal.interactions.registry import get_profile_for_row

InteractionFn = Callable[[Any, Dict[str, Any]], Awaitable[None]]

PROOF_DRIVER_KEYS = frozenset(
    {"page_load", "click", "scroll", "search", "form", "hover", "video"}
)

_COARSE_BUCKET_TO_DRIVER_KEY: Dict[str, str] = {
    "Page Load": "page_load",
    "Click": "click",
    "Scroll": "scroll",
    "Search": "search",
    "Form": "form",
    "Hover": "hover",
    "Video": "video",
}

_DRIVER_REGISTRY: Dict[str, InteractionFn] = {
    "page_load": page_load_interaction,
    "click": click_interaction,
    "scroll": scroll_interaction,
    "search": search_interaction,
    "form": form_interaction,
    "hover": hover_interaction,
    "video": video_interaction,
}


def resolve_proof_driver_key(
    row: Mapping[str, Any],
    *,
    proof_driver_key: Optional[str] = None,
) -> str:
    """Resolve the proof driver key from row fields or coarse bucket."""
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
    script = get_interaction_script(driver_key)
    await script(page, context)


__all__ = [
    "PROOF_DRIVER_KEYS",
    "get_interaction_script",
    "get_proof_driver_key_for_row",
    "perform_proof_interaction",
    "resolve_proof_driver_key",
]
