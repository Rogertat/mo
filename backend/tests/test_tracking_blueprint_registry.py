from core.contract.blueprint.catalog import extended_interaction_filter_keys
from core.contract.blueprint.defaults import (
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
    default_tracking_blueprint_rows,
)
from core.contract.blueprint.models import TrackingBlueprint, TrackingBlueprintRegistry


class _Row:
    def __init__(self, data: dict):
        for key, value in data.items():
            setattr(self, key, value)


def test_default_seed_platform_key_counts():
    """Current seed shape after the `cta` retirement (c4e7a745) and fix F2 (2026-07-12).

    - adobe_launch: 71 keys — the 70 registry keys plus a leftover legacy `cta` blueprint row
      (dormant; candidate for a future cleanup).
    - gtm: 68 unique keys over 71 rows (no gtm-specific rows for cta/hero_banner/popup).
    - aep_websdk: 67 keys — 70 registry keys + legacy `cta`, minus the 4 observe-only feedback
      keys whose AEP contract was removed on purpose (loading_indicators, progress_bars,
      success_messages, error_messages → legacy observed-tracking verdict).
    """
    rows = default_tracking_blueprint_rows()
    expected_keys = {PLATFORM_ADOBE_LAUNCH: 71, PLATFORM_GTM: 68, PLATFORM_AEP_WEBSDK: 67}
    for platform, expected in expected_keys.items():
        platform_rows = [row for row in rows if row["platform"] == platform]
        keys = {row["interaction_filter_key"] for row in platform_rows}
        assert len(keys) == expected, f"expected {expected} keys for {platform}, got {len(keys)}"
    aep_keys = {r["interaction_filter_key"] for r in rows if r["platform"] == PLATFORM_AEP_WEBSDK}
    for key in ("loading_indicators", "progress_bars", "success_messages", "error_messages"):
        assert key not in aep_keys, f"{key} must have no AEP contract (fix F2)"
    assert len(rows) == 209


def test_extended_catalog_covers_fifty_six_new_keys():
    extended = set(extended_interaction_filter_keys())
    assert len(extended) == 56
    assert "hover_animation" in extended
    assert "menu_navigation" in extended
    assert "login" in extended


def test_default_seed_includes_gtm_and_aep_platforms():
    rows = default_tracking_blueprint_rows()
    platforms = {row["platform"] for row in rows}
    assert PLATFORM_ADOBE_LAUNCH in platforms
    assert PLATFORM_GTM in platforms
    assert PLATFORM_AEP_WEBSDK in platforms
    gtm_phone = next(
        row for row in rows if row["interaction_filter_key"] == "click_phone" and row["platform"] == "gtm"
    )
    assert gtm_phone["datalayer_event_name"] == ""
    assert gtm_phone["beacon_type"] is None


def test_hover_animation_blueprint_exists_on_all_platforms():
    rows = default_tracking_blueprint_rows()
    for platform in (PLATFORM_ADOBE_LAUNCH, PLATFORM_GTM, PLATFORM_AEP_WEBSDK):
        match = next(
            row
            for row in rows
            if row["interaction_filter_key"] == "hover_animation" and row["platform"] == platform
        )
        assert match["scenario_id"] == "hover_animation_tracking"
        assert match["is_active"] is True


def test_click_phone_blueprint_fields():
    rows = {
        row["interaction_filter_key"]: row
        for row in default_tracking_blueprint_rows()
        if row["platform"] == PLATFORM_ADOBE_LAUNCH
    }
    phone = rows["click_phone"]
    assert phone["datalayer_event_name"] == ""
    assert phone["beacon_type"] == "link"
    assert phone["scenario_id"] == "click_to_phone_tracking"
    assert phone["field_bindings"]["category"] == "literal:Click to phone"


def test_gtm_auth_blueprint_has_click_shaped_event_name():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    login = rows[("login", PLATFORM_GTM)]
    assert login["datalayer_event_name"] == "login"
    assert login["event_trigger_type"] == "click"
    assert login["dimension_mappings"][0]["data_layer_path"] == "form_id"


def test_launch_auth_blueprint_has_click_shaped_event_name():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    login = rows[("login", PLATFORM_ADOBE_LAUNCH)]
    assert login["datalayer_event_name"] == "clickInteraction"
    assert login["event_trigger_type"] == "click"
    assert login["datalayer_root"] == "clickInteraction"
    assert login["field_bindings"]["category"] == "literal:Authentication"
    otp = rows[("otp_verification", PLATFORM_ADOBE_LAUNCH)]
    assert otp["datalayer_event_name"] == "clickInteraction"
    assert otp["event_trigger_type"] == "click"


