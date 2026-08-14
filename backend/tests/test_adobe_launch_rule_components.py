import json

import pytest

from core.platform.launch.rule_components import (
    DELEGATE_CLEAR_VARIABLES,
    DELEGATE_DATALAYER_PUSH,
    DELEGATE_SEND_BEACON,
    DELEGATE_SET_VARIABLES,
    DEFAULT_GLOBAL_PAGE_EVENT_NAME,
    build_rule_component_payloads,
    build_send_beacon_settings,
    build_set_variables_tracker_properties,
    interaction_rule_requires_send_beacon,
    is_pageload_trigger,
    resolve_global_page_event_name,
    rule_requires_send_beacon,
    summarize_heal_send_beacon_plan,
    validate_analytics_mapping_completeness,
    validate_data_element_dependencies,
    validate_rule_components_from_payloads,
    validate_rule_components_have_send_beacon,
    validate_rules_send_beacon_readiness,
)


def _interaction_rule() -> dict:
    return {
        "name": "01|Global|Click|Adobe Analytics|CTA Click",
        "trigger_type": "click",
        "metric_name": "CTA Click",
        "event_name": "event5",
        "event_id": "event5",
        "event_datalayer_name": "ctaClick",
        "beacon_type": "link",
        "link_settings": {"linkName": "CTA Click", "linkType": "o"},
        "associated_evars": [
            {"name": "eVar10", "dimension_name": "Button", "data_layer_path": ["cta", "label"]}
        ],
    }


def test_is_pageload_trigger_normalizes_labels():
    assert is_pageload_trigger("Page Load") is True
    assert is_pageload_trigger("click") is False


def test_interaction_rule_requires_send_beacon():
    assert interaction_rule_requires_send_beacon(_interaction_rule()) is True
    assert interaction_rule_requires_send_beacon({"trigger_type": "pageload"}) is False


def test_rule_requires_send_beacon_for_pageload():
    pageload = {"trigger_type": "pageload", "beacon_type": "page"}
    assert rule_requires_send_beacon(pageload, global_page_beacon_exists=True) is False
    assert rule_requires_send_beacon(pageload, global_page_beacon_exists=False) is True
    assert rule_requires_send_beacon(_interaction_rule(), global_page_beacon_exists=True) is True


def test_build_set_variables_omits_missing_data_elements_without_fallback():
    rule = _interaction_rule()
    tracker = build_set_variables_tracker_properties(rule, {})
    assert "eVars" not in tracker
    assert tracker["events"] == [{"name": "event5: CTA Click"}]


def test_build_set_variables_maps_props_when_data_element_resolved():
    rule = {
        **_interaction_rule(),
        "associated_props": [
            {
                "name": "prop1",
                "dimension_name": "Button",
                "data_layer_path": ["cta", "label"],
            }
        ],
    }
    tracker = build_set_variables_tracker_properties(
        rule,
        {"prop1": "04|Global|ButtonLabel"},
    )
    assert tracker["props"] == [
        {"name": "prop1", "type": "value", "value": "%04|Global|ButtonLabel%"}
    ]


def test_build_set_variables_maps_resolved_data_elements():
    rule = _interaction_rule()
    tracker = build_set_variables_tracker_properties(
        rule,
        {"eVar10": "03|Global|ButtonLabel"},
    )
    assert tracker["eVars"] == [
        {"name": "eVar10", "type": "value", "value": "%03|Global|ButtonLabel%"}
    ]


def test_build_set_variables_maps_kpi_scoped_data_elements():
    rule = {
        **_interaction_rule(),
        "kpi_name": "Click to Phone",
        "associated_evars": [
            {
                "name": "eVar1",
                "kpi_name": "Click to Phone",
                "dimension_name": "CTA Text",
            }
        ],
    }
    tracker = build_set_variables_tracker_properties(
        rule,
        {
            "Click to Phone|eVar1": "01|Global|CTAText",
            "Click to Top|eVar1": "05|Global|CTAText",
        },
    )
    assert tracker["eVars"] == [
        {"name": "eVar1", "type": "value", "value": "%01|Global|CTAText%"}
    ]


def test_resolve_global_page_event_name_uses_pageload_metric_contract():
    rules = [
        {
            "trigger_type": "pageload",
            "event_datalayer_name": "pageLoad",
        }
    ]
    assert resolve_global_page_event_name(rules) == "pageLoad"


