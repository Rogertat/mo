from core.contract.blueprint.defaults import PLATFORM_ADOBE_LAUNCH, default_tracking_blueprint_rows
from core.contract.blueprint.models import TrackingBlueprint, TrackingBlueprintRegistry
from core.contract.generator import (
    build_datalayer_push,
    generate_contract_from_blueprint,
    resolve_binding,
    resolve_field_bindings,
)


class _Row:
    def __init__(self, data: dict):
        for key, value in data.items():
            setattr(self, key, value)


def _phone_blueprint() -> TrackingBlueprint:
    rows = {
        (row["platform"], row["interaction_filter_key"]): row
        for row in default_tracking_blueprint_rows()
    }
    return TrackingBlueprint.from_row(_Row(rows[(PLATFORM_ADOBE_LAUNCH, "click_phone")]))


def test_resolve_binding_literal_and_element_text():
    element = {"text": "Call Us", "placement_id": "header_nav"}
    assert resolve_binding("literal:Click to phone", element) == "Click to phone"
    assert resolve_binding("element.text", element) == "Call Us"
    assert resolve_binding("element.placement_id", element) == "header_nav"


def test_resolve_field_bindings_click_phone():
    blueprint = _phone_blueprint()
    element = {"text": "Call Us", "placement_id": "header_nav"}
    resolved = resolve_field_bindings(blueprint, element)
    assert resolved["label"] == "Call Us"
    assert resolved["category"] == "Click to phone"
    assert resolved["placement"] == "header_nav"


def test_build_datalayer_push_click_phone():
    blueprint = _phone_blueprint()
    element = {"text": "Call Us", "placement_id": "header_nav"}
    resolved = resolve_field_bindings(blueprint, element)
    push = build_datalayer_push(blueprint, resolved)
    assert push["event"] == ""
    assert push["clickInteraction"]["category"] == "Click to phone"
    assert push["clickInteraction"]["label"] == "Call Us"


def test_generate_contract_from_blueprint():
    blueprint = _phone_blueprint()
    element = {
        "text": "Call Us",
        "href": "tel:+911234567890",
        "placement_id": "header_nav",
    }
    contract = generate_contract_from_blueprint(
        blueprint,
        element,
        discovery_id="test-discovery-id",
    )
    assert contract.interaction_filter_key == "click_phone"
    assert contract.platform == PLATFORM_ADOBE_LAUNCH
    assert contract.datalayer_event_name == ""
    assert contract.beacon_type == "link"
    assert contract.scenario_id == "click_to_phone_tracking"
    assert contract.discovery_id == "test-discovery-id"
    assert contract.expected_datalayer_push["clickInteraction"]["label"] == "Call Us"
    assert "clickInteraction.label" in contract.required_field_paths


def test_page_load_blueprint_uses_page_beacon():
    rows = {
        (row["platform"], row["interaction_filter_key"]): row
        for row in default_tracking_blueprint_rows()
    }
    blueprint = TrackingBlueprint.from_row(_Row(rows[(PLATFORM_ADOBE_LAUNCH, "page_load")]))
    contract = generate_contract_from_blueprint(blueprint, {})
    assert contract.beacon_type == "page"
    assert contract.datalayer_event_name == ""
    assert contract.event_trigger_type == "pageload"
