from core.heal.launch.core.metrics_matcher import list_metric_specs_from_goals
from core.audit.data_layer_logging import (
    format_data_layer_audit_log,
    resolve_goals_from_payload,
)


def _sample_goals():
    return [
        {
            "goal_name": "Engagement",
            "kpi_categories": [
                {
                    "kpi_category_name": "Page",
                    "kpis": [
                        {
                            "kpi_name": "Page Load",
                            "metrics": [
                                {
                                    "metric_id": 1,
                                    "metric_name": "Page Load",
                                    "events": [
                                        {
                                            "event_trigger_type": "Page Load",
                                            "datalayer_event_name": "pageLoad",
                                            "datalayer_path": ["pageInfo.name"],
                                        }
                                    ],
                                }
                            ],
                            "dimensions": [],
                        }
                    ],
                }
            ],
        }
    ]


def test_format_data_layer_audit_log_found():
    goals = _sample_goals()
    specs = list_metric_specs_from_goals(goals)
    scenario = {
        "scenario_id": "pagename_detection",
        "scenario_title": "PageName Detection and Validation",
        "status": "PASS",
        "interaction_filter_key": "page_load",
    }
    pushes = [{"event": "pageLoad", "pageInfo": {"name": "Home"}}]

    lines = format_data_layer_audit_log(scenario, pushes=pushes, metric_specs=specs)

    assert lines[0] == "Data Layer Event Found:"
    assert "* Event Name: pageLoad" in lines
    assert any("crawled from site" in line for line in lines)
    assert any(line.startswith("* Event Payload:") for line in lines)


def test_format_data_layer_audit_log_not_found():
    goals = _sample_goals()
    specs = list_metric_specs_from_goals(goals)
    scenario = {
        "scenario_id": "pagename_detection",
        "scenario_title": "PageName Detection and Validation",
        "status": "FAIL",
        "interaction_filter_key": "page_load",
    }

    lines = format_data_layer_audit_log(scenario, pushes=[], metric_specs=specs)

    assert lines[0] == "Data Layer Event Not Found:"
    # Define Goals pageLoad is no longer used as the expected event name.
    assert "* Expected Event Name: (not configured)" in lines
    assert "* Reason:" in lines[2]
    assert "No site data-layer interaction event was captured" in lines[2]


def test_format_data_layer_audit_log_unmapped_scenario():
    scenario = {
        "scenario_id": "gtm_error_detection",
        "scenario_title": "GTM / GA4 Error Detection",
        "status": "PASS",
    }

    lines = format_data_layer_audit_log(scenario, pushes=[], metric_specs=[])

    assert lines[0] == "Data Layer Event Not Found:"
    assert "(not configured)" in lines[1]
    assert "No site data-layer interaction event was captured" in lines[2]


def test_resolve_goals_from_payload_nested():
    payload = {
        "project_data": {
            "goals": [{"goal_name": "Test Goal", "kpi_categories": []}],
        }
    }
    goals = resolve_goals_from_payload(payload)
    assert len(goals) == 1
    assert goals[0]["goal_name"] == "Test Goal"


def test_format_data_layer_audit_log_scroll_subtype_specific_payload():
    scenario = {
        "scenario_id": "scoped_interaction_not_found_horizontal_scroll",
        "scenario_title": "Horizontal scroll — not found on page",
        "status": "INFO",
        "interaction_filter_key": "horizontal_scroll",
    }
    pushes = [
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Sticky scroll", "component": "site-header"},
        },
        {
            "event": "scrollInteraction",
            "scroll": {"subtype": "Horizontal scroll", "component": "carousel"},
        },
    ]
    lines = format_data_layer_audit_log(scenario, pushes=pushes, metric_specs=[])
    payload_line = next(line for line in lines if line.startswith("* Event Payload:"))
    assert "Horizontal scroll" in payload_line
    assert "Sticky scroll" not in payload_line
    assert any("* Trigger Type: Scroll" in line for line in lines)


def test_launch_scroll_depth_compat_shim_imports():
    from core.audit.engines.scroll_depth_analyzer import run_scroll_depth_analysis
    from core.interaction.scroll_engine import run_scroll_depth_analysis as canonical

    assert run_scroll_depth_analysis is canonical