def test_resolve_global_page_event_name_defaults_to_page_load():
    assert resolve_global_page_event_name([]) == DEFAULT_GLOBAL_PAGE_EVENT_NAME


def test_build_set_variables_pageload_uses_page_name_data_element():
    rule = {
        "trigger_type": "pageload",
        "metric_name": "Page Load",
        "associated_evars": [
            {
                "name": "eVar1",
                "dimension_name": "Page Name",
                "data_layer_path": ["pageInfo.name"],
            }
        ],
    }
    tracker = build_set_variables_tracker_properties(
        rule,
        {"eVar1": "01|Global|PageName"},
    )
    assert tracker["pageName"] == "%01|Global|PageName%"
    assert "Page Load Page" not in str(tracker.get("pageName") or "")


def test_build_set_variables_pageload_falls_back_to_page_info_title():
    from core.platform.launch.rule_components import GLOBAL_PAGE_INFO_TITLE_DE_NAME

    rule = {
        "trigger_type": "pageload",
        "metric_name": "Page Load",
        "associated_evars": [],
    }
    tracker = build_set_variables_tracker_properties(rule, {})
    assert tracker["pageName"] == f"%{GLOBAL_PAGE_INFO_TITLE_DE_NAME}%"


def test_build_set_variables_pageload_uses_name_de_from_map_without_evars():
    """adobe_page_view heals often publish |Name DEs without associated_evars on the rule."""
    rule = {
        "trigger_type": "pageload",
        "metric_name": "Page Load",
        "associated_evars": [],
    }
    tracker = build_set_variables_tracker_properties(
        rule,
        {"eVar9": "02|Global|Name", "eVar2": "03|Global|FormName"},
    )
    assert tracker["pageName"] == "%02|Global|Name%"


def test_build_global_page_set_variables_uses_page_info_title():
    from core.platform.launch.rule_components import (
        GLOBAL_PAGE_INFO_TITLE_DE_NAME,
        build_global_page_set_variables_settings,
    )

    settings = build_global_page_set_variables_settings({"eVar1": "02|Global|Name"})
    assert settings == {
        "trackerProperties": {
            "pageName": f"%{GLOBAL_PAGE_INFO_TITLE_DE_NAME}%",
        }
    }


def test_merge_pageload_metrics_into_global_tracker_unions_evars_events_props():
    from core.platform.launch.rule_components import (
        GLOBAL_PAGE_INFO_TITLE_DE_NAME,
        build_global_page_set_variables_settings,
        merge_pageload_metrics_into_global_tracker,
    )

    rules = [
        {
            "name": "pageload form",
            "trigger_type": "pageload",
            "metric_name": "Form Load",
            "event_name": "event40",
            "event_id": "event40",
            "associated_evars": [
                {
                    "name": "eVar41",
                    "dimension_name": "Form Name",
                    "data_layer_path": ["form.name"],
                }
            ],
            "associated_props": [
                {
                    "name": "prop1",
                    "dimension_name": "Form Name",
                    "data_layer_path": ["form.name"],
                }
            ],
        },
        {
            "name": "click rule ignored",
            "trigger_type": "click",
            "metric_name": "CTA",
            "event_name": "event5",
            "event_id": "event5",
            "associated_evars": [
                {
                    "name": "eVar10",
                    "data_layer_path": ["cta.label"],
                }
            ],
        },
    ]
    de_map = {
        "eVar41": "01|Global|FormName",
        "prop1": "02|Global|FormName",
        "eVar10": "03|Global|ButtonLabel",
    }
    tracker = merge_pageload_metrics_into_global_tracker(rules, de_map)
    assert tracker["pageName"] == f"%{GLOBAL_PAGE_INFO_TITLE_DE_NAME}%"
    assert tracker["eVars"] == [
        {"name": "eVar41", "type": "value", "value": "%01|Global|FormName%"}
    ]
    assert tracker["props"] == [
        {"name": "prop1", "type": "value", "value": "%02|Global|FormName%"}
    ]
    assert tracker["events"] == [{"name": "event40: Form Load"}]
    assert "eVar10" not in {item["name"] for item in tracker["eVars"]}

    settings = build_global_page_set_variables_settings(
        de_map,
        pageload_rules=rules,
    )
    assert settings["trackerProperties"] == tracker


