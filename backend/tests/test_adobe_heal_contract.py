"""Tests for contract-driven Adobe Launch Auto Heal."""

from services.launch_auto_heal.core.contract_bridge import (
    enrich_scoped_project_data_with_contracts,
    extract_contracts_from_heal_rows,
    merge_contract_goals_into_scoped_data,
    merge_observed_goals_into_scoped_data,
    normalize_heal_row,
    resolve_launch_beacon_intent,
)
from services.launch_auto_heal.core.deploy_plan import (
    scope_project_data_for_heal,
    validate_heal_deploy_project_data,
)
from services.goal_generator import contract_from_dict
from services.tracking_contract_comparator import GAP_MISSING_TRACKING


def _phone_contract_dict() -> dict:
    return {
        "interaction_filter_key": "click_phone",
        "platform": "adobe_launch",
        "datalayer_event_name": "internalcampaignClick",
        "datalayer_root": "internalCampaign",
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_field_paths": ["internalCampaign.ctatext", "internalCampaign.category"],
        "dimension_mappings": [
            {"name": "CTA Text", "data_layer_path": "internalCampaign.ctatext"},
            {"name": "Category", "data_layer_path": "internalCampaign.category"},
        ],
        "scenario_id": "click_to_phone_tracking",
        "coarse_interaction": "Click",
        "issue_types": ["Button / CTA"],
        "expected_datalayer_push": {
            "event": "internalcampaignClick",
            "internalCampaign": {
                "category": "Phone Click",
                "ctatext": "Call Us",
            },
        },
    }


def _scroll_contract_dict() -> dict:
    return {
        "interaction_filter_key": "scroll",
        "platform": "adobe_launch",
        "datalayer_event_name": "scrollDepth",
        "datalayer_root": "scroll",
        "event_trigger_type": "scroll",
        "beacon_type": "link",
        "required_field_paths": ["scroll.percent"],
        "dimension_mappings": [
            {"name": "Scroll Percent", "data_layer_path": "scroll.percent"},
        ],
        "scenario_id": "scroll_depth_tracking",
        "coarse_interaction": "Scroll",
        "issue_types": ["Scroll depth"],
        "expected_datalayer_push": {
            "event": "scrollDepth",
            "scroll": {"percent": 50},
        },
    }


def test_normalize_heal_row_preserves_contract_fields():
    row = normalize_heal_row(
        {
            "scenario_id": "click_to_phone_tracking",
            "category": "Button / CTA",
            "interaction_filter_key": "click_phone",
            "gap_code": GAP_MISSING_TRACKING,
            "expected_contract": _phone_contract_dict(),
            "element_context": {"tag_name": "a", "href": "tel:+123"},
        }
    )
    assert row is not None
    assert row["expected_contract"]["datalayer_event_name"] == "internalcampaignClick"
    assert row["element_context"]["href"] == "tel:+123"


def test_resolve_launch_beacon_intent_phone_link():
    contract = contract_from_dict(_phone_contract_dict())
    assert contract is not None
    intent = resolve_launch_beacon_intent(
        contract,
        {"tag_name": "a", "href": "tel:+123"},
    )
    assert intent == {"beacon_type": "link", "link_type": "lnk_o"}


def test_resolve_launch_beacon_intent_scroll_other():
    contract = contract_from_dict(_scroll_contract_dict())
    assert contract is not None
    intent = resolve_launch_beacon_intent(contract, {})
    assert intent == {"beacon_type": "link", "link_type": "o"}


def test_merge_contract_goals_produces_deployable_metrics():
    heal_rows = [
        {
            "scenario_id": "click_to_phone_tracking",
            "category": "Button / CTA",
            "interaction_filter_key": "click_phone",
            "gap_code": GAP_MISSING_TRACKING,
            "expected_contract": _phone_contract_dict(),
            "element_context": {"tag_name": "a", "href": "tel:+123"},
        }
    ]
    scoped = merge_contract_goals_into_scoped_data({"goals": []}, heal_rows)
    goals = scoped["goals"]
    assert goals
    message = validate_heal_deploy_project_data(
        scoped,
        heal_context={
            "scenario_ids": ["click_to_phone_tracking"],
            "heal_rows": heal_rows,
        },
    )
    assert message is None

    metric = goals[0]["kpi_categories"][0]["kpis"][0]["metrics"][0]
    event = metric["events"][0]
    assert event["datalayer_event_name"] == "internalcampaignClick"
    assert event["beacon_type"] == "link"
    assert event["launch_link_type"] == "lnk_o"


