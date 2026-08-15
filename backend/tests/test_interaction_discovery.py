import pytest

from core.audit.interaction_filter_defaults import clear_interaction_registry_cache
from core.audit.interaction_filter_service import sync_registry_audit_interaction_filters
from core.interaction.discovery.classifier import classify_interaction
from core.interaction.discovery.discovery_engine import (
    build_discovery_id,
    candidates_to_discoveries,
    normalize_discovery_mode,
)
from core.interaction.discovery.models import RawInteractionCandidate
from core.interaction.discovery.scope_filter import filter_discoveries_by_scope
from core.contract.blueprint.defaults import PLATFORM_ADOBE_LAUNCH, default_tracking_blueprint_rows
from core.contract.blueprint.models import TrackingBlueprint


@pytest.fixture(autouse=True)
def _sync_registry_interaction_filters():
    clear_interaction_registry_cache()
    sync_registry_audit_interaction_filters()


def test_normalize_discovery_mode_valid_values():
    assert normalize_discovery_mode("off") == "off"
    assert normalize_discovery_mode("inventory_only") == "inventory_only"
    assert normalize_discovery_mode("prescriptive") == "prescriptive"


def test_classify_click_phone_from_link_kind():
    key, confidence, signals = classify_interaction({"link_kind": "tel", "control_label": "Call Us"})
    assert key == "click_phone"
    assert confidence > 0.9
    assert signals["rule"] == "link_kind_filter_key"


def test_classify_generic_body_element_unclassified():
    key, confidence, signals = classify_interaction({"placement_id": "body"})
    assert key is None
    assert confidence == 0.0
    assert signals["reason"] == "no_matching_rule"


def test_classify_button_element_via_segregation():
    key, confidence, signals = classify_interaction(
        {
            "tag": "button",
            "class": "btn btn-primary",
            "control_label": "Submit",
            "placement_id": "body",
        }
    )
    assert key == "button_click"
    assert confidence > 0.7


def test_classify_nav_dropdown_toggle_from_interaction_kind():
    key, confidence, signals = classify_interaction(
        {
            "placement_id": "header_nav",
            "interaction_kind": "hover_dropdown",
            "control_label": "Products",
        }
    )
    assert key == "hover_dropdown"
    assert confidence > 0.9
    assert signals["rule"] == "interaction_kind_filter_key"
    assert signals.get("positive_hover_signal") is True


def test_classify_search_toggle_from_interaction_kind():
    key, confidence, signals = classify_interaction(
        {
            "placement_id": "header_nav",
            "interaction_kind": "search",
            "control_label": "Open search",
        }
    )
    assert key == "search"
    assert confidence >= 0.9
    assert signals["rule"] == "interaction_kind_filter_key"


def test_classify_form_and_search_kinds():
    form_key, _, _ = classify_interaction({"interaction_kind": "form"})
    search_key, _, _ = classify_interaction({"interaction_kind": "search"})
    assert form_key == "form"
    assert search_key == "search"


def test_classify_card_click_from_placement():
    key, confidence, signals = classify_interaction(
        {"placement_id": "card_listing", "control_label": "Learn more"}
    )
    assert key == "card_click"
    assert confidence > 0.8
    assert signals["rule"] == "placement_filter_key"


def test_classify_image_click_from_link_kind():
    key, confidence, _ = classify_interaction(
        {"link_kind": "image_click", "interaction_kind": "image_click"}
    )
    assert key == "image_click"
    assert confidence > 0.9


def test_classify_hover_and_scroll_subtypes():
    hover_key, _, _ = classify_interaction({"interaction_kind": "hover_tooltip"})
    scroll_key, _, _ = classify_interaction({"interaction_kind": "infinite_scroll"})
    assert hover_key == "hover_tooltip"
    assert scroll_key == "infinite_scroll"


def test_build_discovery_id_is_stable():
    element = {"tag": "a", "selector": "a.tel", "href": "tel:+1", "text": "Call"}
    first = build_discovery_id("https://example.com", element)
    second = build_discovery_id("https://example.com", element)
    assert first == second
    assert len(first) == 32


