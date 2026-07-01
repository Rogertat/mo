"""Tests for navigation interaction probes."""

from services.audit_interaction_scope import (
    GATE_NAVIGATION_PROBE,
    InteractionScopeRunner,
    engine_gates_for_scope,
    scope_keys_include_gate,
)
from services.audit_diagnosis_capabilities import get_diagnosis_capabilities
from services.audit_interaction_filter_defaults import clear_interaction_registry_cache
from services.audit_interaction_filter_service import sync_registry_audit_interaction_filters
from services.interaction_probes.navigation_probe import (
    is_navigable_href,
    is_valid_anchor_href,
    navigation_subtype_keys_for_scope,
)

_NAVIGATION_KEYS = (
    "menu_navigation",
    "hamburger_menu",
    "breadcrumb_navigation",
    "pagination",
    "sidebar_navigation",
    "anchor_link_navigation",
)


def _sync_navigation_registry():
    clear_interaction_registry_cache()
    sync_registry_audit_interaction_filters()


def test_is_navigable_href_skips_non_http_links():
    assert is_navigable_href("/about")
    assert is_navigable_href("https://example.com/page")
    assert not is_navigable_href("")
    assert not is_navigable_href("#")
    assert not is_navigable_href("tel:+18005551212")
    assert not is_navigable_href("mailto:test@example.com")
    assert not is_navigable_href("javascript:void(0)")


def test_is_valid_anchor_href_excludes_back_to_top_and_spa_routes():
    assert is_valid_anchor_href("#section-1")
    assert is_valid_anchor_href("#features")
    assert not is_valid_anchor_href("#")
    assert not is_valid_anchor_href("#!")
    assert not is_valid_anchor_href("#/route")
    assert not is_valid_anchor_href("#top")
    assert not is_valid_anchor_href("#back-to-top")


def test_navigation_subtype_keys_for_scope_unrestricted():
    runner = InteractionScopeRunner(interaction_scope=None)
    keys = navigation_subtype_keys_for_scope(runner)
    assert "pagination" in keys
    assert "hamburger_menu" in keys
    assert len(keys) == 6


def test_navigation_subtype_keys_for_scope_filters_to_selected():
    runner = InteractionScopeRunner(interaction_scope=["pagination", "cta"])
    keys = navigation_subtype_keys_for_scope(runner)
    assert keys == {"pagination"}


def test_navigation_gate_in_scope_resolution():
    _sync_navigation_registry()
    assert scope_keys_include_gate(["pagination"], GATE_NAVIGATION_PROBE)
    gates = engine_gates_for_scope(["menu_navigation", "form"])
    assert GATE_NAVIGATION_PROBE in gates
    assert "form_tracking" in gates


def test_navigation_keys_are_diagnosis_supported():
    _sync_navigation_registry()
    caps = get_diagnosis_capabilities("launch")
    supported = set(caps.get("supported_interaction_keys") or [])
    for key in _NAVIGATION_KEYS:
        assert key in supported, key