def test_merge_contract_goals_stamps_phone_rule_scope():
    heal_rows = [
        {
            "scenario_id": "click_to_phone_tracking",
            "category": "Button / CTA",
            "interaction_filter_key": "click_phone",
            "gap_code": GAP_MISSING_TRACKING,
            "expected_contract": _phone_contract_dict(),
            "element_context": {"tag_name": "a", "href": "tel:+123", "placement_id": "a.header-phone"},
        }
    ]
    scoped = merge_contract_goals_into_scoped_data({"goals": []}, heal_rows)
    metric = scoped["goals"][0]["kpi_categories"][0]["kpis"][0]["metrics"][0]
    meta = metric["metadata"]
    assert meta["element_selector"] == "a.header-phone"
    assert "phone click" in meta["heal_condition_source"].lower()
    assert "adobeDataLayer.push" in meta["heal_datalayer_push_source"]
    assert "internalcampaignClick" in meta["heal_datalayer_push_source"]


def test_scope_project_data_enriches_from_heal_rows():
    heal_rows = [
        {
            "scenario_id": "scroll_depth_tracking",
            "category": "Scroll depth",
            "expected_contract": _scroll_contract_dict(),
        }
    ]
    scoped = scope_project_data_for_heal(
        {"goals": []},
        {
            "scenario_ids": ["scroll_depth_tracking"],
            "heal_rows": heal_rows,
        },
    )
    assert len(extract_contracts_from_heal_rows(heal_rows)) == 1
    metric = scoped["goals"][0]["kpi_categories"][0]["kpis"][0]["metrics"][0]
    assert metric["events"][0]["datalayer_event_name"] == "scrollDepth"
    assert metric["events"][0]["launch_link_type"] == "o"


def test_merge_observed_goals_from_heal_rows_without_saved_goals():
    heal_rows = [
        {
            "scenario_id": "form_tracking_1_formStart",
            "category": "Form",
            "interaction_filter_key": "form",
            "gap_code": GAP_MISSING_TRACKING,
            "observed_contract": {
                "datalayer_pushes": [
                    {
                        "event": "formStart",
                        "form": {"name": "Newsletter", "category": "Footer"},
                    }
                ],
                "beacons": [],
            },
        }
    ]
    scoped = merge_observed_goals_into_scoped_data({"goals": []}, heal_rows)
    goals = scoped.get("goals") or []
    assert goals
    metric = goals[0]["kpi_categories"][0]["kpis"][0]["metrics"][0]
    assert metric["events"][0]["datalayer_event_name"] == "formStart"


def test_enrich_scoped_project_data_uses_observed_when_no_expected_contract():
    heal_rows = [
        {
            "scenario_id": "internal_search_tracking",
            "category": "Search",
            "interaction_filter_key": "search",
            "observed_contract": {
                "datalayer_pushes": [{"event": "search", "search": {"keyword": "loans"}}],
            },
        }
    ]
    scoped = enrich_scoped_project_data_with_contracts({"goals": []}, {"heal_rows": heal_rows})
    goals = scoped.get("goals") or []
    assert goals
    metric = goals[0]["kpi_categories"][0]["kpis"][0]["metrics"][0]
    assert metric["events"][0]["datalayer_event_name"] == "search"


