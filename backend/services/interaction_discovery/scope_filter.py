"""Filter discovered interactions by interaction_scope."""

from __future__ import annotations

from typing import List, Optional, Sequence

from services.interaction_discovery.models import DiscoveredInteraction


def filter_discoveries_by_scope(
    discoveries: Sequence[DiscoveredInteraction],
    interaction_scope: Optional[Sequence[str]],
) -> List[DiscoveredInteraction]:
    if not interaction_scope:
        return list(discoveries)

    allowed = {str(key).strip() for key in interaction_scope if str(key).strip()}
    if not allowed:
        return list(discoveries)

    filtered: List[DiscoveredInteraction] = []
    for item in discoveries:
        key = item.interaction_filter_key
        if key and key in allowed:
            filtered.append(item)
    return filtered
