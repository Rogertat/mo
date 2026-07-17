"""Unit tests for the Web SDK rule trigger/event component builders (B1).

These make a Web SDK send-event rule actually fire (e.g. on click) — without a trigger the
rule does nothing live.
"""
import json

from core.platform.aep_websdk.rules import (
    build_rule_event_component_payload,
    default_event_settings,
    event_delegate_for_trigger,
)


def test_event_delegate_for_trigger_click():
    assert event_delegate_for_trigger("click") == "core::events::click"


def test_event_delegate_for_trigger_defaults_to_click():
    assert event_delegate_for_trigger("nonsense") == "core::events::click"
    assert event_delegate_for_trigger("") == "core::events::click"


def test_click_event_settings_have_element_selector():
    settings = default_event_settings("click")
    assert settings.get("elementSelector")
    # page-load events don't need an element selector
    assert default_event_settings("pageload") == {}


def test_build_rule_event_component_payload_shape():
    payload = build_rule_event_component_payload(
        "RL1", "EXcore", "Click trigger", "core::events::click", {"elementSelector": "a"}
    )
    data = payload["data"]
    assert data["type"] == "rule_components"
    assert data["attributes"]["delegate_descriptor_id"] == "core::events::click"
    assert data["attributes"]["order"] == 0
    # bound to the rule + the (Core) extension that owns the event
    assert data["relationships"]["rules"]["data"][0]["id"] == "RL1"
    assert data["relationships"]["extension"]["data"]["id"] == "EXcore"
    settings = json.loads(data["attributes"]["settings"])
    assert settings["elementSelector"] == "a"


def test_event_delegate_for_submit_and_scroll():
    # Hyphenated ids (live-verified against the Core package 2026-07-05); camelCase 400s.
    assert event_delegate_for_trigger("submit") == "core::events::submit"
    # Scroll depth uses custom-code so each 25/50/75/100% milestone can fire with a percent name.
    assert event_delegate_for_trigger("scroll") == "core::events::custom-code"


def test_scroll_event_settings_are_milestone_custom_code():
    from core.platform.aep_websdk.rules import event_settings_for, scroll_depth_event_source

    settings = default_event_settings("scroll")
    assert "source" in settings
    assert "25" in settings["source"] and "100" in settings["source"]
    assert "V-" in settings["source"]
    assert "__aepHealScrollPercent" in settings["source"]
    assert event_settings_for("scroll")["source"] == scroll_depth_event_source()
    # elementSelector must NOT be present — custom-code schema is additionalProperties: false
    assert "elementSelector" not in event_settings_for("scroll")


def test_horizontal_scroll_event_settings_target_product_track():
    from core.platform.aep_websdk.rules import (
        event_delegate_for_trigger,
        event_settings_for,
        horizontal_scroll_depth_event_source,
    )

    assert event_delegate_for_trigger("horizontalscroll") == "core::events::custom-code"
    settings = default_event_settings("horizontalscroll")
    assert "source" in settings
    assert "horizontal-scroll-track" in settings["source"]
    assert "product-scroll" in settings["source"]
    assert "H-" in settings["source"]
    assert "scrollLeft" in settings["source"]
    assert "setInterval" in settings["source"]
    assert event_settings_for("horizontalscroll")["source"] == horizontal_scroll_depth_event_source()
    assert "elementSelector" not in event_settings_for("horizontalscroll")


def test_parallax_scroll_event_settings_target_parallax_section():
    from core.platform.aep_websdk.rules import (
        event_delegate_for_trigger,
        event_settings_for,
        parallax_scroll_depth_event_source,
    )

    assert event_delegate_for_trigger("parallaxscroll") == "core::events::custom-code"
    settings = default_event_settings("parallaxscroll")
    assert "source" in settings
    assert "parallax-section" in settings["source"]
    assert "parallax-banking" in settings["source"]
    assert "P-" in settings["source"]
    assert "setInterval" in settings["source"]
    assert event_settings_for("parallaxscroll")["source"] == parallax_scroll_depth_event_source()
    assert "elementSelector" not in event_settings_for("parallaxscroll")


