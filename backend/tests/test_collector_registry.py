"""Tests for plugin collector registry."""

from services.interaction_discovery.collector_registry import (
    COLLECTOR_REGISTRY,
    DEFAULT_COLLECTOR_ORDER,
    collectors_for_names,
)


def test_default_registry_collectors():
    # Updated after the develop merge added 3 collectors (image_link, hover_subtype, scroll_signal)
    # to the registry/order — the old test still asserted the original 4 and broke.
    assert set(COLLECTOR_REGISTRY.keys()) == {
        "link", "button", "form", "search", "image_link", "hover_subtype", "scroll_signal"
    }
    assert list(DEFAULT_COLLECTOR_ORDER) == [
        "link", "button", "image_link", "hover_subtype", "scroll_signal", "form", "search"
    ]


def test_collectors_for_names_respects_order_and_unknown():
    names = collectors_for_names(["form", "missing", "link"])
    assert [collector.name for collector in names] == ["form", "link"]
