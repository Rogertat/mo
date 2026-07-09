"""Scroll heal profile — depth, horizontal, infinite, sticky, parallax."""

from __future__ import annotations

from core.launch_auto_heal.interactions.base import BUCKET_FOLDER_TO_COARSE
from core.launch_auto_heal.interactions.registry import get_profile_by_bucket

BUCKET = BUCKET_FOLDER_TO_COARSE["scroll"]


def get_profile():
    return get_profile_by_bucket(BUCKET)