def test_sticky_infinite_reveal_scroll_event_settings():
    from core.platform.aep_websdk.rules import (
        event_delegate_for_trigger,
        event_settings_for,
        sticky_scroll_depth_event_source,
        infinite_scroll_depth_event_source,
        scroll_reveal_depth_event_source,
    )

    for trigger, prefix, source_fn in (
        ("stickyscroll", "S-", sticky_scroll_depth_event_source),
        ("infinitescroll", "I-", infinite_scroll_depth_event_source),
        ("scrollreveal", "R-", scroll_reveal_depth_event_source),
    ):
        assert event_delegate_for_trigger(trigger) == "core::events::custom-code"
        settings = default_event_settings(trigger)
        assert "source" in settings
        assert prefix in settings["source"]
        assert event_settings_for(trigger)["source"] == source_fn()
        assert "elementSelector" not in event_settings_for(trigger)


def test_scroll_percent_resolver_reads_milestone_label():
    from core.platform.aep_websdk.rules import scroll_percent_resolver_source

    source = scroll_percent_resolver_source()
    assert "scrollPercent" in source
    assert "__aepHealScrollPercent" in source


def test_submit_event_settings_target_form():
    assert default_event_settings("submit") == {"elementSelector": "form"}


def test_event_delegate_for_mouseover_is_hover():
    assert event_delegate_for_trigger("mouseover") == "core::events::hover"


def test_focus_trigger_maps_to_real_core_focus_event():
    # Core DOES have a native focus event (core::events::focus — live-verified 2026-07-05
    # against the demo-org package; the old click approximation is retired).
    assert event_delegate_for_trigger("focus") == "core::events::focus"
    settings = default_event_settings("focus")
    assert "form" in settings["elementSelector"]
    assert "input" in settings["elementSelector"]


def test_dropdown_trigger_selector_matches_probe_controls():
    # The deployed dropdown rule must fire on the SAME controls dropdown_probe detects — otherwise
    # the heal "resolves" to a recipe but never tracks the dropdown on the live page. This locks in
    # the efficacy fix and guards against silently inheriting the generic-click selector again.
    from core.interaction.probes.dropdown_probe import DROPDOWN_SELECTOR

    assert event_delegate_for_trigger("dropdown") == "core::events::click"
    selector = default_event_settings("dropdown")["elementSelector"]
    for token in ("select", "combobox", "listbox", "aria-haspopup", "aria-expanded"):
        assert token in DROPDOWN_SELECTOR  # probe really looks for these controls
        assert token in selector           # and the deployed rule targets them too
    assert selector != default_event_settings("click")["elementSelector"]


def test_location_trigger_selector_matches_probe_controls():
    # The deployed location rule targets the branch/location controls location_probe detects
    # (probe_config.DEFAULT_LOCATION_CONTROLS are all branch/location finders).
    assert event_delegate_for_trigger("location") == "core::events::click"
    selector = default_event_settings("location")["elementSelector"]
    assert "location" in selector
    assert "branch" in selector
    assert selector != default_event_settings("click")["elementSelector"]


def test_change_trigger_maps_to_core_change_on_form_fields():
    # Form field-error phase uses Core's native change event, scoped to form fields.
    assert event_delegate_for_trigger("change") == "core::events::change"
    selector = default_event_settings("change")["elementSelector"]
    assert "form" in selector and "input" in selector


def test_formview_trigger_is_enters_viewport_scoped_to_form():
    # Form-load / form-view fires once when a form scrolls into view.
    assert event_delegate_for_trigger("formview") == "core::events::enters-viewport"
    settings = default_event_settings("formview")
    assert settings["elementSelector"] == "form"
    assert settings.get("frequency") == "firstEntry"


def test_blur_trigger_is_best_effort_click_no_native_blur():
    # Core has no blur/beforeunload; form-abandon is a best-effort placeholder mapped to a scoped click.
    assert event_delegate_for_trigger("blur") == "core::events::click"
    assert "form" in default_event_settings("blur")["elementSelector"]
