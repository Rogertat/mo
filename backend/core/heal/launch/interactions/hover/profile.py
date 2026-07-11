"""Hover heal profile — hover subtypes and gesture bucket."""

from __future__ import annotations

from core.heal.launch.interactions.base import BUCKET_FOLDER_TO_COARSE
from core.heal.launch.interactions.registry import get_profile_by_bucket

BUCKET = BUCKET_FOLDER_TO_COARSE["hover"]


def get_profile():
    return get_profile_by_bucket(BUCKET)
