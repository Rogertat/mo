"""Legacy click filter key aliases shared across audit scope, UI, and discovery."""

from __future__ import annotations

from typing import Optional


def normalize_legacy_click_filter_key(key: Optional[str]) -> Optional[str]:
    """Map deprecated scope keys to their canonical filter keys."""
    normalized = str(key or "").strip().lower()
    if normalized == "cta":
        return "button_click"
    if normalized == "category_selection":
        return "filters"
    if normalized in {"modal_interaction", "alert_popup"}:
        return "popup"
    return normalized or None