def test_merge_observed_goals_upserts_into_existing_goal_instead_of_appending():
    from services.goal_generator import SOURCE_BLUEPRINT_GENERATED
    from services.goal_generator_from_observed import SOURCE_OBSERVED_DATALAYER
    from services.launch_auto_heal.core.metrics_matcher import count_deployable_rules

    existing = {
        "goals": [
            {
                "goal_name": "Audit Prescription",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Button / CTA",
                        "kpis": [
                            {
                                "kpi_name": "Click to Phone",
                                "metrics": [
                                    {
                                        "metric_name": "Click to Phone",
                                        "metadata": {
                                            "interaction_filter_key": "click_phone",
                                            "source": SOURCE_BLUEPRINT_GENERATED,
                                        },
                                        "events": [
                                            {
                                                "event_name": "Click to Phone",
                                                "datalayer_event_name": "internalcampaignClick",
                                                "event_trigger_type": "Click",
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ]
    }
    heal_rows = [
        {
            "scenario_id": "click_to_phone_tracking",
            "interaction_filter_key": "click_phone",
            "observed_contract": {
                "datalayer_pushes": [
                    {
                        "href": "tel:+9118001234567",
                        "label": "+91 1800 123 4567",
                        "page": "http://localhost:9000/about.html",
                    }
                ],
                "beacons": [],
            },
        }
    ]

    scoped = merge_observed_goals_into_scoped_data(existing, heal_rows)
    goals = scoped.get("goals") or []

    assert len(goals) == 1
    assert count_deployable_rules(goals) == 1
    metric = goals[0]["kpi_categories"][0]["kpis"][0]["metrics"][0]
    assert metric["metadata"]["source"] == SOURCE_BLUEPRINT_GENERATED
    assert metric["events"][0]["datalayer_event_name"] == "internalcampaignClick"


def test_enrich_scoped_project_data_skips_observed_when_expected_contract_present():
    from services.launch_auto_heal.core.deploy_plan import build_adobe_deploy_plan
    from services.launch_auto_heal.core.metrics_matcher import (
        count_deployable_rules,
        list_metric_specs_from_goals,
    )
    from services.tracking_contract_comparator import GAP_MISSING_FIELD, GAP_WRONG_EVENT

    heal_rows = [
        {
            "scenario_id": "click_to_phone_tracking",
            "category": "Button / CTA",
            "interaction_filter_key": "click_phone",
            "gap_code": GAP_MISSING_FIELD,
            "expected_contract": _phone_contract_dict(),
            "observed_contract": {
                "datalayer_pushes": [
                    {
                        "event": "click_to_phone",
                        "href": "tel:+9118001234567",
                    }
                ],
            },
        },
        {
            "scenario_id": "click_to_whatsapp_tracking",
            "category": "Button / CTA",
            "interaction_filter_key": "click_whatsapp",
            "gap_code": GAP_MISSING_FIELD,
            "expected_contract": {
                **_phone_contract_dict(),
                "interaction_filter_key": "click_whatsapp",
                "scenario_id": "click_to_whatsapp_tracking",
                "expected_datalayer_push": {
                    "event": "internalcampaignClick",
                    "internalCampaign": {
                        "category": "WhatsApp Click",
                        "ctatext": "Chat on WhatsApp",
                    },
                },
            },
            "observed_contract": {
                "datalayer_pushes": [{"event": "click_to_whatsapp"}],
            },
        },
        {
            "scenario_id": "click_to_top_tracking",
            "category": "Button / CTA",
            "interaction_filter_key": "click_to_top",
            "gap_code": GAP_WRONG_EVENT,
            "expected_contract": {
                **_phone_contract_dict(),
                "interaction_filter_key": "click_to_top",
                "scenario_id": "click_to_top_tracking",
                "expected_datalayer_push": {
                    "event": "internalcampaignClick",
                    "internalCampaign": {
                        "category": "Back to Top",
                        "ctatext": "Scroll to top",
                    },
                },
            },
            "observed_contract": {
                "datalayer_pushes": [{"event": "click_to_top"}],
            },
        },
    ]

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "scenario_ids": [row["scenario_id"] for row in heal_rows],
            "heal_rows": heal_rows,
        },
    )
    scoped = plan.get("scoped_project_data") or {}
    specs = list_metric_specs_from_goals(scoped.get("goals") or [])

    assert count_deployable_rules(scoped.get("goals") or []) == 3
    assert {spec["event_name"] for spec in specs} == {"internalcampaignClick"}

    data_element_action = next(
        action
        for action in plan.get("contract_actions") or []
        if action.get("action_type") == "launch_data_element"
    )
    paths = [
        item["path"]
        for item in data_element_action.get("payload", {}).get("data_elements") or []
    ]
    assert paths == ["internalCampaign.ctatext", "internalCampaign.category"]
