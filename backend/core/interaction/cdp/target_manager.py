"""Helpers to describe popup/new-tab target changes for CDP actions."""

from __future__ import annotations

from typing import Any, Dict, Iterable, Set


def snapshot_target_ids(targets: Iterable[Dict[str, Any]]) -> Set[str]:
    return {
        str(target.get("target_id") or "").strip()
        for target in targets
        if str(target.get("target_id") or "").strip()
    }


def detect_new_targets(before: Iterable[Dict[str, Any]], after: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    before_ids = snapshot_target_ids(before)
    new_targets = [
        target
        for target in after
        if str(target.get("target_id") or "").strip() not in before_ids
    ]
    return {
        "new_target_count": len(new_targets),
        "new_targets": new_targets,
        "popup_opened": len(new_targets) > 0,
    }
