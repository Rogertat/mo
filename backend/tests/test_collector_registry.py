"""Tests for plugin collector registry."""

from core.interaction.discovery.collector_registry import (
    COLLECTOR_REGISTRY,
    DEFAULT_COLLECTOR_ORDER,
    collector_names_for_scope,
    collectors_for_names,
    collectors_for_scope,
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


def test_collector_names_for_scope_skips_unselected_collectors():
    # Mirrors the scoped audit from interaction detail logs: CTA + image/click_to_top
    # selected, but form / search / hover / scroll not selected.
    names = collector_names_for_scope(
        [
            "button_click",
            "text_link",
            "logo_home",
            "click_phone",
            "click_whatsapp",
            "click_to_top",
            "card_click",
            "image_click",
            "page_load",
        ]
    )
    assert names == ["link", "button", "image_link"]


def test_collector_names_for_scope_unscoped_runs_all():
    assert collector_names_for_scope(None) is None
    assert collector_names_for_scope([]) is None


def test_collector_names_for_scope_form_and_search_only():
    assert collector_names_for_scope(["form_submit", "internal_search"]) == [
        "form",
        "search",
    ]


def test_collectors_for_names_none_runs_all_but_empty_runs_none():
    assert [c.name for c in collectors_for_names(None)] == list(DEFAULT_COLLECTOR_ORDER)
    assert collectors_for_names([]) == []


def test_page_load_only_scope_runs_no_collectors():
    # Infrastructure-only scope (e.g. page_load) needs no DOM collectors; the
    # empty selection must not fall back to running every collector.
    assert collector_names_for_scope(["page_load"]) == []
    assert collectors_for_scope(["page_load"]) == []
