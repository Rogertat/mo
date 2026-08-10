"""Category → Interaction hierarchy helpers for Interaction Management."""

from __future__ import annotations

from typing import Any, Dict, List


UNCATEGORIZED_KEY = "uncategorized"
UNCATEGORIZED_LABEL = "Uncategorized"

HIERARCHY_DESCRIPTION = (
    "Category → Interaction "
    "(e.g. Click Interactions → Button click, Phone, …)"
)

HIERARCHY_LEVELS = [
    {"key": "category", "name": "Category"},
    {"key": "interaction", "name": "Interaction"},
]


def category_identity(entry: Dict[str, Any]) -> tuple[str, str]:
    """Return ``(category_key, category_label)`` for an entry dict."""
    raw_category = str(entry.get("category") or "").strip()
    label = raw_category or UNCATEGORIZED_LABEL
    key = str(entry.get("category_key") or "").strip()
    if not key:
        if label == UNCATEGORIZED_LABEL:
            key = UNCATEGORIZED_KEY
        else:
            key = label.lower().replace(" ", "_")
    return key, label


def group_interactions_by_category(
    interactions: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Group flat entries into Category → Interaction hierarchy nodes."""
    buckets: Dict[str, Dict[str, Any]] = {}
    for entry in interactions:
        cat_key, cat_label = category_identity(entry)
        bucket = buckets.get(cat_key)
        if bucket is None:
            bucket = {
                "category": cat_label,
                "category_key": cat_key,
                "interactions": [],
                "interaction_count": 0,
                "active_count": 0,
            }
            buckets[cat_key] = bucket
        bucket["interactions"].append(entry)
        bucket["interaction_count"] += 1
        if entry.get("is_active"):
            bucket["active_count"] += 1

    categories = list(buckets.values())
    categories.sort(
        key=lambda item: (
            0 if item["category_key"] == UNCATEGORIZED_KEY else 1,
            str(item["category"]).lower(),
        )
    )
    for category in categories:
        category["interactions"].sort(
            key=lambda item: (
                int(item.get("sort_order") or 0),
                str(item.get("name") or "").lower(),
            )
        )
    return categories