def test_input_field_blueprints_use_change_inject_contracts():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    launch = rows[("text_input", PLATFORM_ADOBE_LAUNCH)]
    assert launch["datalayer_event_name"] == "fieldChange"
    assert launch["event_trigger_type"] == "change"
    assert launch["datalayer_root"] == "form"
    assert launch["scenario_id"] == "text_input_tracking"
    assert launch["issue_types"] == ["Input"]
    assert launch["field_bindings"]["category"] == "literal:Input"

    gtm = rows[("checkbox_selection", PLATFORM_GTM)]
    assert gtm["datalayer_event_name"] == "checkbox_selection"
    assert gtm["event_trigger_type"] == "change"
    assert gtm["scenario_id"] == "checkbox_selection_tracking"

    aep = rows[("file_upload", PLATFORM_AEP_WEBSDK)]
    assert aep["event_trigger_type"] == "change"
    assert aep["datalayer_event_name"] == "web.webinteraction.fileUpload"
    assert aep["scenario_id"] == "file_upload_tracking"


def test_selection_blueprints_use_click_and_change_inject_contracts():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    tabs_launch = rows[("tabs", PLATFORM_ADOBE_LAUNCH)]
    assert tabs_launch["datalayer_event_name"] == "clickInteraction"
    assert tabs_launch["event_trigger_type"] == "click"
    assert tabs_launch["field_bindings"]["category"] == "literal:Selection"

    filters_gtm = rows[("filters", PLATFORM_GTM)]
    assert filters_gtm["datalayer_event_name"] == "filters"
    assert filters_gtm["event_trigger_type"] == "click"

    sort_launch = rows[("sort_selection", PLATFORM_ADOBE_LAUNCH)]
    assert sort_launch["datalayer_event_name"] == "fieldChange"
    assert sort_launch["event_trigger_type"] == "change"
    assert sort_launch["field_bindings"]["category"] == "literal:Selection"

    multi_gtm = rows[("multi_select_dropdown", PLATFORM_GTM)]
    assert multi_gtm["datalayer_event_name"] == "multi_select_dropdown"
    assert multi_gtm["event_trigger_type"] == "change"


def test_navigation_blueprints_use_click_inject_contracts():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    menu_launch = rows[("menu_navigation", PLATFORM_ADOBE_LAUNCH)]
    assert menu_launch["datalayer_event_name"] == "clickInteraction"
    assert menu_launch["event_trigger_type"] == "click"
    assert menu_launch["field_bindings"]["category"] == "literal:Navigation"

    hamburger_gtm = rows[("hamburger_menu", PLATFORM_GTM)]
    assert hamburger_gtm["datalayer_event_name"] == "hamburger_menu"
    assert hamburger_gtm["event_trigger_type"] == "click"

    for key in (
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
    ):
        launch = rows[(key, PLATFORM_ADOBE_LAUNCH)]
        assert launch["datalayer_event_name"] == "clickInteraction"
        assert launch["event_trigger_type"] == "click"
        gtm = rows[(key, PLATFORM_GTM)]
        assert gtm["datalayer_event_name"] == key
        assert gtm["event_trigger_type"] == "click"


def test_popup_blueprints_use_click_inject_contracts():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    tooltip_launch = rows[("tooltip", PLATFORM_ADOBE_LAUNCH)]
    assert tooltip_launch["datalayer_event_name"] == "clickInteraction"
    assert tooltip_launch["event_trigger_type"] == "click"
    assert tooltip_launch["field_bindings"]["category"] == "literal:Popup"

    drawer_gtm = rows[("side_drawer", PLATFORM_GTM)]
    assert drawer_gtm["datalayer_event_name"] == "side_drawer"
    assert drawer_gtm["event_trigger_type"] == "click"

    overlay_launch = rows[("fullscreen_overlay", PLATFORM_ADOBE_LAUNCH)]
    assert overlay_launch["datalayer_event_name"] == "clickInteraction"
    assert overlay_launch["event_trigger_type"] == "click"
    overlay_aep = rows[("fullscreen_overlay", PLATFORM_AEP_WEBSDK)]
    assert overlay_aep["event_trigger_type"] == "viewport"
    assert "impression" in overlay_aep["datalayer_event_name"].lower()


def test_media_blueprints_use_click_inject_contracts():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    carousel = rows[("carousel_slider", PLATFORM_ADOBE_LAUNCH)]
    assert carousel["datalayer_event_name"] == "clickInteraction"
    assert carousel["event_trigger_type"] == "click"
    assert carousel["field_bindings"]["category"] == "literal:Media"

    video = rows[("video_play_pause", PLATFORM_ADOBE_LAUNCH)]
    assert video["datalayer_event_name"] == "clickInteraction"
    assert video["coarse_interaction"] == "Video"
    assert rows[("video_play_pause", PLATFORM_GTM)]["datalayer_event_name"] == "video_play_pause"

    for key in ("image_zoom", "lightbox_interaction", "gallery_interaction"):
        launch = rows[(key, PLATFORM_ADOBE_LAUNCH)]
        assert launch["datalayer_event_name"] == "clickInteraction"
        assert launch["event_trigger_type"] == "click"
        assert rows[(key, PLATFORM_GTM)]["datalayer_event_name"] == key


