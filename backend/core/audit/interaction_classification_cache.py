"""Per-URL session cache for interaction_filter_key resolution."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Optional


def build_classification_cache_key(
    scenario_id: str,
    element_metadata: Optional[Dict[str, Any]],
) -> str:
    meta = dict(element_metadata or {})
    payload = {
        "scenario_id": str(scenario_id or "").strip().lower(),
        "link_kind": str(meta.get("link_kind") or "").strip().lower(),
        "interaction_kind": str(meta.get("interaction_kind") or "").strip().lower(),
        "placement_id": str(meta.get("placement_id") or "").strip().lower(),
        "nav_role": str(meta.get("nav_role") or "").strip().lower(),
        "selector": str(
            meta.get("selector") or meta.get("control_selector") or ""
        ).strip(),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


class InteractionClassificationCache:
    """Cache resolve_filter_key results for one audit URL session."""

    def __init__(self) -> None:
        self._values: Dict[str, Optional[str]] = {}

    def get(self, key: str) -> Optional[str]:
        if key not in self._values:
            return None
        return self._values[key]

    def set(self, key: str, value: Optional[str]) -> None:
        self._values[key] = value

    def resolve(
        self,
        filters,
        scenario_id: str,
        element_metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        key = build_classification_cache_key(scenario_id, element_metadata)
        if key in self._values:
            return self._values[key]
        resolved = filters.resolve_filter_key(scenario_id, element_metadata)
        self._values[key] = resolved
        return resolved

    @property
    def size(self) -> int:
        return len(self._values)
