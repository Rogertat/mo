"""Build hierarchical discovery graph from flat interaction inventory."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

from services.interaction_discovery.models import RawInteractionCandidate


def build_region_path(
    candidate: RawInteractionCandidate,
) -> List[str]:
    """Derive region_path[] from placement and interaction metadata."""
    meta = dict(candidate.element_metadata or {})
    element = dict(candidate.element or {})
    placement = str(
        meta.get("placement_id") or element.get("placement_id") or ""
    ).strip().lower()
    interaction_kind = str(meta.get("interaction_kind") or "").strip().lower()
    link_kind = str(meta.get("link_kind") or "").strip().lower()
    nav_role = str(meta.get("nav_role") or "").strip().lower()

    if interaction_kind == "form":
        return ["form", placement or "body"]
    if interaction_kind == "search":
        return ["search", placement or "body"]
    if placement == "header_nav":
        if nav_role:
            return ["header_nav", nav_role]
        if link_kind in ("tel", "whatsapp"):
            return ["header_nav", f"{link_kind}_links"]
        return ["header_nav"]
    if placement:
        return [placement]
    if link_kind:
        return ["links", link_kind]
    source = str(candidate.discovery_source or "").replace("_collector", "")
    return [source or "body"]


def region_path_from_discovery(item: Dict[str, Any]) -> List[str]:
    """Rebuild region_path from a serialized discovery dict."""
    existing = item.get("region_path")
    if isinstance(existing, list) and existing:
        return [str(part) for part in existing]

    meta = dict(item.get("element_metadata") or {})
    element = dict(item.get("element") or {})
    candidate = RawInteractionCandidate(
        element=element,
        element_metadata=meta,
        discovery_source=str(item.get("discovery_source") or ""),
    )
    return build_region_path(candidate)


def build_discovery_graph(
    discoveries: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Group discovery IDs by page region for UI/healing context."""
    regions: Dict[str, Any] = {}

    for item in discoveries:
        discovery_id = str(item.get("discovery_id") or "")
        if not discovery_id:
            continue

        path = region_path_from_discovery(item)
        region_key = path[0]
        bucket = regions.setdefault(
            region_key,
            {"interactions": [], "children": {}},
        )
        if discovery_id not in bucket["interactions"]:
            bucket["interactions"].append(discovery_id)

        if len(path) > 1:
            child_key = path[1]
            child_bucket = bucket["children"].setdefault(
                child_key,
                {"interactions": []},
            )
            if discovery_id not in child_bucket["interactions"]:
                child_bucket["interactions"].append(discovery_id)

    return {"regions": regions}
