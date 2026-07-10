"""Legacy click filter key aliases shared across audit scope, UI, and discovery."""

from __future__ import annotations

from typing import Optional


def normalize_legacy_click_filter_key(key: Optional[str]) -> Optional[str]:
    """Map deprecated ``cta`` to ``button_click`` for scope, UI, and contracts."""
    normalized = str(key or "").strip().lower()
    if normalized == "cta":
        return "button_click"
    return normalized or None