def test_sibling_candidates_keep_distinct_discovery_ids():
    """Identical class/text siblings stay separate when unique selectors differ."""
    first = RawInteractionCandidate(
        element={
            "tag": "div",
            "text": "View Profile",
            "class": "team-card",
            "selector": "div.team-card:nth-of-type(1)",
            "selector_unique": True,
            "selector_source": "position",
        },
        element_metadata={
            "control_label": "View Profile",
            "selector": "div.team-card:nth-of-type(1)",
        },
        discovery_source="button_collector",
        classification_signals={"placement": "card_listing"},
    )
    second = RawInteractionCandidate(
        element={
            "tag": "div",
            "text": "View Profile",
            "class": "team-card",
            "selector": "div.team-card:nth-of-type(2)",
            "selector_unique": True,
            "selector_source": "position",
        },
        element_metadata={
            "control_label": "View Profile",
            "selector": "div.team-card:nth-of-type(2)",
        },
        discovery_source="button_collector",
        classification_signals={"placement": "card_listing"},
    )
    discoveries = candidates_to_discoveries(
        [first, second],
        page_url="https://example.com/about.html",
        platform="adobe_launch",
        include_contracts=False,
        session=None,
    )
    assert len(discoveries) == 2
    assert discoveries[0].discovery_id != discoveries[1].discovery_id


def test_candidates_to_discoveries_generates_contract_for_phone():
    class _Row:
        def __init__(self, data: dict):
            for key, value in data.items():
                setattr(self, key, value)

    rows = {
        (row["platform"], row["interaction_filter_key"]): row
        for row in default_tracking_blueprint_rows()
    }
    phone_blueprint = TrackingBlueprint.from_row(_Row(rows[(PLATFORM_ADOBE_LAUNCH, "click_phone")]))

    candidate = RawInteractionCandidate(
        element={"text": "Call Us", "href": "tel:+911234567890", "placement_id": "header_nav"},
        element_metadata={"link_kind": "tel", "control_label": "Call Us"},
        discovery_source="link_collector",
    )
    discoveries = candidates_to_discoveries(
        [candidate],
        page_url="https://example.com/",
        platform=PLATFORM_ADOBE_LAUNCH,
        include_contracts=False,
        session=None,
    )
    assert len(discoveries) == 1
    item = discoveries[0]
    assert item.interaction_filter_key == "click_phone"

    from core.contract.generator import generate_contract_from_blueprint

    contract = generate_contract_from_blueprint(phone_blueprint, candidate.element)
    # Blueprint defaults leave event name empty (site-crawled / no fallback).
    assert contract.datalayer_event_name == ""
    assert contract.expected_datalayer_push["clickInteraction"]["category"] == "Click to phone"


def test_filter_discoveries_by_scope():
    candidate_phone = RawInteractionCandidate(
        element={"text": "Call"},
        element_metadata={"link_kind": "tel"},
        discovery_source="link_collector",
    )
    candidate_form = RawInteractionCandidate(
        element={"text": "Lead form"},
        element_metadata={"interaction_kind": "form"},
        discovery_source="form_collector",
    )
    discoveries = candidates_to_discoveries(
        [candidate_phone, candidate_form],
        page_url="https://example.com/",
        platform=PLATFORM_ADOBE_LAUNCH,
        include_contracts=False,
        session=None,
    )
    scoped = filter_discoveries_by_scope(discoveries, ["click_phone"])
    assert len(scoped) == 1
    assert scoped[0].interaction_filter_key == "click_phone"
    assert scoped[0].region_path == ["links", "tel"]


def test_candidates_to_discoveries_sets_region_path():
    candidate = RawInteractionCandidate(
        element={"placement_id": "hero_banner", "text": "Shop"},
        element_metadata={"placement_id": "hero_banner"},
        discovery_source="button_collector",
    )
    discoveries = candidates_to_discoveries(
        [candidate],
        page_url="https://example.com/",
        platform="adobe_launch",
        include_contracts=False,
        session=None,
    )
    assert discoveries[0].region_path == ["hero_banner"]
    payload = discoveries[0].to_dict()
    assert payload["region_path"] == ["hero_banner"]
