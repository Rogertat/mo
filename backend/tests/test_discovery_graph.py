"""Tests for discovery graph region grouping."""

from services.interaction_discovery.discovery_graph import (
    build_discovery_graph,
    build_region_path,
    region_path_from_discovery,
)
from services.interaction_discovery.models import RawInteractionCandidate


def test_build_region_path_header_phone():
    candidate = RawInteractionCandidate(
        element={"placement_id": "header_nav"},
        element_metadata={"link_kind": "tel", "placement_id": "header_nav"},
        discovery_source="link_collector",
    )
    assert build_region_path(candidate) == ["header_nav", "tel_links"]


def test_build_region_path_form_defaults_body():
    candidate = RawInteractionCandidate(
        element={},
        element_metadata={"interaction_kind": "form"},
        discovery_source="form_collector",
    )
    assert build_region_path(candidate) == ["form", "body"]


def test_build_discovery_graph_groups_by_region_and_child():
    discoveries = [
        {
            "discovery_id": "aaa",
            "region_path": ["header_nav", "tel_links"],
            "element_metadata": {},
            "element": {},
            "discovery_source": "link_collector",
        },
        {
            "discovery_id": "bbb",
            "region_path": ["footer"],
            "element_metadata": {},
            "element": {},
            "discovery_source": "link_collector",
        },
        {
            "discovery_id": "ccc",
            "element_metadata": {"placement_id": "hero_banner"},
            "element": {"placement_id": "hero_banner"},
            "discovery_source": "button_collector",
        },
    ]

    graph = build_discovery_graph(discoveries)

    assert "aaa" in graph["regions"]["header_nav"]["interactions"]
    assert "aaa" in graph["regions"]["header_nav"]["children"]["tel_links"]["interactions"]
    assert "bbb" in graph["regions"]["footer"]["interactions"]
    assert "ccc" in graph["regions"]["hero_banner"]["interactions"]


def test_region_path_from_discovery_rebuilds_when_missing():
    item = {
        "discovery_id": "xyz",
        "element_metadata": {"interaction_kind": "search"},
        "element": {},
        "discovery_source": "search_collector",
    }
    assert region_path_from_discovery(item) == ["search", "body"]