def test_global_page_tracker_covers_desired_detects_missing_evar():
    from core.platform.launch.rule_components import (
        GLOBAL_PAGE_INFO_TITLE_DE_NAME,
        global_page_tracker_covers_desired,
    )

    existing = {
        "trackerProperties": {
            "pageName": f"%{GLOBAL_PAGE_INFO_TITLE_DE_NAME}%",
        }
    }
    desired = {
        "trackerProperties": {
            "pageName": f"%{GLOBAL_PAGE_INFO_TITLE_DE_NAME}%",
            "eVars": [{"name": "eVar41", "type": "value", "value": "%01|Global|FormName%"}],
        }
    }
    assert global_page_tracker_covers_desired(existing, desired) is False
    assert global_page_tracker_covers_desired(desired, desired) is True


def test_validate_analytics_mapping_completeness_requires_pageload_merge():
    pageload_rule = {
        "name": "01|Global|pageload|Adobe Analytics|Form Load",
        "trigger_type": "pageload",
        "metric_name": "Form Load",
        "event_name": "event40",
        "event_id": "event40",
        "event_datalayer_name": "formLoad",
        "beacon_type": "page",
        "associated_evars": [
            {
                "name": "eVar41",
                "dimension_name": "Form Name",
                "data_layer_path": ["form.name"],
            }
        ],
    }
    # Missing DE map → fail (append-only pageload still validated for global merge)
    message = validate_analytics_mapping_completeness(
        [pageload_rule],
        {},
        global_page_beacon_exists=True,
    )
    assert message is not None
    assert "eVar41" in message

    assert (
        validate_analytics_mapping_completeness(
            [pageload_rule],
            {"eVar41": "01|Global|FormName"},
            global_page_beacon_exists=True,
        )
        is None
    )


def test_components_include_page_name_set_variables():
    from core.platform.launch.rule_components import (
        DELEGATE_SET_VARIABLES,
        components_include_page_name_set_variables,
    )

    missing = [
        {
            "attributes": {
                "delegate_descriptor_id": DELEGATE_SET_VARIABLES,
                "settings": json.dumps({"trackerProperties": {"eVars": []}}),
            }
        }
    ]
    present = [
        {
            "attributes": {
                "delegate_descriptor_id": DELEGATE_SET_VARIABLES,
                "settings": json.dumps(
                    {"trackerProperties": {"pageName": "%Page Info - Title%"}}
                ),
            }
        }
    ]
    assert components_include_page_name_set_variables(missing) is False
    assert components_include_page_name_set_variables(present) is True


def test_build_send_beacon_settings_for_link_rule():
    settings = build_send_beacon_settings(_interaction_rule())
    assert settings == {
        "type": "link",
        "linkName": "CTA Click",
        "linkType": "o",
    }


def test_build_send_beacon_settings_normalizes_pe_link_type():
    rule = _interaction_rule()
    rule["link_settings"] = {"linkName": "Logo / Home Click", "linkType": "lnk_o"}
    settings = build_send_beacon_settings(rule)
    assert settings == {
        "type": "link",
        "linkName": "Logo / Home Click",
        "linkType": "o",
    }


def test_build_rule_component_payloads_includes_send_beacon_for_interaction_rule():
    extension_ids = {
        "client-data-layer": "EX_CDL",
        "adobe-analytics": "EX_AA",
        "common-analytics-plugins": "EX_CAP",
    }
    payloads = build_rule_component_payloads(
        _interaction_rule(),
        "RL123",
        extension_ids,
        {"eVar10": "03|Global|ButtonLabel"},
    )
    delegate_ids = [
        item["data"]["attributes"]["delegate_descriptor_id"] for item in payloads
    ]
    assert delegate_ids == [
        DELEGATE_DATALAYER_PUSH,
        DELEGATE_SET_VARIABLES,
        DELEGATE_SEND_BEACON,
        DELEGATE_CLEAR_VARIABLES,
    ]
    send_beacon_payload = payloads[2]["data"]["attributes"]
    assert send_beacon_payload["order"] == 1
    assert json.loads(send_beacon_payload["settings"]) == {
        "type": "link",
        "linkName": "CTA Click",
        "linkType": "o",
    }