def test_feedback_blueprints_use_click_inject_contracts():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    toast = rows[("toast_notifications", PLATFORM_ADOBE_LAUNCH)]
    assert toast["datalayer_event_name"] == "clickInteraction"
    assert toast["event_trigger_type"] == "click"
    assert toast["field_bindings"]["category"] == "literal:Feedback"
    assert rows[("toast_notifications", PLATFORM_GTM)]["datalayer_event_name"] == "toast_notifications"
    assert ("toast_notifications", PLATFORM_AEP_WEBSDK) in rows

    confirm = rows[("confirmation_dialogs", PLATFORM_ADOBE_LAUNCH)]
    assert confirm["datalayer_event_name"] == "clickInteraction"
    assert rows[("confirmation_dialogs", PLATFORM_GTM)]["datalayer_event_name"] == "confirmation_dialogs"
    assert ("confirmation_dialogs", PLATFORM_AEP_WEBSDK) in rows

    for key in (
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
    ):
        launch = rows[(key, PLATFORM_ADOBE_LAUNCH)]
        assert launch["datalayer_event_name"] == "clickInteraction"
        assert launch["event_trigger_type"] == "click"
        assert launch["field_bindings"]["category"] == "literal:Feedback"
        assert rows[(key, PLATFORM_GTM)]["datalayer_event_name"] == key
        assert (key, PLATFORM_AEP_WEBSDK) not in rows


def test_gesture_blueprints_use_click_inject_and_aep_gesture_events():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    aep_events = {
        "swipe": "web.gesture.swipe",
        "drag_and_drop": "web.gesture.dragDrop",
        "pinch_zoom": "web.gesture.pinchZoom",
        "pull_to_refresh": "web.gesture.pullToRefresh",
        "long_press": "web.gesture.longPress",
    }
    for key, event_type in aep_events.items():
        launch = rows[(key, PLATFORM_ADOBE_LAUNCH)]
        assert launch["datalayer_event_name"] == "clickInteraction"
        assert launch["event_trigger_type"] == "click"
        assert launch["field_bindings"]["category"] == "literal:Gesture"
        assert rows[(key, PLATFORM_GTM)]["datalayer_event_name"] == key
        aep = rows[(key, PLATFORM_AEP_WEBSDK)]
        assert aep["datalayer_event_name"] == event_type
        assert aep["coarse_interaction"] == "Gesture"
        assert aep["event_trigger_type"] == "custom"
        assert "linkclicks" not in aep["datalayer_event_name"].lower()


def test_aep_auth_blueprint_has_click_shaped_link_clicks():
    rows = {
        (row["interaction_filter_key"], row["platform"]): row
        for row in default_tracking_blueprint_rows()
    }
    login = rows[("login", PLATFORM_AEP_WEBSDK)]
    assert login["event_trigger_type"] == "click"
    assert login["datalayer_event_name"] == "web.webinteraction.linkClicks"
    assert login["coarse_interaction"] == "Form"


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
    assert len(restored.blueprints) == 71
    phone = restored.get_blueprint("click_phone", PLATFORM_ADOBE_LAUNCH)
    assert phone is not None
    assert phone.datalayer_event_name == ""


def test_blueprint_from_api_dict_nested_contract():
    item = {
        "interaction_filter_key": "cta",
        "platform": PLATFORM_ADOBE_LAUNCH,
        "label": "CTA Click",
        "coarse_interaction": "Click",
        "contract": {
            "datalayer_event_name": "clickInteraction",
            "datalayer_root": "clickInteraction",
            "event_trigger_type": "click",
            "beacon_type": "link",
            "required_fields": ["label"],
            "field_bindings": {"label": "element.text"},
        },
        "heal": {"scenario_id": "button_click_tracking", "issue_types": ["Button / CTA"]},
    }
    blueprint = TrackingBlueprint.from_api_dict(item)
    assert blueprint.datalayer_event_name == "clickInteraction"
    assert blueprint.scenario_id == "button_click_tracking"


def test_aep_contract_snippet_for_hover_animation():
    from core.contract.generator import contract_to_aep_snippet, generate_contract

    contract = generate_contract(
        "hover_animation",
        PLATFORM_AEP_WEBSDK,
        {"text": "Animated CTA", "href": "https://example.com/cta"},
    )
    assert contract is not None
    snippet = contract_to_aep_snippet(contract)
    assert 'alloy("sendEvent"' in snippet
    # Hover contracts were re-shaped (2026-07-12 migration + catalog): hovers emit their own
    # eventType so they never pollute click reporting, and the name binding is the literal
    # placeholder the deployed rule fills at runtime.
    assert "web.webinteraction.hover" in snippet
    assert "webInteraction" in snippet
