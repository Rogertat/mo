"""Tests for contract-driven Adobe Launch Auto Heal."""

from core.heal.launch.core.contract_bridge import (
    ensure_expected_contract_on_heal_row,
    ensure_heal_row_inject_prerequisites,
    enrich_scoped_project_data_with_contracts,
    extract_contracts_from_heal_rows,
    merge_contract_goals_into_scoped_data,
    merge_observed_goals_into_scoped_data,
    normalize_heal_row,
    resolve_launch_beacon_intent,
)
from core.heal.launch.core.deploy_plan import (
    scope_project_data_for_heal,
    validate_heal_deploy_project_data,
)
from core.contract.goal_generator import contract_from_dict
from core.contract.comparator import GAP_MISSING_TRACKING


def _phone_contract_dict() -> dict:
    return {
        "interaction_filter_key": "click_phone",
        "platform": "adobe_launch",
        "datalayer_event_name": "clickInteraction",
        "datalayer_root": "clickInteraction",
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_field_paths": ["clickInteraction.label", "clickInteraction.category"],
        "dimension_mappings": [
            {"name": "CTA Text", "data_layer_path": "clickInteraction.label"},
            {"name": "Category", "data_layer_path": "clickInteraction.category"},
        ],
        "scenario_id": "click_to_phone_tracking",
        "coarse_interaction": "Click",
        "issue_types": ["Button / CTA"],
        "expected_datalayer_push": {
            "event": "clickInteraction",
            "clickInteraction": {
                "category": "Click to phone",
                "label": "Call Us",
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


def _button_contract_dict() -> dict:
    contract = _phone_contract_dict()
    contract.update(
        {
            "interaction_filter_key": "button_click",
            "scenario_id": "button_click_tracking",
        }
    )
    return contract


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
    assert row["expected_contract"]["datalayer_event_name"] == "clickInteraction"
    assert row["element_context"]["href"] == "tel:+123"


def test_ensure_heal_row_inject_prerequisites_defaults_gap_code_and_selector():
    row = ensure_heal_row_inject_prerequisites(
        {
            "scenario_id": "cdp_launch_card_click_2",
            "interaction_filter_key": "card_click",
            "element_metadata": {
                "engine": "nodriver_cdp",
                "text": "Apply Now",
                "tag": "a",
                "href": "/apply",
                "selector": "main .card a.apply-now",
            },
            "expected_contract": _button_contract_dict(),
        }
    )
    assert row["gap_code"] == "missing_datalayer"
    meta = row["element_metadata"]
    assert meta["selector"] == "main .card a.apply-now"
    assert meta["selector_unique"] is True
    assert meta["selector_source"] == "cdp_stamp"


def test_ensure_heal_row_inject_prerequisites_href_fallback_for_legacy_rows():
    row = ensure_heal_row_inject_prerequisites(
        {
            "interaction_filter_key": "card_click",
            "element_metadata": {
                "engine": "nodriver_cdp",
                "tag": "a",
                "href": "/apply",
                "text": "Apply Now",
            },
            "expected_contract": _button_contract_dict(),
        }
    )
    assert row["gap_code"] == "missing_datalayer"
    assert row["element_metadata"]["selector"] == 'a[href="/apply"]'
    assert row["element_metadata"]["selector_source"] == "href_fallback"


def test_ensure_heal_row_replaces_audit_stamp_with_production_selector():
    row = ensure_heal_row_inject_prerequisites(
        {
            "interaction_filter_key": "button_click",
            "element_metadata": {
                "engine": "nodriver_cdp",
                "tag": "a",
                "href": "/articles",
                "text": "View all articles",
                "selector": "[data-cdp-audit-btn='button_click:18']",
            },
            "expected_contract": _button_contract_dict(),
        }
    )
    meta = row["element_metadata"]
    assert meta["selector"] == 'a[href="/articles"]'
    assert meta["selector_source"] == "production_fallback"
    assert "[data-cdp-audit-btn" not in meta["selector"]


def test_resolve_launch_beacon_intent_phone_link():
    contract = contract_from_dict(_phone_contract_dict())
    assert contract is not None
    intent = resolve_launch_beacon_intent(
        contract,
        {"tag_name": "a", "href": "tel:+123"},
    )
    assert intent == {"beacon_type": "link", "link_type": "o"}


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
    assert event["datalayer_event_name"] == "clickInteraction"
    assert event["beacon_type"] == "link"
    assert event["launch_link_type"] == "o"


def test_merge_contract_goals_blocks_unapproved_phone_injection():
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
    assert meta["element_selector"] == 'a[href^="tel:"]'
    assert meta["trigger_mode"] == "blocked"
    assert meta["trigger_mode_reason"] == "event_name_not_approved"
    assert "heal_datalayer_push_source" not in meta

    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "scenario_ids": ["click_to_phone_tracking"],
            "issue_types": ["Button / CTA"],
            "heal_rows": heal_rows,
        },
    )
    assert plan["trigger_mode_validation"]["publish_authorized"] is False
    assert any(
        str(b.get("trigger_mode_reason") or "") == "event_name_not_approved"
        for b in plan["trigger_mode_validation"].get("blockers") or []
    )


def test_merge_contract_goals_fans_out_same_contract_by_element_selector():
    first_contract = dict(_button_contract_dict())
    first_contract["discovery_id"] = "disc-first"
    first_contract["scenario_id"] = "cta_interaction_first"
    second_contract = dict(_button_contract_dict())
    second_contract["discovery_id"] = "disc-second"
    second_contract["scenario_id"] = "cta_interaction_second"
    heal_rows = [
        {
            "scenario_id": "cta_interaction_first",
            "interaction_filter_key": "button_click",
            "gap_code": GAP_MISSING_TRACKING,
            "expected_contract": first_contract,
            "element_metadata": {
                "discovery_id": "disc-first",
                "selector": "div.team-card:nth-of-type(1)",
                "selector_source": "position",
                "selector_unique": True,
                "control_label": "First profile",
            },
        },
        {
            "scenario_id": "cta_interaction_second",
            "interaction_filter_key": "button_click",
            "gap_code": GAP_MISSING_TRACKING,
            "expected_contract": second_contract,
            "element_metadata": {
                "discovery_id": "disc-second",
                "selector": "div.team-card:nth-of-type(2)",
                "selector_source": "position",
                "selector_unique": True,
                "control_label": "Second profile",
            },
        },
    ]

    scoped = merge_contract_goals_into_scoped_data({"goals": []}, heal_rows)
    metrics = scoped["goals"][0]["kpi_categories"][0]["kpis"][0]["metrics"]

    assert len(metrics) == 2
    assert {
        metric["metadata"]["element_selector"] for metric in metrics
    } == {
        "div.team-card:nth-of-type(1)",
        "div.team-card:nth-of-type(2)",
    }
    assert {
        metric["metadata"]["scenario_id"] for metric in metrics
    } == {"cta_interaction_first", "cta_interaction_second"}
    assert len({metric["metric_name"] for metric in metrics}) == 2


def test_scope_phone_whatsapp_does_not_deploy_cta_clicks_metric():
    """Regression: phone/WhatsApp heal must not create the global CTA Clicks rule."""
    from core.heal.launch.core.deploy_plan import scope_project_data_for_heal

    project_data = {
        "goals": [
            {
                "goal_name": "Engagement Tracking",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Button / CTA",
                        "kpis": [
                            {
                                "kpi_name": "Internal Campaign Click",
                                "metrics": [
                                    {
                                        "metric_id": 99,
                                        "metric_name": "CTA Clicks",
                                        "events": [
                                            {
                                                "event_name": "CTA Clicks",
                                                "datalayer_event_name": "internalcampaignClick",
                                                "datalayer_path": ["internalCampaign.ctatext"],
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
    heal_context = {
        "scenario_ids": ["click_to_phone_tracking", "click_to_whatsapp_tracking"],
        "issue_types": ["Button / CTA"],
        "heal_rows": [
            {
                "scenario_id": "click_to_phone_tracking",
                "interaction_filter_key": "click_phone",
                "gap_code": "wrong_event",
                "element_context": {
                    "tag": "a",
                    "href": "tel:+9118001234567",
                    "selector": "a.header-phone",
                },
                "observed_contract": {
                    "datalayer_pushes": [
                        {
                            "event": "clickInteraction",
                            "label": "+91 1800 123 4567",
                            "category": "Click to phone",
                        }
                    ]
                },
            },
            {
                "scenario_id": "click_to_whatsapp_tracking",
                "interaction_filter_key": "click_whatsapp",
                "gap_code": "wrong_event",
                "element_context": {
                    "tag": "a",
                    "href": "https://wa.me/911800123456",
                    "selector": "a.whatsapp-float",
                },
                "observed_contract": {
                    "datalayer_pushes": [
                        {
                            "event": "clickInteraction",
                            "label": "Chat on WhatsApp",
                            "category": "Click to WhatsApp",
                        }
                    ]
                },
            },
        ],
    }
    scoped = scope_project_data_for_heal(project_data, heal_context)
    metric_names = []
    selectors = []
    for goal in scoped.get("goals") or []:
        for category in goal.get("kpi_categories") or []:
            for kpi in category.get("kpis") or []:
                for metric in kpi.get("metrics") or []:
                    metric_names.append(str(metric.get("metric_name") or ""))
                    meta = metric.get("metadata") or {}
                    if meta.get("element_selector"):
                        selectors.append(meta["element_selector"])

    assert "CTA Clicks" not in metric_names
    assert any("Phone" in name for name in metric_names)
    assert any("WhatsApp" in name for name in metric_names)
    assert any("tel:" in sel for sel in selectors)
    assert any("wa.me" in sel or "whatsapp" in sel for sel in selectors)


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
    from core.contract.goal_generator import SOURCE_BLUEPRINT_GENERATED
    from core.contract.goal_generator_from_observed import SOURCE_OBSERVED_DATALAYER
    from core.heal.launch.core.metrics_matcher import count_deployable_rules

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
    # Existing blueprint metric is preserved (upsert), including its event name.
    assert metric["events"][0]["datalayer_event_name"] == "internalcampaignClick"


def test_collapse_drops_unscoped_duplicate_when_scoped_phone_metric_exists():
    """Regression: selector-less observed phone metrics must not publish beside scoped ones.

    That duplicate shipped as an unscoped clickInteraction listener and made every
    CTA appear healed after a phone/whatsapp-only deploy.
    """
    from core.contract.goal_generator import SOURCE_BLUEPRINT_GENERATED
    from core.contract.goal_generator_from_observed import SOURCE_OBSERVED_DATALAYER
    from core.heal.launch.core.metrics_matcher import (
        count_deployable_rules,
        upsert_metrics_into_goals,
    )

    goals = [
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
                                    "metric_name": "Click to Phone [eabd1d]",
                                    "metadata": {
                                        "interaction_filter_key": "click_phone",
                                        "source": SOURCE_BLUEPRINT_GENERATED,
                                        "element_selector": 'a[href^="tel:"]',
                                        "heal_condition_source": (
                                            'return subtype === "click to phone";'
                                        ),
                                        "trigger_mode": "listen",
                                    },
                                    "events": [
                                        {
                                            "event_name": "Click to Phone",
                                            "datalayer_event_name": "clickInteraction",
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
    upsert_metrics_into_goals(
        goals,
        category_name="Button / CTA",
        kpi_name="Click to Phone",
        metrics=[
            {
                "metric_name": "Click to Phone",
                "metadata": {
                    "interaction_filter_key": "click_phone",
                    "source": SOURCE_OBSERVED_DATALAYER,
                    "trigger_mode": "listen",
                },
                "events": [
                    {
                        "event_name": "Click to Phone",
                        "datalayer_event_name": "clickInteraction",
                        "event_trigger_type": "Click",
                    }
                ],
            }
        ],
    )
    assert count_deployable_rules(goals) == 1
    metric = goals[0]["kpi_categories"][0]["kpis"][0]["metrics"][0]
    assert metric["metadata"]["element_selector"] == 'a[href^="tel:"]'
    assert metric["metadata"]["heal_condition_source"]


def test_phone_exit_link_deploy_plan_rules_all_have_scope_conditions():
    """Phone/WhatsApp listen heals must never emit an unscoped clickInteraction rule."""
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    push = {
        "event": "clickInteraction",
        "click": {"subtype": "Click to phone", "label": "+91 1800 123 4567"},
    }
    row = {
        "scenario_id": "click_to_phone_tracking",
        "row_key": "click_to_phone_tracking::about",
        "storage_key": "click_to_phone_tracking::about",
        "category": "Button / CTA",
        "scenario_title": "+91 1800 123 4567",
        "status": "WARN",
        "gap_code": "exit_link",
        "interaction_filter_key": "click_phone",
        "source_url": "https://example.test/about.html",
        "discovery_id": "disc-click-phone",
        "element_metadata": {
            "selector": 'a[href^="tel:"]',
            "discovery_id": "disc-click-phone",
            "href": "tel:+9118001234567",
        },
        "element_context": {
            "selector": 'a[href^="tel:"]',
            "selector_unique": True,
            "selector_source": "href",
            "href": "tel:+9118001234567",
        },
        "observed_contract": {"datalayer_pushes": [push]},
        "expected_contract": {
            "interaction_filter_key": "click_phone",
            "platform": "adobe_launch",
            "datalayer_event_name": "clickInteraction",
            "datalayer_root": "click",
            "event_trigger_type": "Click",
            "beacon_type": "link",
            "required_field_paths": ["click.label", "click.subtype"],
            "expected_datalayer_push": push,
            "scenario_id": "click_to_phone_tracking",
            "discovery_id": "disc-click-phone",
            "provenance": {"contract_source": "site_observed"},
        },
    }
    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "scenario_ids": ["click_to_phone_tracking"],
            "issue_types": ["Button / CTA"],
            "heal_rows": [row],
            "original_audit_id": 613,
            "audit_session_id": "session-phone",
        },
    )
    scoped = plan.get("scoped_project_data") or {}
    listen_metrics = []
    for goal in scoped.get("goals") or []:
        for category in goal.get("kpi_categories") or []:
            for kpi in category.get("kpis") or []:
                for metric in kpi.get("metrics") or []:
                    meta = (
                        metric.get("metadata")
                        if isinstance(metric.get("metadata"), dict)
                        else {}
                    )
                    if str(meta.get("trigger_mode") or "").lower() == "listen":
                        listen_metrics.append(metric)
    assert listen_metrics, "expected phone listen metrics in deploy plan"
    for metric in listen_metrics:
        meta = metric["metadata"]
        assert meta.get("heal_condition_source"), (
            f"listen metric {metric.get('metric_name')!r} missing heal_condition_source"
        )


def test_enrich_scoped_project_data_prefers_observed_over_expected_contract():
    """Site push event name wins over a stale blueprint expected_contract."""
    heal_rows = [
        {
            "scenario_id": "button_click_tracking",
            "category": "Button / CTA",
            "interaction_filter_key": "button_click",
            "expected_contract": {
                "interaction_filter_key": "button_click",
                "platform": "adobe_launch",
                "datalayer_event_name": "internalcampaignClick",
                "datalayer_root": "internalCampaign",
                "event_trigger_type": "click",
                "beacon_type": "link",
                "required_field_paths": ["internalCampaign.ctatext"],
                "expected_datalayer_push": {
                    "event": "internalcampaignClick",
                    "internalCampaign": {"ctatext": "Subscribe"},
                },
            },
            "observed_contract": {
                "datalayer_pushes": [
                    {
                        "event": "clickInteraction",
                        "clickInteraction": {
                            "label": "Subscribe",
                            "category": "Button click",
                        },
                    }
                ],
            },
        }
    ]
    scoped = enrich_scoped_project_data_with_contracts({"goals": []}, {"heal_rows": heal_rows})
    goals = scoped.get("goals") or []
    assert goals
    event_names = set()
    for goal in goals:
        for category in goal.get("kpi_categories") or []:
            for kpi in category.get("kpis") or []:
                for metric in kpi.get("metrics") or []:
                    for event in metric.get("events") or []:
                        name = str(event.get("datalayer_event_name") or "").strip()
                        if name:
                            event_names.add(name)
    assert "clickInteraction" in event_names
    assert "internalcampaignClick" not in event_names


def test_build_adobe_deploy_plan_from_site_aligned_contracts():
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan
    from core.heal.launch.core.metrics_matcher import (
        count_deployable_rules,
        list_metric_specs_from_goals,
    )
    from core.contract.comparator import GAP_MISSING_FIELD, GAP_WRONG_EVENT

    heal_rows = [
        {
            "scenario_id": "click_to_phone_tracking",
            "category": "Button / CTA",
            "interaction_filter_key": "click_phone",
            "gap_code": GAP_MISSING_FIELD,
            "expected_contract": _phone_contract_dict(),
            "element_context": {"tag_name": "a", "href": "tel:+123"},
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
                    "event": "clickInteraction",
                    "clickInteraction": {
                        "category": "Click to WhatsApp",
                        "label": "Chat on WhatsApp",
                    },
                },
            },
            "element_context": {"tag_name": "a", "href": "https://wa.me/1"},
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
                    "event": "clickInteraction",
                    "clickInteraction": {
                        "category": "Click to top",
                        "label": "Scroll to top",
                    },
                },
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
    assert {spec["event_name"] for spec in specs} == {"clickInteraction"}

    data_element_action = next(
        action
        for action in plan.get("contract_actions") or []
        if action.get("action_type") == "launch_data_element"
    )
    paths = [
        item["path"]
        for item in data_element_action.get("payload", {}).get("data_elements") or []
    ]
    assert paths == ["clickInteraction.label", "clickInteraction.category"]


def test_ensure_expected_contract_invents_blueprint_when_missing():
    """Heal rows without Define Goals / observed pushes still get a blueprint contract."""
    row = ensure_expected_contract_on_heal_row(
        {
            "scenario_id": "cdp_launch_hover_dropdown_1",
            "interaction_filter_key": "hover_dropdown",
            "category": "Hover",
        },
        platform="adobe_launch",
    )
    contract = row.get("expected_contract")
    assert isinstance(contract, dict)
    assert str(contract.get("datalayer_event_name") or "").strip()
    assert str(contract.get("interaction_filter_key") or "") == "hover_dropdown"
    assert str(contract.get("platform") or "") == "adobe_launch"
    provenance = contract.get("provenance") or {}
    assert provenance.get("contract_source") == "blueprint_structural"


def test_ensure_expected_contract_resolves_opaque_scenario_from_title():
    """scenario_23-style ids still invent via scenario_title (breadcrumb)."""
    row = ensure_expected_contract_on_heal_row(
        {
            "scenario_id": "scenario_23",
            "scenario_title": "Adobe Analytics Breadcrumb Navigation",
            "category": "Navigation",
            "gap_code": GAP_MISSING_TRACKING,
        },
        platform="adobe_launch",
    )
    contract = row.get("expected_contract")
    assert isinstance(contract, dict), "title should resolve breadcrumb_navigation"
    assert str(row.get("interaction_filter_key") or "") == "breadcrumb_navigation"
    assert str(contract.get("datalayer_event_name") or "").strip()
    assert (contract.get("provenance") or {}).get("contract_source") == "blueprint_structural"


def test_ensure_expected_contract_repairs_nested_push_without_root():
    """Signup-style prescription: nested clickInteraction, root-only paths, no root."""
    row = ensure_expected_contract_on_heal_row(
        {
            "scenario_id": "scenario_1",
            "scenario_title": "Signup",
            "category": "Tag Presence Audit",
            "gap_code": "missing_datalayer",
            "event_name_approved": True,
            "data_layer_namespace": "adobeDataLayer",
            "expected_contract": {
                "platform": "adobe_launch",
                "datalayer_event_name": "clickInteraction",
                "event_trigger_type": "click",
                "required_field_paths": ["clickInteraction"],
                "expected_datalayer_push": {
                    "event": "clickInteraction",
                    "clickInteraction": {
                        "label": "Signup",
                        "category": "Authentication",
                        "subtype": "Authentication",
                    },
                },
                "provenance": {"contract_source": "legacy_unverified"},
            },
            "element_metadata": {
                "tag": "a",
                "selector": "a.signup",
                "selector_source": "css",
                "selector_unique": True,
                "text": "Signup",
            },
        },
        platform="adobe_launch",
    )
    contract = row.get("expected_contract") or {}
    assert str(contract.get("datalayer_root") or "") == "clickInteraction"
    assert any("." in str(p) for p in (contract.get("required_field_paths") or []))
    assert str(row.get("interaction_filter_key") or "") == "signup"


def test_build_adobe_deploy_plan_authorizes_signup_incomplete_prescription():
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "platform": "adobe_launch",
            "scenario_ids": ["scenario_1"],
            "heal_rows": [
                {
                    "scenario_id": "scenario_1",
                    "scenario_title": "Signup",
                    "category": "Tag Presence Audit",
                    "gap_code": "missing_datalayer",
                    "event_name_approved": True,
                    "data_layer_namespace": "adobeDataLayer",
                    "expected_contract": {
                        "platform": "adobe_launch",
                        "datalayer_event_name": "clickInteraction",
                        "event_trigger_type": "click",
                        "required_field_paths": ["clickInteraction"],
                        "expected_datalayer_push": {
                            "event": "clickInteraction",
                            "clickInteraction": {
                                "label": "Signup",
                                "category": "Authentication",
                                "subtype": "Authentication",
                            },
                        },
                        "provenance": {"contract_source": "legacy_unverified"},
                    },
                    "element_metadata": {
                        "tag": "a",
                        "selector": "a.signup",
                        "selector_source": "css",
                        "selector_unique": True,
                        "text": "Signup",
                    },
                }
            ],
            "define_goals_contract_confirmed": True,
            "original_audit_id": 2864,
            "audit_session_id": "audit_session_signup",
        },
    )
    assert (plan.get("provenance_validation") or {}).get("publish_authorized") is True
    trigger = plan.get("trigger_mode_validation") or {}
    assert trigger.get("publish_authorized") is True, trigger.get("blockers")
    assert not any(
        str(b.get("trigger_mode_reason") or "") == "payload_contract_incomplete"
        for b in (trigger.get("blockers") or [])
    )


def test_ensure_expected_contract_replaces_incomplete_legacy_prescription():
    """Flat clickInteraction prescription without root/paths blocked inject; replace it."""
    row = ensure_expected_contract_on_heal_row(
        {
            "scenario_id": "scenario_4",
            "scenario_title": "Forgot password",
            "category": "Authentication",
            "gap_code": "missing_datalayer",
            "expected_contract": {
                "datalayer_event_name": "clickInteraction",
                "expected_datalayer_push": {
                    "event": "clickInteraction",
                    "label": "Forgot password",
                    "category": "Authentication",
                    "subtype": "Authentication",
                },
                "provenance": {
                    "contract_source": "legacy_unverified",
                    "publish_authorized": False,
                },
            },
            "element_metadata": {
                "tag": "a",
                "selector": "a.forgot-password",
                "selector_source": "css",
                "selector_unique": True,
                "text": "Forgot password",
            },
        },
        platform="adobe_launch",
    )
    contract = row.get("expected_contract")
    assert isinstance(contract, dict)
    assert str(row.get("interaction_filter_key") or "") == "forgot_password"
    assert str(contract.get("datalayer_root") or "").strip()
    assert list(contract.get("required_field_paths") or [])
    assert (contract.get("provenance") or {}).get("contract_source") == "blueprint_structural"


def test_build_adobe_deploy_plan_authorizes_incomplete_forgot_password_heal():
    """Regression: trigger_mode payload_contract_incomplete on Forgot password."""
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "platform": "adobe_launch",
            "scenario_ids": ["scenario_4"],
            "heal_rows": [
                {
                    "scenario_id": "scenario_4",
                    "scenario_title": "Forgot password",
                    "category": "Authentication",
                    "gap_code": "missing_datalayer",
                    "expected_contract": {
                        "datalayer_event_name": "clickInteraction",
                        "expected_datalayer_push": {
                            "event": "clickInteraction",
                            "label": "Forgot password",
                            "category": "Authentication",
                            "subtype": "Authentication",
                        },
                        "provenance": {"contract_source": "legacy_unverified"},
                    },
                    "element_metadata": {
                        "tag": "a",
                        "selector": "a.forgot-password",
                        "selector_source": "css",
                        "selector_unique": True,
                        "text": "Forgot password",
                    },
                }
            ],
            "define_goals_contract_confirmed": True,
            "original_audit_id": 2864,
            "audit_session_id": "audit_session_forgot",
        },
    )
    provenance = plan.get("provenance_validation") or {}
    assert provenance.get("publish_authorized") is True, provenance.get("blockers")
    trigger = plan.get("trigger_mode_validation") or {}
    assert trigger.get("publish_authorized") is True, trigger.get("blockers")
    assert not any(
        str(b.get("trigger_mode_reason") or "") == "payload_contract_incomplete"
        for b in (trigger.get("blockers") or [])
    )


def test_build_adobe_deploy_plan_authorizes_blueprint_invent_without_saved_goals():
    """Regression: contract_provenance_not_authorized / expected_contract_missing."""
    from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "platform": "adobe_launch",
            "scenario_ids": ["scenario_23"],
            "heal_rows": [
                {
                    "scenario_id": "scenario_23",
                    "scenario_title": "Adobe Analytics Breadcrumb Navigation",
                    "category": "Navigation",
                    "gap_code": GAP_MISSING_TRACKING,
                    "element_metadata": {
                        "tag": "a",
                        "selector": "nav[aria-label='breadcrumb'] a",
                        "selector_source": "css",
                        "selector_unique": True,
                    },
                }
            ],
            "define_goals_contract_confirmed": True,
            "original_audit_id": 1700,
            "audit_session_id": "audit_session_breadcrumb",
        },
    )
    provenance = plan.get("provenance_validation") or {}
    assert provenance.get("publish_authorized") is True, provenance.get("blockers")
    assert not provenance.get("blockers")
    decisions = provenance.get("decisions") or []
    assert decisions
    assert decisions[0].get("contract_source") == "blueprint_structural"


def test_scope_project_data_invents_metrics_without_saved_goals():
    """Empty project goals + heal rows → blueprint metrics → deploy validation passes."""
    heal_rows = [
        {
            "scenario_id": "cdp_launch_button_click_1",
            "interaction_filter_key": "button_click",
            "category": "Button / CTA",
            "gap_code": GAP_MISSING_TRACKING,
        },
        {
            "scenario_id": "cdp_launch_hover_dropdown_1",
            "interaction_filter_key": "hover_dropdown",
            "category": "Hover",
            "gap_code": GAP_MISSING_TRACKING,
        },
    ]
    heal_context = {
        "platform": "adobe_launch",
        "scenario_ids": [row["scenario_id"] for row in heal_rows],
        "heal_rows": heal_rows,
    }
    scoped = scope_project_data_for_heal({"goals": []}, heal_context)
    assert scoped.get("goals"), "blueprint metrics should be merged into empty goals"
    error = validate_heal_deploy_project_data(scoped, heal_context)
    assert error is None, error
