"""Phase 2 — interaction classifier precedence (click must not flip to hover)."""

from __future__ import annotations

import pytest

from core.audit.interaction_filter_defaults import clear_interaction_registry_cache
from core.audit.interaction_filter_service import sync_registry_audit_interaction_filters
from core.interaction.discovery.classifier import (
    classify_interaction,
    should_skip_hover_in_cta_prober,
)
from core.interaction.discovery.gtm_click_segregation import (
    _matches,
    class_has_dropdown_pattern,
)
from tests.support.detection_fixtures import load_element


@pytest.fixture(autouse=True)
def _sync_registry_interaction_filters():
    clear_interaction_registry_cache()
    sync_registry_audit_interaction_filters()


def test_bootstrap_dropdown_toggle_cta_is_click():
    meta = load_element("cta_bootstrap_dropdown_toggle")
    key, conf, signals = classify_interaction(meta)
    assert key == "button_click"
    assert key != "hover_dropdown"
    assert signals.get("rule") != "dropdown_class" or conf <= 0.6


def test_cta_inside_dropdown_container_is_click():
    meta = load_element("cta_inside_dropdown_container")
    key, _, signals = classify_interaction(meta)
    assert key in {"button_click", "text_link"}
    assert key != "hover_dropdown"
    assert "dropdown" in str(meta.get("parent_container") or "").lower()


def test_aria_haspopup_alone_does_not_flip_click():
    meta = load_element("button_aria_haspopup")
    key, _, _ = classify_interaction(meta)
    assert key == "button_click"
    assert key != "hover_dropdown"


def test_true_hover_dropdown_still_hover():
    meta = load_element("true_hover_dropdown")
    key, conf, signals = classify_interaction(meta)
    assert key == "hover_dropdown"
    assert conf >= 0.8
    assert signals.get("positive_hover_signal") is True or signals.get("rule") in {
        "explicit_interaction_kind",
        "interaction_kind_filter_key",
        "hover_dropdown",
    }


def test_hamburger_menu_toggle_classification():
    meta = load_element("hamburger_menu_toggle")
    key, conf, signals = classify_interaction(meta)
    assert key == "hover_dropdown"
    assert conf >= 0.8
    assert should_skip_hover_in_cta_prober(key, signals) is True


def test_registry_resolution_precedes_heuristics():
    meta = {
        "tag": "a",
        "class": "btn dropdown-toggle",
        "link_kind": "text_link",
        "href": "https://example.com/plans",
        "placement_id": "body",
        "text": "Plans",
    }
    key, conf, signals = classify_interaction(meta)
    assert key == "text_link"
    assert conf >= 0.95
    assert signals["rule"] == "link_kind_filter_key"


def test_heuristic_confidence_capped():
    meta = {
        "tag": "div",
        "class": "site-search-panel",
        "placement_id": "header_nav",
    }
    key, conf, signals = classify_interaction(meta)
    assert key == "search"
    assert conf <= 0.6
    assert signals["rule"] == "search_class"


def test_word_boundary_matching():
    haystack = "advanced-nav-toggle-wrapper"
    assert _matches(("nav-toggle",), haystack) is False
    assert class_has_dropdown_pattern("btn dropdown-toggle") is True
    assert class_has_dropdown_pattern("advanced-nav-toggle-wrapper") is False
