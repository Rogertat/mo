"""Helpers to normalize accessible/inaccessible frame metadata for CDP inventory."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List


def normalize_frame_tree(frames: Iterable[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    accessible: List[Dict[str, Any]] = []
    limitations: List[Dict[str, Any]] = []
    for frame in frames:
        item = {
            "frame_id": str(frame.get("frame_id") or ""),
            "url": str(frame.get("url") or ""),
            "path": list(frame.get("path") or []),
        }
        if frame.get("accessible", True):
            accessible.append(item)
        else:
            item["reason"] = str(frame.get("reason") or "inaccessible_frame")
            limitations.append(item)
    return {"accessible_frames": accessible, "limitations": limitations}
