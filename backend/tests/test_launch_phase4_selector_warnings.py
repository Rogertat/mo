"""Phase 4: weak-selector gate, preview warnings, and selector drift helpers."""

from core.contract.generator import TrackingContract
from core.heal.launch.core.launch_rule_scope import (
    WEAK_SELECTOR_WARNING,
    collect_heal_selector_warnings,
    resolve_element_selector_for_heal,
    rule_deploy_action_summary,
    should_stamp_scoped_element_selector,
    stamp_heal_rule_scope_on_metric,
)
from core.platform.launch.rule_components import (
    DELEGATE_CORE_CLICK,
    extract_condition_source_from_components,
    extract_element_selector_from_components,
)


def _cta_contract(**kwargs) -> TrackingContract:
    base = {
        "interaction_filter_key": "cta",
        "platform": "adobe_launch",
        "datalayer_event_name": "clickInteraction",
        "datalayer_root": "clickInteraction",
        "event_trigger_type": "click",
        "beacon_type": "link",
        "expected_datalayer_push": {
            "event": "clickInteraction",
            "clickInteraction": {"category": "cta", "subtype": "cta"},
        },
    }
    base.update(kwargs)
    return TrackingContract(**base)


def test_weak_selector_not_stamped_for_scoped_cta():
    element = {
        "selector": "button.cta",
        "selector_source": "class",
        "selector_unique": False,
    }
    assert should_stamp_scoped_element_selector("cta", element) is False
    assert resolve_element_selector_for_heal("cta", element) == ""

    metric = stamp_heal_rule_scope_on_metric(
        {"metric_name": "CTA"},
        _cta_contract(),
        element,
    )
    meta = metric["metadata"]
    assert "element_selector" not in meta
    assert meta["heal_selector_weak"] is True
    assert meta["heal_selector_warning"] == WEAK_SELECTOR_WARNING
    assert meta["heal_selector_candidate"] == "button.cta"
    assert meta["selector_unique"] is False


def test_unique_selector_still_stamped():
    element = {
        "selector": "#hero-cta",
        "selector_source": "id",
        "selector_unique": True,
    }
    assert resolve_element_selector_for_heal("cta", element) == "#hero-cta"
    metric = stamp_heal_rule_scope_on_metric(
        {"metric_name": "CTA"},
        _cta_contract(),
        element,
    )
    assert metric["metadata"]["element_selector"] == "#hero-cta"
    assert metric["metadata"].get("heal_selector_weak") is not True


def test_family_phone_selector_stamped_even_without_unique_flag():
    element = {"selector": "a.header-phone", "selector_unique": False}
    assert resolve_element_selector_for_heal("click_phone", element) == 'a[href^="tel:"]'
    metric = stamp_heal_rule_scope_on_metric(
        {"metric_name": "Phone"},
        _cta_contract(interaction_filter_key="click_phone"),
        element,
    )
    assert metric["metadata"]["element_selector"] == 'a[href^="tel:"]'
    assert metric["metadata"].get("heal_selector_weak") is not True


def test_legacy_row_without_unique_flag_still_stamps():
    element = {"selector": "#legacy-cta"}
    assert resolve_element_selector_for_heal("cta", element) == "#legacy-cta"


def test_collect_heal_selector_warnings_from_rows():
    warnings = collect_heal_selector_warnings(
        [
            {
                "scenario_id": "cta_1",
                "interaction_filter_key": "cta",
                "element_metadata": {
                    "selector": "button.shared",
                    "selector_unique": False,
                },
            },
            {
                "scenario_id": "phone_1",
                "interaction_filter_key": "click_phone",
                "element_metadata": {
                    "selector": "a[href^=\"tel:\"]",
                    "selector_unique": False,
                },
            },
        ]
    )
    assert len(warnings) == 1
    assert warnings[0]["code"] == "selector_not_unique"
    assert warnings[0]["scenario_id"] == "cta_1"
    assert warnings[0]["message"] == WEAK_SELECTOR_WARNING


def test_rule_deploy_action_summary():
    summary = rule_deploy_action_summary("01|Global|Click|CTA")
    assert summary["deploy_action"] == "create_or_update"
    assert "update existing rule" in summary["summary"].lower()


