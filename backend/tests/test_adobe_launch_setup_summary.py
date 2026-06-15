from services.adobe_launch_setup_summary import (
    REQUIRED_LAUNCH_EXTENSIONS,
    _deploy_catalog_from_project,
    _extension_status,
)


def test_extension_status_marks_installed():
    required = REQUIRED_LAUNCH_EXTENSIONS
    installed = [{"id": "ext1", "name": "Adobe Analytics"}]
    rows = _extension_status(required, installed)
    analytics = next(r for r in rows if r["id"] == "adobe-analytics")
    assert analytics["installed"] is True
    core = next(r for r in rows if r["id"] == "core")
    assert core["installed"] is False


def test_deploy_catalog_from_define_goals():
    project_data = {
        "goals": [
            {
                "goal_name": "Engagement",
                "kpi_categories": [
                    {
                        "kpis": [
                            {
                                "kpi_name": "Forms",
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
                                "metrics": [
                                    {
                                        "metric_name": "Form Start",
                                        "events": [
                                            {
                                                "event_name": "formStart",
                                                "datalayer_event_name": "formStart",
                                                "event_trigger_type": "click",
                                                "event_scope": "Form",
                                            }
                                        ],
                                    }
                                ],
                            }
                        ]
                    }
                ],
            }
        ]
    }
    catalog = _deploy_catalog_from_project(project_data)
    assert catalog["data_element_count"] >= 1
    assert catalog["rule_count"] >= 1
    assert catalog["data_elements"][0]["path"] == "form.name"
    assert catalog["rules"][0]["event_key"] == "formStart"
