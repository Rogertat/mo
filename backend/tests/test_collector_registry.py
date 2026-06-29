"""Tests for plugin collector registry."""

from services.interaction_discovery.collector_registry import (
    COLLECTOR_REGISTRY,
    DEFAULT_COLLECTOR_ORDER,
    collectors_for_names,
)


def test_default_registry_has_four_collectors():
    assert set(COLLECTOR_REGISTRY.keys()) == {"link", "button", "form", "search"}
    assert list(DEFAULT_COLLECTOR_ORDER) == ["link", "button", "form", "search"]


def test_collectors_for_names_respects_order_and_unknown():
    names = collectors_for_names(["form", "missing", "link"])
    assert [collector.name for collector in names] == ["form", "link"]
