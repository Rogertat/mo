"""Tests for per-session interaction classification cache."""

from services.audit_interaction_classification_cache import (
    InteractionClassificationCache,
    build_classification_cache_key,
)


class _StubFilters:
    def __init__(self):
        self.calls = 0

    def resolve_filter_key(self, scenario_id, element_metadata):
        self.calls += 1
        meta = element_metadata or {}
        if meta.get("link_kind") == "tel":
            return "phone_click"
        return "cta_click"


def test_build_classification_cache_key_is_stable():
    key_a = build_classification_cache_key(
        "button_click",
        {"link_kind": "tel", "selector": "#call"},
    )
    key_b = build_classification_cache_key(
        "button_click",
        {"link_kind": "tel", "selector": "#call"},
    )
    assert key_a == key_b
    assert len(key_a) == 32


def test_classification_cache_deduplicates_resolve():
    filters = _StubFilters()
    cache = InteractionClassificationCache()
    meta = {"link_kind": "tel", "selector": "#call"}

    first = cache.resolve(filters, "button_click", meta)
    second = cache.resolve(filters, "button_click", meta)

    assert first == "phone_click"
    assert second == "phone_click"
    assert filters.calls == 1
    assert cache.size == 1


def test_classification_cache_different_metadata_separate_entries():
    filters = _StubFilters()
    cache = InteractionClassificationCache()

    cache.resolve(filters, "button_click", {"link_kind": "tel"})
    cache.resolve(filters, "button_click", {"link_kind": "whatsapp"})

    assert filters.calls == 2
    assert cache.size == 2
