from services.tracking_blueprint_defaults import (
    PLATFORM_ADOBE_LAUNCH,
    default_tracking_blueprint_rows,
)
from services.tracking_blueprint_models import TrackingBlueprint, TrackingBlueprintRegistry


class _Row:
    def __init__(self, data: dict):
        for key, value in data.items():
            setattr(self, key, value)


def test_default_seed_has_fifteen_adobe_launch_blueprints():
    rows = default_tracking_blueprint_rows()
    launch_rows = [row for row in rows if row["platform"] == PLATFORM_ADOBE_LAUNCH]
    assert len(launch_rows) == 15
    assert all(row["platform"] == PLATFORM_ADOBE_LAUNCH for row in launch_rows)
    keys = {row["interaction_filter_key"] for row in launch_rows}
    assert keys == {
        "cta",
        "text_link",
        "logo_home",
        "click_phone",
        "click_whatsapp",
        "click_to_top",
        "hero_banner",
        "popup",
        "dropdown",
        "location",
        "form",
        "search",
        "scroll",
        "hover",
        "page_load",
    }


def test_default_seed_includes_gtm_and_aep_platforms():
    rows = default_tracking_blueprint_rows()
    platforms = {row["platform"] for row in rows}
    assert PLATFORM_ADOBE_LAUNCH in platforms
    assert "gtm" in platforms
    assert "aep_websdk" in platforms
    assert len(rows) == 45
    gtm_phone = next(
        row for row in rows if row["interaction_filter_key"] == "click_phone" and row["platform"] == "gtm"
    )
    assert gtm_phone["datalayer_event_name"] == "cta_click"
    assert gtm_phone["beacon_type"] is None


def test_click_phone_blueprint_fields():
    rows = {
        row["interaction_filter_key"]: row
        for row in default_tracking_blueprint_rows()
        if row["platform"] == PLATFORM_ADOBE_LAUNCH
    }
    phone = rows["click_phone"]
    assert phone["datalayer_event_name"] == "internalcampaignClick"
    assert phone["beacon_type"] == "link"
    assert phone["scenario_id"] == "click_to_phone_tracking"
    assert phone["field_bindings"]["category"] == "literal:Phone Click"


def test_registry_get_blueprint():
    rows = [_Row(row) for row in default_tracking_blueprint_rows()]
    registry = TrackingBlueprintRegistry.from_rows(rows)
    blueprint = registry.get_blueprint("click_whatsapp", PLATFORM_ADOBE_LAUNCH)
    assert blueprint is not None
    assert blueprint.label == "Click to WhatsApp"
    assert registry.get_blueprint("missing_key", PLATFORM_ADOBE_LAUNCH) is None


def test_blueprint_api_round_trip():
    rows = [
        _Row(row)
        for row in default_tracking_blueprint_rows()
        if row["platform"] == PLATFORM_ADOBE_LAUNCH
    ]
    original = TrackingBlueprintRegistry.from_rows(rows)
    api_payload = original.to_api_dict()
    restored = TrackingBlueprintRegistry.from_api_dict(api_payload)
    assert len(restored.blueprints) == 15
    phone = restored.get_blueprint("click_phone", PLATFORM_ADOBE_LAUNCH)
    assert phone is not None
    assert phone.datalayer_event_name == "internalcampaignClick"


def test_blueprint_from_api_dict_nested_contract():
    item = {
        "interaction_filter_key": "cta",
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": "CTA Click",
        "coarse_interaction": "Click",
        "contract": {
            "datalayer_event_name": "internalcampaignClick",
            "datalayer_root": "internalCampaign",
            "event_trigger_type": "click",
            "beacon_type": "link",
            "required_fields": ["ctatext"],
            "field_bindings": {"ctatext": "element.text"},
        },
        "heal": {"scenario_id": "button_click_tracking", "issue_types": ["Button / CTA"]},
    }
    blueprint = TrackingBlueprint.from_api_dict(item)
    assert blueprint.datalayer_event_name == "internalcampaignClick"
    assert blueprint.scenario_id == "button_click_tracking"
