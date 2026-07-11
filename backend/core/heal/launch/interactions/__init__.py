"""Interaction heal profiles for Adobe Launch Auto-Heal."""

from core.heal.launch.interactions.base import (
    COARSE_BUCKETS,
    InteractionHealProfile,
)
from core.heal.launch.interactions.registry import (
    derive_coarse_bucket,
    get_profile_by_bucket,
    get_profile_for_row,
    list_coarse_buckets,
)

__all__ = [
    "COARSE_BUCKETS",
    "InteractionHealProfile",
    "derive_coarse_bucket",
    "get_profile_by_bucket",
    "get_profile_for_row",
    "list_coarse_buckets",
]
