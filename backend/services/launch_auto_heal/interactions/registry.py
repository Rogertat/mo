"""Load and resolve interaction heal profiles from config."""

from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from services.launch_auto_heal.core.scenario_registry import derive_interaction_type
from services.launch_auto_heal.interactions.base import (
    COARSE_BUCKETS,
    InteractionHealProfile,
)

logger = logging.getLogger(__name__)

_CONFIG_FILENAME = "interaction_profiles.json"


def _config_path() -> Path:
    return Path(__file__).resolve().parent.parent / "config" / _CONFIG_FILENAME


@lru_cache(maxsize=1)
def load_profiles_config() -> Dict[str, Any]:
    """Load and validate ``interaction_profiles.json``."""
    path = _config_path()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path} must contain a JSON object")
    profiles = raw.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError(f"{path} must define a non-empty 'profiles' object")
    for bucket in COARSE_BUCKETS:
        if bucket not in profiles:
            raise ValueError(f"Missing profile for coarse bucket '{bucket}' in {path}")
    return raw


def clear_profiles_cache() -> None:
    """Reset cached config (for tests)."""
    load_profiles_config.cache_clear()
    _profiles_by_bucket.cache_clear()


@lru_cache(maxsize=1)
def _profiles_by_bucket() -> Dict[str, InteractionHealProfile]:
    config = load_profiles_config()
    profiles_raw = config.get("profiles") or {}
    return {
        str(bucket): InteractionHealProfile.from_config_dict(entry)
        for bucket, entry in profiles_raw.items()
        if isinstance(entry, dict)
    }


def list_coarse_buckets() -> list[str]:
    """Return sorted coarse heal bucket names."""
    return sorted(_profiles_by_bucket().keys())


def get_profile_by_bucket(coarse_bucket: str) -> InteractionHealProfile:
    """Return the profile for a coarse heal bucket label."""
    key = str(coarse_bucket or "").strip()
    profiles = _profiles_by_bucket()
    profile = profiles.get(key)
    if profile is None:
        raise KeyError(f"Unknown coarse heal bucket: {key!r}")
    return profile


def derive_coarse_bucket(row: Mapping[str, Any]) -> str:
    """Classify a heal row into a coarse bucket via scenario registry."""
    return derive_interaction_type(dict(row))


def get_profile_for_row(row: Mapping[str, Any]) -> InteractionHealProfile:
    """Resolve the heal profile for an audit/heal row dict."""
    bucket = derive_coarse_bucket(row)
    profile = get_profile_by_bucket(bucket)
    logger.debug(
        "Resolved heal profile coarse_bucket=%s proof_driver=%s scenario_id=%s",
        profile.coarse_bucket,
        profile.proof_driver_key,
        row.get("scenario_id"),
    )
    return profile


def heal_row_dict(
    *,
    scenario_id: str,
    row_key: str = "",
    category: str = "",
    interaction_filter_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a minimal row dict for profile resolution."""
    row: Dict[str, Any] = {
        "scenario_id": scenario_id,
        "category": category,
        "row_key": row_key,
    }
    if interaction_filter_key is not None:
        row["interaction_filter_key"] = interaction_filter_key
    return row


__all__ = [
    "clear_profiles_cache",
    "derive_coarse_bucket",
    "get_profile_by_bucket",
    "get_profile_for_row",
    "heal_row_dict",
    "list_coarse_buckets",
    "load_profiles_config",
]
