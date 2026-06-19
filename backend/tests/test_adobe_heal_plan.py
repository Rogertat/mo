from services.adobe_heal_plan import (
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