def test_build_rule_component_payloads_pageload_uses_append_to_list_on_full_deploy():
    extension_ids = {
        "client-data-layer": "EX_CDL",
        "adobe-analytics": "EX_AA",
        "common-analytics-plugins": "EX_CAP",
    }
    rule = {
        **_interaction_rule(),
        "trigger_type": "pageload",
        "beacon_type": "page",
        "link_settings": {},
    }
    payloads = build_rule_component_payloads(rule, "RL123", extension_ids, {})
    delegate_ids = [
        item["data"]["attributes"]["delegate_descriptor_id"] for item in payloads
    ]
    assert DELEGATE_SEND_BEACON not in delegate_ids
    assert len(payloads) == 3


def test_build_rule_component_payloads_pageload_uses_append_when_global_page_beacon_exists():
    """Heal on property with global page rule: metric must not Send Beacon."""
    extension_ids = {
        "client-data-layer": "EX_CDL",
        "adobe-analytics": "EX_AA",
        "common-analytics-plugins": "EX_CAP",
    }
    rule = {
        **_interaction_rule(),
        "trigger_type": "pageload",
        "beacon_type": "page",
        "link_settings": {},
    }
    payloads = build_rule_component_payloads(
        rule,
        "RL123",
        extension_ids,
        {},
        global_page_beacon_exists=True,
    )
    delegate_ids = [
        item["data"]["attributes"]["delegate_descriptor_id"] for item in payloads
    ]
    assert DELEGATE_SEND_BEACON not in delegate_ids
    assert len(payloads) == 3


def test_build_rule_component_payloads_pageload_uses_send_beacon_without_global_page_hit():
    extension_ids = {
        "client-data-layer": "EX_CDL",
        "adobe-analytics": "EX_AA",
        "common-analytics-plugins": "EX_CAP",
    }
    rule = {
        **_interaction_rule(),
        "trigger_type": "pageload",
        "beacon_type": "page",
        "link_settings": {},
    }
    payloads = build_rule_component_payloads(
        rule,
        "RL123",
        extension_ids,
        {},
        global_page_beacon_exists=False,
    )
    delegate_ids = [
        item["data"]["attributes"]["delegate_descriptor_id"] for item in payloads
    ]
    assert delegate_ids == [
        DELEGATE_DATALAYER_PUSH,
        DELEGATE_SET_VARIABLES,
        DELEGATE_SEND_BEACON,
        DELEGATE_CLEAR_VARIABLES,
    ]
    send_beacon_payload = payloads[2]["data"]["attributes"]
    assert json.loads(send_beacon_payload["settings"]) == {"type": "page"}


def test_validate_rules_send_beacon_readiness_requires_event_id():
    rule = _interaction_rule()
    rule.pop("event_id")
    message = validate_rules_send_beacon_readiness([rule])
    assert message is not None
    assert "event_id" in message


def test_validate_rule_components_have_send_beacon_accepts_complete_chain():
    rule = _interaction_rule()
    components = [
        {"attributes": {"delegate_descriptor_id": DELEGATE_DATALAYER_PUSH}},
        {"attributes": {"delegate_descriptor_id": DELEGATE_SET_VARIABLES}},
        {
            "attributes": {
                "delegate_descriptor_id": DELEGATE_SEND_BEACON,
                "settings": json.dumps(build_send_beacon_settings(rule)),
            }
        },
        {"attributes": {"delegate_descriptor_id": DELEGATE_CLEAR_VARIABLES}},
    ]
    assert validate_rule_components_have_send_beacon(components, rule) is None


def test_validate_rule_components_have_send_beacon_rejects_missing_send_beacon():
    rule = _interaction_rule()
    components = [
        {"attributes": {"delegate_descriptor_id": DELEGATE_DATALAYER_PUSH}},
        {"attributes": {"delegate_descriptor_id": DELEGATE_SET_VARIABLES}},
    ]
    message = validate_rule_components_have_send_beacon(components, rule)
    assert message is not None
    assert "Send Beacon" in message


def test_validate_data_element_dependencies_blocks_missing_map_entry():
    rule = _interaction_rule()
    message = validate_data_element_dependencies([rule], {})
    assert message is not None
    assert "eVar10" in message


def test_validate_analytics_mapping_completeness_blocks_missing_evar_mapping():
    rule = _interaction_rule()
    message = validate_analytics_mapping_completeness([rule], {})
    assert message is not None
    assert "eVar10" in message


