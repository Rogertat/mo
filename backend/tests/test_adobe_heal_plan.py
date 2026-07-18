from core.heal.launch.core.deploy_plan import (
    build_adobe_deploy_plan,
    parse_form_tracking_scenario,
    scope_project_data_for_heal,
)


def _sample_project_data():
    return {
        "goals": [
            {
                "goal_name": "Conversion",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Form",
                        "kpis": [
                            {
                                "kpi_name": "Form KPI",
                                "metrics": [
                                    {
                                        "metric_name": "Form Start",
                                        "events": [
                                            {
                                                "event_name": "Form Start Event",
                                                "datalayer_event_name": "formStart",
                                                "datalayer_path": ["form.name"],
                                                "event_trigger_type": "Focus",
                                            }
                                        ],
                                    },
                                    {
                                        "metric_name": "Form Submit",
                                        "events": [
                                            {
                                                "event_name": "Form Submit Event",
                                                "datalayer_event_name": "formSubmit",
                                                "datalayer_path": ["form.name"],
                                                "event_trigger_type": "Submit",
                                            }
                                        ],
                                    },
                                ],
                                "dimensions": [
                                    {
                                        "dimension_name": "Form Name",
                                        "evars": [
                                            {"evar_name": "eVar1", "data_layer_path": ["form.name"]}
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


def test_parse_form_tracking_scenario():
    parsed = parse_form_tracking_scenario("form_tracking_2_formStart")
    assert parsed == {
        "form_index": 2,
        "phase": "formStart",
        "phase_key": "formstart",
    }


def test_scope_project_data_for_heal_filters_form_phase():
    scoped = scope_project_data_for_heal(
        _sample_project_data(),
        {
            "scenario_ids": ["form_tracking_1_formStart"],
            "issue_types": ["Form"],
        },
    )
    metrics = scoped["goals"][0]["kpi_categories"][0]["kpis"][0]["metrics"]
    assert len(metrics) == 1
    assert metrics[0]["metric_name"] == "Form Start"


def _pageload_form_metrics_project_data():
    return {
        "goals": [
            {
                "goal_name": "Conversion",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Form",
                        "kpis": [
                            {
                                "kpi_name": "Conversion Rate",
                                "metrics": [
                                    {
                                        "metric_id": 1,
                                        "metric_name": "Form Load",
                                        "events": [
                                            {
                                                "event_name": "Form Load Event",
                                                "datalayer_event_name": "formLoad",
                                                "datalayer_path": ["form.name"],
                                                "event_trigger_type": "Pageload",
                                            }
                                        ],
                                    },
                                    {
                                        "metric_id": 2,
                                        "metric_name": "Form Complete",
                                        "events": [
                                            {
                                                "event_name": "Form Complete Event",
                                                "datalayer_event_name": "formComplete",
                                                "datalayer_path": ["form.name"],
                                                "event_trigger_type": "Pageload",
                                            }
                                        ],
                                    },
                                    {
                                        "metric_id": 99,
                                        "metric_name": "Page View",
                                        "events": [
                                            {
                                                "event_name": "Page View Event",
                                                "datalayer_event_name": "pageLoad",
                                                "datalayer_path": ["page.pageType"],
                                                "event_trigger_type": "Pageload",
                                            }
                                        ],
                                    },
                                ],
                                "dimensions": [
                                    {
                                        "dimension_name": "Form Name",
                                        "evars": [
                                            {"evar_name": "eVar1", "data_layer_path": ["form.name"]}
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


def test_scope_project_data_for_heal_selects_one_metric_for_beacon_infrastructure():
    scoped = scope_project_data_for_heal(
        _pageload_form_metrics_project_data(),
        {"scenario_ids": ["adobe_analytics_beacons"], "issue_types": ["Tag presence"]},
    )
    metrics = scoped["goals"][0]["kpi_categories"][0]["kpis"][0]["metrics"]
    assert len(metrics) == 1
    assert metrics[0]["metric_name"] == "Page View"


def test_resolve_scoped_project_data_reapplies_server_scope_over_client_payload():
    from core.heal.launch.core.deploy_plan import resolve_scoped_project_data_for_heal

    project_data = _pageload_form_metrics_project_data()
    client_scoped = {
        **project_data,
        "goals": project_data["goals"],
    }

    resolved = resolve_scoped_project_data_for_heal(
        project_data,
        {
            "scenario_ids": ["adobe_analytics_beacons"],
            "scoped_project_data": client_scoped,
        },
    )
    metrics = resolved["goals"][0]["kpi_categories"][0]["kpis"][0]["metrics"]
    assert len(metrics) == 1
    assert metrics[0]["metric_name"] == "Page View"


def _phone_whatsapp_goals_project_data():
    def _phone_metric(metric_id: int):
        return {
            "metric_id": metric_id,
            "metric_name": "Click to Phone",
            "events": [
                {
                    "event_name": "Click to Phone",
                    "datalayer_event_name": "internalcampaignClick",
                    "datalayer_path": ["internalCampaign.ctatext"],
                    "event_trigger_type": "Click",
                }
            ],
        }

    def _whatsapp_metric(metric_id: int):
        return {
            "metric_id": metric_id,
            "metric_name": "Click to WhatsApp",
            "events": [
                {
                    "event_name": "Click to WhatsApp",
                    "datalayer_event_name": "internalcampaignClick",
                    "datalayer_path": ["internalCampaign.ctatext"],
                    "event_trigger_type": "Click",
                }
            ],
        }

    return {
        "goals": [
            {
                "goal_name": "Engagement Tracking",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Engagement",
                        "kpis": [
                            {
                                "kpi_name": "Internal Campaign Click",
                                "metrics": [
                                    {
                                        "metric_id": 1,
                                        "metric_name": "CTA Clicks",
                                        "events": [
                                            {
                                                "event_name": "CTA Clicks",
                                                "datalayer_event_name": "internalcampaignClick",
                                                "datalayer_path": ["internalCampaign.ctatext"],
                                                "event_trigger_type": "click",
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            },
            {
                "goal_name": "Audit Prescription",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Button / CTA",
                        "kpis": [
                            {
                                "kpi_name": "Click to Phone",
                                "metrics": [_phone_metric(2), _phone_metric(3)],
                                "dimensions": [],
                            },
                            {
                                "kpi_name": "Click to WhatsApp",
                                "metrics": [_whatsapp_metric(4), _whatsapp_metric(5)],
                                "dimensions": [],
                            },
                        ],
                    }
                ],
            },
        ]
    }


def test_scope_project_data_for_phone_whatsapp_excludes_cta_clicks_and_dedupes():
    scoped = scope_project_data_for_heal(
        _phone_whatsapp_goals_project_data(),
        {
            "scenario_ids": [
                "click_to_phone_tracking",
                "click_to_whatsapp_tracking",
            ],
            "issue_types": ["Button / CTA"],
        },
    )
    metric_names = []
    for goal in scoped.get("goals") or []:
        for category in goal.get("kpi_categories") or []:
            for kpi in category.get("kpis") or []:
                for metric in kpi.get("metrics") or []:
                    metric_names.append(metric["metric_name"])
    assert metric_names == ["Click to Phone", "Click to WhatsApp"]


def test_apply_scoped_goals_replaces_root_goals():
    from core.heal.launch.core.deploy_plan import apply_scoped_goals_to_xdr_config

    xdr = {
        "goals": [{"goal_name": "Full", "kpi_categories": []}],
        "project_domain": "example.com",
    }
    scoped = {
        "goals": [{"goal_name": "Scoped", "kpi_categories": []}],
        "project_domain": "example.com",
    }
    merged = apply_scoped_goals_to_xdr_config(xdr, scoped)
    assert merged["goals"][0]["goal_name"] == "Scoped"


def test_apply_scoped_goals_overwrites_nested_details_goals():
    from core.heal.launch.core.deploy_plan import apply_scoped_goals_to_xdr_config

    xdr = {
        "goals": [{"goal_name": "Root Full", "kpi_categories": []}],
        "details": {
            "goals": [
                {"goal_name": "Details Full CTA", "kpi_categories": []},
                {"goal_name": "Details Hover", "kpi_categories": []},
            ],
            "project_title": "XeraBank",
        },
    }
    scoped = {
        "goals": [{"goal_name": "Page Load Only", "kpi_categories": []}],
        "project_domain": "xerabank.xerago.com",
    }
    merged = apply_scoped_goals_to_xdr_config(xdr, scoped)
    assert merged["goals"][0]["goal_name"] == "Page Load Only"
    assert len(merged["details"]["goals"]) == 1
    assert merged["details"]["goals"][0]["goal_name"] == "Page Load Only"
    assert merged["details"]["project_title"] == "XeraBank"


def _cta_hover_pageload_project_data():
    return {
        "goals": [
            {
                "goal_name": "Engagement Tracking",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Engagement",
                        "kpis": [
                            {
                                "kpi_name": "Internal Campaign Click",
                                "metrics": [
                                    {
                                        "metric_id": 1,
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
                                "dimensions": [],
                            },
                            {
                                "kpi_name": "Hover Engagement",
                                "metrics": [
                                    {
                                        "metric_id": 2,
                                        "metric_name": "Hover Events",
                                        "events": [
                                            {
                                                "event_name": "Hover Events",
                                                "datalayer_event_name": "hoverInteraction",
                                                "datalayer_path": ["hover.name"],
                                                "event_trigger_type": "Mouseover",
                                            }
                                        ],
                                    }
                                ],
                                "dimensions": [],
                            },
                        ],
                    }
                ],
            },
            {
                "goal_name": "Audit Prescription",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Page",
                        "kpis": [
                            {
                                "kpi_name": "Page Load",
                                "metrics": [
                                    {
                                        "metric_id": 3,
                                        "metric_name": "Page Load",
                                        "events": [
                                            {
                                                "event_name": "Page Load",
                                                "datalayer_event_name": "pageLoad",
                                                "datalayer_path": ["pageInfo.name"],
                                                "event_trigger_type": "Page Load",
                                            }
                                        ],
                                    }
                                ],
                                "dimensions": [],
                            }
                        ],
                    }
                ],
            },
        ]
    }


def test_infrastructure_heal_scopes_out_cta_and_hover_metrics():
    from core.heal.launch.core.deploy_plan import (
        filter_rules_for_heal_selection,
        scope_project_data_for_heal,
    )

    heal_context = {
        "scenario_ids": [
            "adobe_analytics_beacons",
            "rsid_detection",
            "pagename_detection",
            "page404_error_tagging",
        ],
        "issue_types": ["Tag presence", "Library validation", "Error page"],
        # Extra CTA/Hover rows must NOT broaden a page_load infrastructure selection.
        "heal_rows": [
            {
                "scenario_id": "adobe_analytics_beacons",
                "category": "Tag presence",
            },
            {
                "scenario_id": "button_click_tracking",
                "category": "Button / CTA",
                "interaction_filter_key": "button_click",
            },
            {
                "scenario_id": "hover_tracking",
                "category": "Hover",
                "interaction_filter_key": "hover",
            },
        ],
    }
    scoped = scope_project_data_for_heal(_cta_hover_pageload_project_data(), heal_context)
    metric_names = []
    for goal in scoped.get("goals") or []:
        for category in goal.get("kpi_categories") or []:
            for kpi in category.get("kpis") or []:
                for metric in kpi.get("metrics") or []:
                    metric_names.append(metric["metric_name"])
    assert metric_names == ["Page Load"]

    filtered = filter_rules_for_heal_selection(
        [
            {"rule_name": "CTA", "trigger_type": "click"},
            {"rule_name": "Hover", "trigger_type": "mouseover"},
            {"rule_name": "Page Load", "trigger_type": "Page Load"},
        ],
        heal_context,
    )
    assert [r["rule_name"] for r in filtered] == ["Page Load"]


def test_click_heal_scopes_out_hover_and_pageload_rules():
    from core.heal.launch.core.deploy_plan import filter_rules_for_heal_selection

    filtered = filter_rules_for_heal_selection(
        [
            {"rule_name": "CTA", "trigger_type": "click"},
            {"rule_name": "Hover", "trigger_type": "mouseover"},
            {"rule_name": "Page Load", "trigger_type": "pageload"},
        ],
        {
            "scenario_ids": ["button_click_tracking"],
            "heal_rows": [
                {
                    "scenario_id": "button_click_tracking",
                    "category": "Button / CTA",
                    "interaction_filter_key": "button_click",
                }
            ],
        },
    )
    assert [r["rule_name"] for r in filtered] == ["CTA"]


def test_build_adobe_deploy_plan_includes_form_context():
    plan = build_adobe_deploy_plan(
        _sample_project_data(),
        {
            "scenario_ids": ["form_tracking_2_formStart"],
            "row_keys": ["https://example.com::Form::form_tracking_2_formStart::0"],
            "urls": ["https://example.com/apply"],
            "issue_types": ["Form"],
        },
    )
    assert plan["scenario_ids"] == ["form_tracking_2_formStart"]
    assert len(plan["form_contexts"]) == 1
    ctx = plan["form_contexts"][0]
    assert ctx["form_index"] == 2
    assert ctx["phase"] == "formStart"
    assert ctx["matched_metric"] == "Form Start"
    assert ctx["datalayer_event_name"] == "formStart"
    assert any(a["type"] == "library_build" for a in plan["actions"])


def test_scope_click_to_phone_collapses_multi_event_metric_to_one_rule():
    from core.heal.launch.core.metrics_matcher import count_deployable_rules

    phone_metric = {
        "metric_id": 10,
        "metric_name": "Click to Phone",
        "metadata": {"interaction_filter_key": "click_phone"},
        "events": [
            {
                "event_name": "Click to Phone",
                "datalayer_event_name": "internalcampaignClick",
                "event_trigger_type": "Click",
            }
            for _ in range(5)
        ],
    }
    project_data = {
        "goals": [
            {
                "goal_name": "Engagement",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Button / CTA",
                        "kpis": [
                            {
                                "kpi_name": "Click to Phone",
                                "metrics": [phone_metric],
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
            "expected_contract": {
                "interaction_filter_key": "click_phone",
                "datalayer_event_name": "internalcampaignClick",
                "datalayer_root": "internalCampaign",
                "event_trigger_type": "click",
                "expected_datalayer_push": {
                    "internalCampaign": {"category": "Phone Click"},
                },
            },
        }
    ]
    scoped = scope_project_data_for_heal(
        project_data,
        {"scenario_ids": ["click_to_phone_tracking"], "heal_rows": heal_rows},
    )
    assert count_deployable_rules(scoped.get("goals") or []) == 1


def test_scope_click_to_phone_collapses_duplicate_goals_to_one_rule():
    from core.contract.goal_generator import SOURCE_BLUEPRINT_GENERATED
    from core.contract.goal_generator_from_observed import SOURCE_OBSERVED_DATALAYER
    from core.heal.launch.core.metrics_matcher import count_deployable_rules

    def _phone_goal(
        *,
        source: str,
        event_name: str,
        dimension_names: list[str],
        goal_index: int,
    ) -> dict:
        dimensions = [
            {
                "dimension_name": name,
                "evars": [
                    {
                        "evar_name": f"eVar{index + 1}",
                        "data_layer_path": [name.lower().replace(" ", "")],
                    }
                ],
            }
            for index, name in enumerate(dimension_names)
        ]
        return {
            "goal_name": "Audit Prescription",
            "kpi_categories": [
                {
                    "kpi_category_name": "Button / CTA",
                    "kpis": [
                        {
                            "kpi_name": "Click to Phone",
                            "dimensions": dimensions,
                            "metrics": [
                                {
                                    "metric_id": -(100 + goal_index),
                                    "metric_name": "Click to Phone",
                                    "metadata": {
                                        "interaction_filter_key": "click_phone",
                                        "source": source,
                                    },
                                    "events": [
                                        {
                                            "event_name": "Click to Phone",
                                            "datalayer_event_name": event_name,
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

    project_data = {
        "goals": [
            _phone_goal(
                source=SOURCE_OBSERVED_DATALAYER,
                event_name="",
                dimension_names=[
                    "Href",
                    "Interaction Type",
                    "Label",
                    "Page",
                    "Timestamp",
                ],
                goal_index=1,
            ),
            _phone_goal(
                source=SOURCE_BLUEPRINT_GENERATED,
                event_name="internalcampaignClick",
                dimension_names=["CTA Text", "Category"],
                goal_index=2,
            ),
            _phone_goal(
                source=SOURCE_BLUEPRINT_GENERATED,
                event_name="internalcampaignClick",
                dimension_names=["CTA Text", "Category"],
                goal_index=3,
            ),
            _phone_goal(
                source=SOURCE_OBSERVED_DATALAYER,
                event_name="internalcampaignClick",
                dimension_names=[
                    "Href",
                    "Interaction Type",
                    "Label",
                    "Page",
                    "Timestamp",
                ],
                goal_index=4,
            ),
            _phone_goal(
                source=SOURCE_OBSERVED_DATALAYER,
                event_name="internalcampaignClick",
                dimension_names=[
                    "Href",
                    "Interaction Type",
                    "Label",
                    "Page",
                    "Timestamp",
                ],
                goal_index=5,
            ),
        ]
    }
    heal_rows = [
        {
            "scenario_id": "click_to_phone_tracking",
            "interaction_filter_key": "click_phone",
            "expected_contract": {
                "interaction_filter_key": "click_phone",
                "datalayer_event_name": "internalcampaignClick",
                "datalayer_root": "internalCampaign",
                "event_trigger_type": "click",
                "expected_datalayer_push": {
                    "internalCampaign": {"category": "Phone Click"},
                },
            },
        }
    ]

    scoped = scope_project_data_for_heal(
        project_data,
        {"scenario_ids": ["click_to_phone_tracking"], "heal_rows": heal_rows},
    )
    goals = scoped.get("goals") or []

    assert len(goals) == 1
    assert count_deployable_rules(goals) == 1
    metric = goals[0]["kpi_categories"][0]["kpis"][0]["metrics"][0]
    assert metric["metadata"]["source"] == SOURCE_BLUEPRINT_GENERATED
    assert metric["events"][0]["datalayer_event_name"] == "internalcampaignClick"


def _scroll_heal_project_data():
    scroll_subtype_kpis = [
        (
            "Horizontal Scroll",
            -109723,
            "horizontal_scroll",
            "horizontal_scroll_tracking",
        ),
        (
            "Infinite Scroll",
            -200001,
            "infinite_scroll",
            "infinite_scroll_tracking",
        ),
        (
            "Parallax Scroll",
            -200002,
            "parallax_scroll",
            "parallax_scroll_tracking",
        ),
        (
            "Scroll Reveal Animation",
            -200003,
            "scroll_reveal_animation",
            "scroll_reveal_animation_tracking",
        ),
        (
            "Sticky Scroll",
            -200004,
            "sticky_scroll",
            "sticky_scroll_tracking",
        ),
    ]
    return {
        "goals": [
            {
                "goal_name": "Engagement Tracking",
                "kpi_categories": [
                    {
                        "kpi_category_name": "CTA & Interaction Tracking",
                        "kpis": [
                            {
                                "kpi_name": "Internal Campaign Click",
                                "metrics": [
                                    {
                                        "metric_id": 11,
                                        "metric_name": "CTA Clicks",
                                        "events": [
                                            {
                                                "event_name": "internalcampaignClick",
                                                "datalayer_event_name": "internalcampaignClick",
                                                "event_trigger_type": "click",
                                            }
                                        ],
                                    }
                                ],
                                "dimensions": [],
                            },
                            {
                                "kpi_name": "Hover Engagement",
                                "metrics": [
                                    {
                                        "metric_id": 12,
                                        "metric_name": "Hover Events",
                                        "events": [
                                            {
                                                "event_name": "hoverInteraction",
                                                "datalayer_event_name": "hoverInteraction",
                                                "event_trigger_type": "mouseover",
                                            }
                                        ],
                                    }
                                ],
                                "dimensions": [],
                            },
                        ],
                    },
                    {
                        "kpi_category_name": "Button / CTA",
                        "kpis": [
                            {
                                "kpi_name": "Scroll Depth",
                                "metrics": [
                                    {
                                        "metric_id": -303343,
                                        "metric_name": "Scroll Depth",
                                        "metadata": {
                                            "source": "blueprint_generated",
                                            "interaction_filter_key": "scroll",
                                            "scenario_id": "scroll_depth_tracking",
                                        },
                                        "events": [
                                            {
                                                "event_name": "Scroll Depth",
                                                "datalayer_event_name": "Scroll Depth",
                                                "event_trigger_type": "Scroll",
                                            }
                                        ],
                                    }
                                ],
                                "dimensions": [],
                            }
                        ],
                    },
                    {
                        "kpi_category_name": "Scroll depth",
                        "kpis": [
                            {
                                "kpi_name": name,
                                "metrics": [
                                    {
                                        "metric_id": mid,
                                        "metric_name": name,
                                        "metadata": {
                                            "source": "blueprint_generated",
                                            "interaction_filter_key": fkey,
                                            "scenario_id": sid,
                                        },
                                        "events": [
                                            {
                                                "event_name": name,
                                                "datalayer_event_name": "scrollInteraction",
                                                "event_trigger_type": "Scroll",
                                                "datalayer_path": ["scroll", "scroll.subtype"],
                                            }
                                        ],
                                    }
                                ],
                                "dimensions": [],
                            }
                            for name, mid, fkey, sid in scroll_subtype_kpis
                        ]
                        + [
                            {
                                "kpi_name": "Form Interaction",
                                "metrics": [
                                    {
                                        "metric_id": -200005,
                                        "metric_name": "Form Interaction",
                                        "metadata": {
                                            "source": "blueprint_generated",
                                            "interaction_filter_key": "form",
                                            "scenario_id": "form_tracking_1_formStart",
                                        },
                                        "events": [
                                            {
                                                "event_name": "Form Interaction",
                                                "datalayer_event_name": "scrollInteraction",
                                                "event_trigger_type": "Scroll",
                                            }
                                        ],
                                    }
                                ],
                                "dimensions": [],
                            }
                        ],
                    },
                ],
            }
        ]
    }


def _scroll_heal_context(*, deploy_all_goals: bool = False):
    scenario_ids = [
        "scroll_depth_tracking",
        "horizontal_scroll_tracking",
        "infinite_scroll_tracking",
        "parallax_scroll_tracking",
        "scroll_reveal_animation_tracking",
        "sticky_scroll_tracking",
    ]
    filter_map = {
        "scroll_depth_tracking": "scroll",
        "horizontal_scroll_tracking": "horizontal_scroll",
        "infinite_scroll_tracking": "infinite_scroll",
        "parallax_scroll_tracking": "parallax_scroll",
        "scroll_reveal_animation_tracking": "scroll_reveal_animation",
        "sticky_scroll_tracking": "sticky_scroll",
    }
    return {
        "scenario_ids": scenario_ids,
        "issue_types": ["Scroll depth"],
        "deploy_all_goals": deploy_all_goals,
        "heal_rows": [
            {
                "scenario_id": sid,
                "category": "Form & Engagement Tracking Audit",
                "interaction_filter_key": filter_map[sid],
            }
            for sid in scenario_ids
        ],
    }


def test_scope_scroll_subtypes_excludes_cta_hover_and_form():
    scoped = scope_project_data_for_heal(
        _scroll_heal_project_data(),
        _scroll_heal_context(deploy_all_goals=False),
    )
    metric_names = []
    for goal in scoped.get("goals") or []:
        for category in goal.get("kpi_categories") or []:
            for kpi in category.get("kpis") or []:
                for metric in kpi.get("metrics") or []:
                    metric_names.append(metric["metric_name"])
    assert metric_names == [
        "Scroll Depth",
        "Horizontal Scroll",
        "Infinite Scroll",
        "Parallax Scroll",
        "Scroll Reveal Animation",
        "Sticky Scroll",
    ]


def test_build_adobe_deploy_plan_scoped_scroll_subtypes_only():
    from core.heal.launch.core.deploy_plan import filter_rules_for_heal_selection

    plan = build_adobe_deploy_plan(
        _scroll_heal_project_data(),
        _scroll_heal_context(deploy_all_goals=False),
    )
    rule_actions = [a for a in plan["actions"] if a.get("type") == "rule"]
    assert plan["deployable_rule_count"] == 6
    assert [a["metric"] for a in rule_actions] == [
        "Scroll Depth",
        "Horizontal Scroll",
        "Infinite Scroll",
        "Parallax Scroll",
        "Scroll Reveal Animation",
        "Sticky Scroll",
    ]
    assert {a["trigger"] for a in rule_actions} == {"Scroll"}
    assert "Form Interaction" not in {a["metric"] for a in rule_actions}

    filtered = filter_rules_for_heal_selection(
        [
            {"rule_name": "CTA", "trigger_type": "click"},
            {"rule_name": "Hover", "trigger_type": "mouseover"},
            {"rule_name": "Scroll Depth", "trigger_type": "scroll"},
        ],
        _scroll_heal_context(deploy_all_goals=False),
    )
    assert [r["rule_name"] for r in filtered] == ["Scroll Depth"]