def test_extract_element_selector_from_components():
    components = [
        {
            "attributes": {
                "delegate_descriptor_id": DELEGATE_CORE_CLICK,
                "settings": '{"elementSelector":"#hero-cta","bubbleFireIfParent":true}',
            }
        }
    ]
    assert extract_element_selector_from_components(components) == "#hero-cta"


def test_extract_condition_source_from_components():
    components = [
        {
            "attributes": {
                "delegate_descriptor_id": "core::conditions::custom-code",
                "settings": {"source": "return true;"},
            }
        }
    ]
    assert extract_condition_source_from_components(components) == "return true;"


def test_resolve_element_selector_uses_href_when_audit_stamp_present():
    element = {
        "tag": "a",
        "href": "/articles",
        "text": "View all articles",
        "selector": "[data-cdp-audit-btn='button_click:18']",
    }
    resolved = resolve_element_selector_for_heal("button_click", element)
    assert "[data-cdp-audit-btn" not in resolved
    assert 'a[href="/articles"]' in resolved


def test_resolve_production_selectors_from_button_metadata():
    from core.heal.launch.core.launch_rule_scope import (
        is_audit_stamp_selector,
        resolve_production_selectors_from_element,
    )

    assert is_audit_stamp_selector("[data-cdp-audit-btn='card_click:2']")
    assert not is_audit_stamp_selector("a.hero-cta")

    selectors = resolve_production_selectors_from_element(
        {
            "tag": "button",
            "text": "View all articles",
            "class_name": "btn view-all visible",
            "placement_id": "card_listing",
        }
    )
    assert 'button[aria-label="View all articles"]' in selectors
    assert "button.btn.view-all" in selectors
    # placement_id tokens (e.g. card_listing) are semantic, not live CSS — no landmark scope.
    assert not any("card_listing" in s for s in selectors)


def test_form_with_html_id_prefers_id_over_aria_label_fallback():
    """Regression: contact forms blocked as selector_not_approved while id existed."""
    from core.heal.launch.core.contract_bridge import ensure_heal_row_inject_prerequisites
    from core.heal.launch.core.launch_rule_scope import (
        element_selector_is_weak,
        resolve_element_selector_for_heal,
        resolve_production_selectors_from_element,
    )
    from core.heal.launch.core.trigger_mode import decide_trigger_mode
    from core.contract.generator import TrackingContract

    element = {
        "id": "contactForm",
        "tag": "form",
        "engine": "nodriver_cdp",
        "selector": '[data-cdp-audit-btn="form:1"]',
        "control_label": "Full Name Email Address Phone Number Subject",
        "selector_unique": False,
        "selector_source": "cdp_stamp",
    }
    assert resolve_production_selectors_from_element(element) == ["#contactForm"]
    assert resolve_element_selector_for_heal("form", element) == "#contactForm"
    assert element_selector_is_weak(element) is False

    row = ensure_heal_row_inject_prerequisites(
        {
            "scenario_id": "cdp_launch_form_1",
            "interaction_filter_key": "form",
            "gap_code": "missing_tracking",
            "event_name_approved": True,
            "data_layer_namespace": "adobeDataLayer",
            "duplicate_risk_preflight": {"passed": True},
            "element_metadata": element,
            "expected_contract": {
                "platform": "adobe_launch",
                "provenance": {},
                "datalayer_root": "form",
                "datalayer_event_name": "formStart",
                "event_trigger_type": "focus",
                "interaction_filter_key": "form",
                "required_field_paths": ["form.name"],
                "expected_datalayer_push": {
                    "event": "formStart",
                    "form": {"name": "<Form Name>", "category": "<Form Category>"},
                },
            },
        }
    )
    meta = row["element_metadata"]
    assert meta["selector"] == "#contactForm"
    assert meta["selector_unique"] is True
    assert meta["selector_source"] == "element_id"

    contract = TrackingContract(
        platform="adobe_launch",
        scenario_id="cdp_launch_form_1",
        interaction_filter_key="form",
        datalayer_root="form",
        datalayer_event_name="formStart",
        event_trigger_type="focus",
        required_field_paths=["form.name"],
        expected_datalayer_push={
            "event": "formStart",
            "form": {"name": "<Form Name>", "category": "<Form Category>"},
        },
        provenance={},
    )
    decision = decide_trigger_mode(row, contract, meta)
    assert decision["trigger_mode"] == "inject"
    assert decision["trigger_mode_inputs"]["selector_approved"] is True