def test_validate_analytics_mapping_completeness_blocks_empty_tracker():
    rule = {
        "name": "empty rule",
        "trigger_type": "click",
        "metric_name": "CTA Click",
        "event_name": "",
        "event_id": "",
        "event_datalayer_name": "ctaClick",
        "beacon_type": "link",
        "link_settings": {"linkName": "CTA Click", "linkType": "o"},
        "associated_evars": [],
        "associated_props": [],
    }
    # readiness requires event_name; mapping completeness also rejects empty tracker
    message = validate_analytics_mapping_completeness([rule], {})
    assert message is not None
    assert "empty trackerProperties" in message


def test_validate_analytics_mapping_completeness_blocks_evar_without_path():
    rule = _interaction_rule()
    rule["associated_evars"] = [{"name": "eVar10", "dimension_name": "Button"}]
    message = validate_analytics_mapping_completeness(
        [rule],
        {"eVar10": "03|Global|ButtonLabel"},
    )
    assert message is not None
    assert "data_layer_path" in message


def test_validate_analytics_mapping_completeness_blocks_missing_prop_mapping():
    rule = {
        **_interaction_rule(),
        "associated_props": [
            {
                "name": "prop1",
                "dimension_name": "Button",
                "data_layer_path": ["cta", "label"],
            }
        ],
    }
    message = validate_analytics_mapping_completeness(
        [rule],
        {"eVar10": "03|Global|ButtonLabel"},
    )
    assert message is not None
    assert "prop1" in message


def test_validate_analytics_mapping_completeness_passes_with_complete_mapping():
    rule = {
        **_interaction_rule(),
        "associated_props": [
            {
                "name": "prop1",
                "dimension_name": "Button",
                "data_layer_path": ["cta", "label"],
            }
        ],
    }
    assert (
        validate_analytics_mapping_completeness(
            [rule],
            {"eVar10": "03|Global|ButtonLabel", "prop1": "04|Global|ButtonLabel"},
        )
        is None
    )


def test_validate_rules_send_beacon_readiness_requires_event_name_for_interactions():
    rule = _interaction_rule()
    rule.pop("event_name")
    message = validate_rules_send_beacon_readiness([rule])
    assert message is not None
    assert "event_name" in message


def test_validate_rule_components_from_payloads_accepts_interaction_chain():
    rule = _interaction_rule()
    payloads = build_rule_component_payloads(
        rule,
        "RL123",
        {
            "client-data-layer": "EX_CDL",
            "adobe-analytics": "EX_AA",
            "common-analytics-plugins": "EX_CAP",
        },
        {"eVar10": "03|Global|ButtonLabel"},
    )
    assert validate_rule_components_from_payloads(payloads, rule) is None


def test_summarize_heal_send_beacon_plan():
    summary = summarize_heal_send_beacon_plan(
        [
            _interaction_rule(),
            {"trigger_type": "pageload", "name": "page rule"},
        ]
    )
    assert summary == {
        "total_rules": 2,
        "interaction_rules": 1,
        "pageload_rules": 1,
        "send_beacon_actions_planned": 1,
    }


def test_rule_component_manifests_match_ignores_order():
    from core.platform.launch.rule_components import (
        components_from_rule_payloads,
        rule_component_manifests_match,
    )

    rule = _interaction_rule()
    payloads = build_rule_component_payloads(
        rule,
        "RL1",
        {
            "client-data-layer": "EX_CDL",
            "adobe-analytics": "EX_AA",
            "common-analytics-plugins": "EX_CAP",
        },
        {"eVar10": "03|Global|ButtonLabel"},
    )
    desired = components_from_rule_payloads(payloads)
    reordered = list(reversed(desired))
    assert rule_component_manifests_match(desired, reordered)


def test_rule_component_manifests_match_detects_settings_change():
    from core.platform.launch.rule_components import rule_component_manifests_match

    existing = [
        {
            "delegate_descriptor_id": DELEGATE_SEND_BEACON,
            "name": "Send Beacon",
            "order": 3,
            "settings": {"type": "link", "linkName": "CTA Click"},
        }
    ]
    changed = [
        {
            "delegate_descriptor_id": DELEGATE_SEND_BEACON,
            "name": "Send Beacon",
            "order": 3,
            "settings": {"type": "link", "linkName": "Different"},
        }
    ]
    assert rule_component_manifests_match(existing, existing)
    assert not rule_component_manifests_match(existing, changed)
