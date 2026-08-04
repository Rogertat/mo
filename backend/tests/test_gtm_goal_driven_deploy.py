import pytest


def test_build_gtm_event_definitions_from_project_data_preserves_casing():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_project_data

    project_data = {
        "project_title": "X",
        "goals": [
            {
                "goal_id": 1,
                "goal_name": "G1",
                "kpi_categories": [
                    {
                        "kpi_category_id": 1,
                        "kpi_category_name": "C1",
                        "kpis": [
                            {
                                "kpi_id": 1,
                                "kpi_name": "K1",
                                "metrics": [
                                    {
                                        "metric_id": 1,
                                        "metric_name": "M1",
                                        "events": [
                                            {
                                                "event_id": 1,
                                                "event_name": "event40",
                                                "datalayer_event_name": "formLoad",
                                                "datalayer_path": ["form"],
                                            }
                                        ],
                                    }
                                ],
                                "dimensions": [
                                    {
                                        "dimension_id": 1,
                                        "dimension_name": "Application Status",
                                        "evars": [
                                            {
                                                "evar_id": 1,
                                                "evar_name": "eVar1",
                                                "data_layer_path": ["form.applicationStatus"],
                                            }
                                        ],
                                        "properties": [],
                                    },
                                    {
                                        "dimension_id": 2,
                                        "dimension_name": "Form Name",
                                        "evars": [
                                            {
                                                "evar_id": 2,
                                                "evar_name": "eVar2",
                                                "data_layer_path": ["form.name"],
                                            }
                                        ],
                                        "properties": [],
                                    },
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }

    defs = build_gtm_event_definitions_from_project_data(project_data)
    assert isinstance(defs, list)
    assert len(defs) == 1
    assert defs[0]["event_name"] == "formLoad"
    assert defs[0]["parameters"]["applicationStatus"] == "form.applicationStatus"
    assert defs[0]["parameters"]["formName"] == "form.name"


def test_build_gtm_event_definitions_from_project_data_only_defined_events():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_project_data

    project_data = {
        "goals": [
            {
                "kpi_categories": [
                    {
                        "kpis": [
                            {
                                "metrics": [
                                    {
                                        "events": [
                                            {"datalayer_event_name": "searchResultClick"},
                                        ]
                                    }
                                ],
                                "dimensions": [
                                    {
                                        "dimension_name": "Keyword",
                                        "evars": [{"data_layer_path": ["search.keyword"]}],
                                    }
                                ],
                            }
                        ]
                    }
                ]
            }
        ]
    }

    defs = build_gtm_event_definitions_from_project_data(project_data)
    assert {d["event_name"] for d in defs} == {"searchResultClick"}
    assert defs[0]["parameters"]["keyword"] == "search.keyword"


def test_build_gtm_event_definitions_normalizes_legacy_searches_paths():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_project_data

    project_data = {
        "goals": [
            {
                "kpi_categories": [
                    {
                        "kpis": [
                            {
                                "metrics": [{"events": [{"datalayer_event_name": "searchWithResult"}]}],
                                "dimensions": [
                                    {
                                        "dimension_name": "Keyword",
                                        "evars": [{"data_layer_path": ["searches.withResult"]}],
                                    }
                                ],
                            }
                        ]
                    }
                ]
            }
        ]
    }

    defs = build_gtm_event_definitions_from_project_data(project_data)
    assert defs[0]["parameters"]["keyword"] == "search.keyword"


def test_build_gtm_event_definitions_fallbacks_form_name_when_missing_path():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_project_data

    project_data = {
        "goals": [
            {
                "kpi_categories": [
                    {
                        "kpis": [
                            {
                                "metrics": [{"events": [{"datalayer_event_name": "formLoad"}]}],
                                "dimensions": [
                                    {
                                        "dimension_name": "Form Name",
                                        # Path missing in some saved configs
                                        "evars": [{"data_layer_path": []}],
                                    }
                                ],
                            }
                        ]
                    }
                ]
            }
        ]
    }

    defs = build_gtm_event_definitions_from_project_data(project_data)
    assert defs[0]["parameters"]["formName"] == "form.name"


def test_build_gtm_event_definitions_from_heal_rows_contract():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows

    heal_rows = [
        {
            "row_key": "r1",
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "cta_click",
                "required_field_paths": ["link_text", "link_url"],
                "dimension_mappings": [
                    {"name": "Link Text", "data_layer_path": "link_text"},
                    {"name": "Link URL", "data_layer_path": "link_url"},
                ],
            },
        }
    ]

    defs = build_gtm_event_definitions_from_heal_rows(heal_rows)
    assert len(defs) == 1
    assert defs[0]["event_name"] == "cta_click"
    assert defs[0]["parameters"]["linkText"] == "link_text"
    assert defs[0]["parameters"]["linkUrl"] == "link_url"


def test_build_gtm_event_definitions_from_heal_rows_ignores_non_gtm():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows

    heal_rows = [
        {
            "expected_contract": {
                "platform": "adobe_launch",
                "datalayer_event_name": "internalcampaignClick",
                "required_field_paths": ["internalCampaign.ctatext"],
            }
        }
    ]

    defs = build_gtm_event_definitions_from_heal_rows(heal_rows)
    assert defs == []


def test_gtm_scroll_event_definition_uses_scroll_source_datalayer_push():
    from core.platform.gtm.heal_executor import (
        _ensure_gtm_scroll_percent_parameters,
        _gtm_scroll_source_html,
        _is_gtm_scroll_event_definition,
    )

    event_def = {
        "event_name": "scroll",
        "parameters": {"percentScrolled": "percent_scrolled"},
    }
    assert _is_gtm_scroll_event_definition(event_def) is True

    html = _gtm_scroll_source_html("scroll")
    assert "window.dataLayer.push({event: \"scroll\", percent_scrolled: String(value)})" in html
    assert "var milestones = [25, 50, 75, 100];" in html
    assert "window.addEventListener('scroll', onScroll, {passive:true});" in html

    ensured = _ensure_gtm_scroll_percent_parameters(
        [{"event_name": "scroll", "parameters": {}}]
    )
    assert ensured[0]["parameters"]["percent_scrolled"] == "percent_scrolled"


def test_build_gtm_event_definitions_from_heal_rows_scroll_fallback_event_name():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "",
                "event_trigger_type": "scroll",
                "interaction_filter_key": "scroll",
                "dimension_mappings": [
                    {"name": "Scroll Percent", "data_layer_path": "percent_scrolled"},
                ],
                "required_field_paths": ["percent_scrolled"],
            }
        }
    ]

    defs = build_gtm_event_definitions_from_heal_rows(heal_rows)
    assert len(defs) == 1
    assert defs[0]["event_name"] == "scroll"
    assert defs[0]["parameters"]["percent_scrolled"] == "percent_scrolled"

