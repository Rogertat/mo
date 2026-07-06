from services.launch_auto_heal.core.metrics_matcher import (
    count_deployable_rules,
    count_heal_ready_rules,
    find_matching_metric_for_row,
    heal_row_matches_metric,
    list_metric_specs_from_goals,
    prune_goals_to_selection_keys,
)
from services.launch_auto_heal.core.deploy_plan import (
    infrastructure_heal_requires_pageload_metric,
    scope_project_data_for_heal,
    validate_heal_deploy_project_data,
)
from services.launch_auto_heal.core.scenario_registry import heal_selection_requires_tracking_rules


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


def test_heal_row_matches_internal_campaign_click_for_button_summary():
    goals = [
        {
            "goal_name": "Engagement",
            "kpi_categories": [
                {
                    "kpi_category_name": "Traffic and Engagement",
                    "kpis": [
                        {
                            "kpi_name": "CTR",
                            "metrics": [
                                {
                                    "metric_name": "Internal Campaign Click",
                                    "events": [
                                        {
                                            "datalayer_event_name": "internalcampaignClick",
                                            "event_trigger_type": "Pageload",
                                        }
                                    ],
                                }
                            ],
                            "dimensions": [
                                {
                                    "dimension_name": "Internal Campaign CTA Text",
                                    "evars": [
                                        {
                                            "evar_name": "eVar22",
                                            "data_layer_path": ["internalCampaign.ctatext"],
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
    specs = list_metric_specs_from_goals(goals)
    cta_metric = next(spec for spec in specs if spec["metric_name"] == "Internal Campaign Click")
    assert heal_row_matches_metric(
        cta_metric,
        {"scenario_id": "button_tracking_summary", "category": "Button Click Tracking"},
    )


def test_heal_row_matches_form_start_by_trigger_type():
    specs = list_metric_specs_from_goals(_sample_project_data()["goals"])
    form_start = next(spec for spec in specs if spec["metric_name"] == "Form Start")
    assert heal_row_matches_metric(
        form_start,
        {"scenario_id": "form_tracking_1_formStart", "category": "Form & Engagement"},
    )


def test_heal_row_matches_rsid_infrastructure_with_cta_pageload_metric():
    goals = [
        {
            "goal_name": "Engagement",
            "kpi_categories": [
                {
                    "kpi_category_name": "Traffic and Engagement",
                    "kpis": [
                        {
                            "kpi_name": "CTR",
                            "metrics": [
                                {
                                    "metric_name": "Internal Campaign Click",
                                    "events": [
                                        {
                                            "datalayer_event_name": "internalcampaignClick",
                                            "event_trigger_type": "Pageload",
                                        }
                                    ],
                                }
                            ],
                            "dimensions": [
                                {
                                    "dimension_name": "Internal Campaign CTA Text",
                                    "evars": [
                                        {
                                            "evar_name": "eVar22",
                                            "data_layer_path": ["internalCampaign.ctatext"],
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
    specs = list_metric_specs_from_goals(goals)
    cta_metric = next(spec for spec in specs if spec["metric_name"] == "Internal Campaign Click")
    assert heal_row_matches_metric(
        cta_metric,
        {"scenario_id": "rsid_detection", "category": "Library validation"},
    )


def test_heal_row_does_not_match_page404_with_cta_pageload_metric():
    goals = [
        {
            "goal_name": "Engagement",
            "kpi_categories": [
                {
                    "kpi_category_name": "Traffic and Engagement",
                    "kpis": [
                        {
                            "kpi_name": "CTR",
                            "metrics": [
                                {
                                    "metric_name": "Internal Campaign Click",
                                    "events": [
                                        {
                                            "datalayer_event_name": "internalcampaignClick",
                                            "event_trigger_type": "Pageload",
                                        }
                                    ],
                                }
                            ],
                            "dimensions": [
                                {
                                    "dimension_name": "Internal Campaign CTA Text",
                                    "evars": [
                                        {
                                            "evar_name": "eVar22",
                                            "data_layer_path": ["internalCampaign.ctatext"],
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
    specs = list_metric_specs_from_goals(goals)
    cta_metric = next(spec for spec in specs if spec["metric_name"] == "Internal Campaign Click")
    assert not heal_row_matches_metric(
        cta_metric,
        {"scenario_id": "page404_error_tagging", "category": "Error Detection"},
    )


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


def test_validate_heal_deploy_rejects_dimensions_without_metric_events():
    only_dimensions = {
        "goals": [
            {
                "kpi_categories": [
                    {
                        "kpis": [
                            {
                                "kpi_name": "Form KPI",
                                "metrics": [],
                                "dimensions": [
                                    {
                                        "dimension_name": "Form Name",
                                        "evars": [
                                            {
                                                "evar_name": "eVar1",
                                                "data_layer_path": ["form.name"],
                                            }
                                        ],
                                    }
                                ],
                            }
                        ]
                    }
                ]
            }
        ]
    }
    heal_context = {"scenario_ids": ["form_tracking_1_formStart"]}
    assert heal_selection_requires_tracking_rules(heal_context)
    message = validate_heal_deploy_project_data(only_dimensions, heal_context)
    assert message is not None
    assert "Data elements alone" in message


def test_find_matching_metric_for_beacon_infrastructure_prefers_page_pageload():
    goals = [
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
                                            "datalayer_event_name": "formLoad",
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
                                            "datalayer_event_name": "pageLoad",
                                            "datalayer_path": ["page.pageType"],
                                            "event_trigger_type": "Pageload",
                                        }
                                    ],
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    ]
    specs = list_metric_specs_from_goals(goals)
    row = {"scenario_id": "adobe_analytics_beacons", "category": "Tag Presence Audit"}
    matched = find_matching_metric_for_row(specs, row)
    assert matched is not None
    assert matched["metric_name"] == "Page View"


def test_find_matching_metric_for_pagename_detection_prefers_page_over_form():
    goals = [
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
                                            "datalayer_event_name": "formLoad",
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
                                            "datalayer_event_name": "pageLoad",
                                            "datalayer_path": ["page.pageName"],
                                            "event_trigger_type": "Pageload",
                                        }
                                    ],
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    ]
    specs = list_metric_specs_from_goals(goals)
    row = {"scenario_id": "pagename_detection", "category": "Library validation"}
    matched = find_matching_metric_for_row(specs, row)
    assert matched is not None
    assert matched["metric_name"] == "Page View"


def test_prune_goals_keeps_only_dimensions_referenced_by_selected_metric():
    from services.launch_auto_heal.core.deploy_plan import scope_project_data_for_heal

    project_data = {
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
                                                "datalayer_event_name": "formLoad",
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
                                                "datalayer_event_name": "pageLoad",
                                                "datalayer_path": ["page.pageName"],
                                                "event_trigger_type": "Pageload",
                                            }
                                        ],
                                    },
                                ],
                                "dimensions": [
                                    {
                                        "dimension_name": "Form Name",
                                        "evars": [
                                            {"evar_name": "eVar40", "data_layer_path": ["form.name"]}
                                        ],
                                    },
                                    {
                                        "dimension_name": "Form Category",
                                        "evars": [
                                            {"evar_name": "eVar41", "data_layer_path": ["form.category"]}
                                        ],
                                    },
                                    {
                                        "dimension_name": "Page Name",
                                        "evars": [
                                            {"evar_name": "eVar1", "data_layer_path": ["page.pageName"]}
                                        ],
                                    },
                                ],
                            }
                        ],
                    }
                ],
            }
        ]
    }
    scoped = scope_project_data_for_heal(
        project_data,
        {"scenario_ids": ["pagename_detection"], "issue_types": ["Library validation"]},
    )
    kpi = scoped["goals"][0]["kpi_categories"][0]["kpis"][0]
    assert len(kpi["metrics"]) == 1
    assert kpi["metrics"][0]["metric_name"] == "Page View"
    assert len(kpi["dimensions"]) == 1
    assert kpi["dimensions"][0]["dimension_name"] == "Page Name"


def test_prune_goals_to_selection_keys_by_metric_name():
    goals = _sample_project_data()["goals"]
    pruned = prune_goals_to_selection_keys(goals, {"name:Form KPI::Form Start"})
    metrics = pruned[0]["kpi_categories"][0]["kpis"][0]["metrics"]
    assert len(metrics) == 1
    assert metrics[0]["metric_name"] == "Form Start"
    assert count_deployable_rules(pruned) == 1
    assert count_heal_ready_rules(pruned) == 1


def test_infrastructure_heal_requires_pageload_metric_detects_pagename():
    heal_context = {"scenario_ids": ["pagename_detection"], "issue_types": ["Library validation"]}
    assert infrastructure_heal_requires_pageload_metric(heal_context) is True
    assert infrastructure_heal_requires_pageload_metric({"scenario_ids": ["form_tracking_1_formStart"]}) is False


def test_validate_infrastructure_heal_fails_without_pageload_metric():
    goals_only_form = [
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
                                            "datalayer_event_name": "formStart",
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
    heal_context = {"scenario_ids": ["pagename_detection"], "issue_types": ["Library validation"]}
    message = validate_heal_deploy_project_data({"goals": goals_only_form}, heal_context)
    assert message is not None
    assert "pageload metric" in message.lower()


def test_validate_infrastructure_heal_passes_with_pageload_metric():
    project_data = {
        "goals": [
            {
                "goal_name": "Conversion",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Page",
                        "kpis": [
                            {
                                "kpi_name": "Page KPI",
                                "metrics": [
                                    {
                                        "metric_name": "Page View",
                                        "events": [
                                            {
                                                "datalayer_event_name": "pageLoad",
                                                "datalayer_path": ["page.pageName"],
                                                "event_trigger_type": "Pageload",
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
    heal_context = {"scenario_ids": ["pagename_detection"], "issue_types": ["Library validation"]}
    scoped = scope_project_data_for_heal(project_data, heal_context)
    message = validate_heal_deploy_project_data(scoped, heal_context)
    assert message is None
