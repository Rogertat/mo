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


def test_gtm_click_source_inject_uses_css_selector_like_launch():
    from core.platform.gtm.heal_executor import (
        _collect_gtm_click_inject_specs,
        _ensure_gtm_click_link_parameters,
        _gtm_click_source_html,
        _is_gtm_click_event_definition,
    )

    event_def = {
        "event_name": "cta_click",
        "parameters": {},
    }
    assert _is_gtm_click_event_definition(
        {"event_name": "cta_click", "parameters": {"link_text": "link_text"}}
    )
    ensured = _ensure_gtm_click_link_parameters([event_def])
    assert ensured[0]["parameters"]["link_text"] == "link_text"
    assert ensured[0]["parameters"]["link_url"] == "link_url"

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "cta_click",
                "interaction_filter_key": "click_to_top",
                "dimension_mappings": [
                    {"name": "Link Text", "data_layer_path": "link_text"},
                    {"name": "Link URL", "data_layer_path": "link_url"},
                ],
            },
            "element_metadata": {},
        }
    ]
    specs = _collect_gtm_click_inject_specs(heal_rows, ensured)
    assert len(specs) == 1
    assert specs[0]["event_name"] == "cta_click"
    assert any(".back-to-top" in s or "scroll-to-top" in s for s in specs[0]["selectors"])
    assert any('a[href="#"]' in s or 'a[href="#top"]' in s for s in specs[0]["selectors"])

    html = _gtm_click_source_html(
        "cta_click",
        specs[0]["selectors"],
        text_key="link_text",
        url_key="link_url",
    )
    assert 'var eventName = "cta_click"' in html
    assert "document.addEventListener('click'" in html
    assert "window.dataLayer.push(payload)" in html
    assert ".back-to-top" in html or "scroll-to-top" in html


def test_gtm_click_source_inject_uses_element_metadata_selector():
    from core.platform.gtm.heal_executor import _collect_gtm_click_inject_specs

    heal_rows = [
        {
            "expected_contract": {
                "datalayer_event_name": "cta_click",
                "interaction_filter_key": "button_click",
            },
            "element_metadata": {
                "selector": "a.hero-cta",
                "selector_unique": True,
            },
        }
    ]
    specs = _collect_gtm_click_inject_specs(
        heal_rows,
        [{"event_name": "cta_click", "parameters": {"link_text": "link_text"}}],
    )
    assert len(specs) == 1
    assert specs[0]["selectors"] == ["a.hero-cta"]


def test_gtm_click_source_skips_scroll_heal_rows():
    from core.platform.gtm.heal_executor import _collect_gtm_click_inject_specs

    heal_rows = [
        {
            "expected_contract": {
                "datalayer_event_name": "scroll",
                "interaction_filter_key": "scroll",
            },
            "element_metadata": {"selector": ".scroll-area"},
        }
    ]
    specs = _collect_gtm_click_inject_specs(
        heal_rows,
        [{"event_name": "scroll", "parameters": {"percent_scrolled": "percent_scrolled"}}],
    )
    assert specs == []


def test_gtm_click_source_merges_prior_selectors_across_heals():
    from core.platform.gtm.heal_executor import (
        _extract_selectors_from_click_source_html,
        _gtm_click_source_html,
        _html_parameter_from_gtm_tag,
        _merge_gtm_click_selectors,
    )

    first_html = _gtm_click_source_html("cta_click", ['a.hero-cta', 'a[href="#apply"]'])
    second_incoming = [".back-to-top", 'a[href="#"]']
    prior = _extract_selectors_from_click_source_html(first_html)
    assert prior == ["a.hero-cta", 'a[href="#apply"]']

    merged = _merge_gtm_click_selectors(prior, second_incoming)
    assert merged == ["a.hero-cta", 'a[href="#apply"]', ".back-to-top", 'a[href="#"]']

    # Audit-only stamps from older deploys are dropped during merge.
    stamped_html = _gtm_click_source_html(
        "cta_click",
        ['[data-cdp-audit-btn="button_click:18"]', ".back-to-top"],
    )
    stamped_prior = _extract_selectors_from_click_source_html(stamped_html)
    merged_clean = _merge_gtm_click_selectors(
        stamped_prior,
        ['a[href="/articles"]'],
    )
    assert merged_clean == [".back-to-top", 'a[href="/articles"]']

    # Re-merge is idempotent (no duplicates).
    assert _merge_gtm_click_selectors(merged, ["a.hero-cta", ".back-to-top"]) == merged

    tag = {
        "name": "AA|TAG|demo|cta_click|click_source",
        "parameter": [{"type": "template", "key": "html", "value": first_html}],
    }
    assert _html_parameter_from_gtm_tag(tag) == first_html
    assert _extract_selectors_from_click_source_html(_html_parameter_from_gtm_tag(tag)) == [
        "a.hero-cta",
        'a[href="#apply"]',
    ]


def test_gtm_click_source_replaces_cdp_audit_stamp_with_stable_selector():
    from core.platform.gtm.heal_executor import _collect_gtm_click_inject_specs

    heal_rows = [
        {
            "expected_contract": {
                "datalayer_event_name": "cta_click",
                "interaction_filter_key": "button_click",
            },
            "element_metadata": {
                "tag": "a",
                "href": "/articles",
                "text": "View all articles",
                "selector": "[data-cdp-audit-btn='button_click:18']",
                "selector_source": "cdp_stamp",
            },
        }
    ]
    specs = _collect_gtm_click_inject_specs(
        heal_rows,
        [{"event_name": "cta_click", "parameters": {"link_text": "link_text"}}],
    )
    assert len(specs) == 1
    assert "[data-cdp-audit-btn" not in " ".join(specs[0]["selectors"])
    assert 'a[href="/articles"]' in specs[0]["selectors"]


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


def test_build_gtm_event_definitions_auth_fallback_event_name():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "",
                "event_trigger_type": "focus",
                "interaction_filter_key": "login",
                "dimension_mappings": [
                    {"name": "Form ID", "data_layer_path": "form_id"},
                    {"name": "Form Name", "data_layer_path": "form_name"},
                ],
                "required_field_paths": ["form_id"],
            }
        }
    ]

    defs = build_gtm_event_definitions_from_heal_rows(heal_rows)
    assert len(defs) == 1
    assert defs[0]["event_name"] == "login"
    assert defs[0]["parameters"]["formId"] == "form_id"
    assert defs[0]["parameters"]["formName"] == "form_name"


def test_gtm_auth_click_source_inject_uses_family_selectors():
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal
    from core.platform.gtm.heal_executor import (
        _collect_gtm_click_inject_specs,
        _ensure_gtm_click_link_parameters,
        _gtm_click_source_html,
        _is_gtm_auth_event_definition,
    )

    login_selector = resolve_element_selector_for_heal("login", {})
    assert 'form[id*="login" i]' in login_selector
    assert '[type="submit"]' in login_selector

    otp_selector = resolve_element_selector_for_heal("otp_verification", {})
    assert 'form[id*="otp" i]' in otp_selector or 'button[id*="verify" i]' in otp_selector

    event_def = {"event_name": "login", "parameters": {}}
    assert _is_gtm_auth_event_definition(event_def)
    ensured = _ensure_gtm_click_link_parameters([event_def])
    assert ensured[0]["parameters"]["form_id"] == "form_id"
    assert ensured[0]["parameters"]["form_name"] == "form_name"

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "",
                "interaction_filter_key": "login",
                "dimension_mappings": [
                    {"name": "Form ID", "data_layer_path": "form_id"},
                    {"name": "Form Name", "data_layer_path": "form_name"},
                ],
            },
            "element_metadata": {},
        },
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "",
                "interaction_filter_key": "otp_verification",
            },
            "element_metadata": {},
        },
    ]
    specs = _collect_gtm_click_inject_specs(heal_rows, ensured)
    by_event = {spec["event_name"]: spec for spec in specs}
    assert "login" in by_event
    assert "otp_verification" in by_event
    assert any('form[id*="login" i]' in s for s in by_event["login"]["selectors"])

    html = _gtm_click_source_html(
        "login",
        by_event["login"]["selectors"],
        form_id_key="form_id",
        form_name_key="form_name",
    )
    assert 'var eventName = "login"' in html
    assert "el.closest('form')" in html
    assert "payload[formIdKey]" in html


def test_gtm_input_change_source_inject_uses_family_selectors():
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal
    from core.platform.gtm.heal_executor import (
        _collect_gtm_change_inject_specs,
        _collect_gtm_click_inject_specs,
        _ensure_gtm_click_link_parameters,
        _gtm_change_source_html,
        _is_gtm_input_event_definition,
    )

    text_sel = resolve_element_selector_for_heal("text_input", {})
    assert 'input[type="text"]' in text_sel
    assert "textarea" in text_sel

    otp_sel = resolve_element_selector_for_heal("otp_input", {})
    assert "one-time-code" in otp_sel or 'name*="otp"' in otp_sel

    event_def = {"event_name": "text_input", "parameters": {}}
    assert _is_gtm_input_event_definition(event_def)
    ensured = _ensure_gtm_click_link_parameters([event_def])
    assert ensured[0]["parameters"]["form_id"] == "form_id"
    assert ensured[0]["parameters"]["field_name"] == "field_name"

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "text_input",
                "interaction_filter_key": "text_input",
            },
            "element_metadata": {},
        },
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "date_picker",
                "interaction_filter_key": "date_picker",
            },
            "element_metadata": {},
        },
    ]
    # Input rows must not land in click inject.
    assert _collect_gtm_click_inject_specs(heal_rows, ensured) == []

    specs = _collect_gtm_change_inject_specs(heal_rows, ensured)
    by_event = {spec["event_name"]: spec for spec in specs}
    assert "text_input" in by_event
    assert "date_picker" in by_event
    assert any('input[type="text"]' in s for s in by_event["text_input"]["selectors"])

    html = _gtm_change_source_html(
        "text_input",
        by_event["text_input"]["selectors"],
        form_id_key="form_id",
        form_name_key="form_name",
        field_name_key="field_name",
    )
    assert 'var eventName = "text_input"' in html
    assert "addEventListener('change'" in html
    assert "el.value" not in html
    assert "payload[fieldNameKey]" in html


def test_gtm_selection_family_inject_uses_family_selectors():
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal
    from core.platform.gtm.heal_executor import (
        _collect_gtm_change_inject_specs,
        _collect_gtm_click_inject_specs,
        _ensure_gtm_click_link_parameters,
        _is_gtm_click_event_definition,
        _is_gtm_input_event_definition,
    )

    assert '[role="tab"]' in resolve_element_selector_for_heal("tabs", {})
    assert "[data-filter]" in resolve_element_selector_for_heal("filters", {})
    assert "select[multiple]" in resolve_element_selector_for_heal("multi_select_dropdown", {})
    assert 'sort' in resolve_element_selector_for_heal("sort_selection", {}).lower()

    assert _is_gtm_click_event_definition({"event_name": "tabs", "parameters": {}})
    assert _is_gtm_input_event_definition({"event_name": "sort_selection", "parameters": {}})

    click_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "tabs",
                "interaction_filter_key": "tabs",
            },
            "element_metadata": {},
        },
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "filters",
                "interaction_filter_key": "filters",
            },
            "element_metadata": {},
        },
    ]
    click_ensured = _ensure_gtm_click_link_parameters(
        [{"event_name": "tabs", "parameters": {}}, {"event_name": "filters", "parameters": {}}]
    )
    click_specs = _collect_gtm_click_inject_specs(click_rows, click_ensured)
    by_click = {spec["event_name"]: spec for spec in click_specs}
    assert "tabs" in by_click
    assert any('[role="tab"]' in s for s in by_click["tabs"]["selectors"])

    change_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "sort_selection",
                "interaction_filter_key": "sort_selection",
            },
            "element_metadata": {},
        },
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "multi_select_dropdown",
                "interaction_filter_key": "multi_select_dropdown",
            },
            "element_metadata": {},
        },
    ]
    assert _collect_gtm_click_inject_specs(change_rows, []) == []
    change_specs = _collect_gtm_change_inject_specs(change_rows, [])
    by_change = {spec["event_name"]: spec for spec in change_specs}
    assert "sort_selection" in by_change
    assert "multi_select_dropdown" in by_change
    assert any("select[multiple]" in s for s in by_change["multi_select_dropdown"]["selectors"])


def test_gtm_navigation_family_inject_uses_family_selectors():
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal
    from core.platform.gtm.heal_executor import (
        _collect_gtm_click_inject_specs,
        _ensure_gtm_click_link_parameters,
        _is_gtm_click_event_definition,
    )

    assert "nav:not([role='banner'])" in resolve_element_selector_for_heal("menu_navigation", {})
    hamburger = resolve_element_selector_for_heal("hamburger_menu", {}).lower()
    assert "hamburger" in hamburger
    assert "aria-label" in hamburger and "menu" in hamburger
    assert "navbar-toggler" in hamburger
    assert "breadcrumb" in resolve_element_selector_for_heal("breadcrumb_navigation", {}).lower()
    assert ".pagination" in resolve_element_selector_for_heal("pagination", {})
    assert "aside a[href]" in resolve_element_selector_for_heal("sidebar_navigation", {})
    assert "a[href^='#']" in resolve_element_selector_for_heal("anchor_link_navigation", {})

    assert _is_gtm_click_event_definition({"event_name": "menu_navigation", "parameters": {}})

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": key,
                "interaction_filter_key": key,
            },
            "element_metadata": {},
        }
        for key in (
            "menu_navigation",
            "hamburger_menu",
            "pagination",
            "anchor_link_navigation",
        )
    ]
    ensured = _ensure_gtm_click_link_parameters(
        [{"event_name": r["expected_contract"]["datalayer_event_name"], "parameters": {}} for r in heal_rows]
    )
    specs = _collect_gtm_click_inject_specs(heal_rows, ensured)
    by_event = {spec["event_name"]: spec for spec in specs}
    assert "menu_navigation" in by_event
    assert "hamburger_menu" in by_event
    assert any("nav:not([role='banner'])" in s for s in by_event["menu_navigation"]["selectors"])
    assert any("a[href^='#']" in s for s in by_event["anchor_link_navigation"]["selectors"])


def test_gtm_popup_family_inject_uses_family_selectors():
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal
    from core.platform.gtm.heal_executor import (
        _collect_gtm_click_inject_specs,
        _ensure_gtm_click_link_parameters,
        _is_gtm_click_event_definition,
    )

    assert "[data-tooltip]" in resolve_element_selector_for_heal("tooltip", {})
    assert "[data-drawer]" in resolve_element_selector_for_heal("side_drawer", {})
    assert "fullscreen" in resolve_element_selector_for_heal("fullscreen_overlay", {}).lower()
    assert _is_gtm_click_event_definition({"event_name": "tooltip", "parameters": {}})

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": key,
                "interaction_filter_key": key,
            },
            "element_metadata": {},
        }
        for key in ("tooltip", "side_drawer", "fullscreen_overlay")
    ]
    ensured = _ensure_gtm_click_link_parameters(
        [{"event_name": r["expected_contract"]["datalayer_event_name"], "parameters": {}} for r in heal_rows]
    )
    specs = _collect_gtm_click_inject_specs(heal_rows, ensured)
    by_event = {spec["event_name"]: spec for spec in specs}
    assert "tooltip" in by_event
    assert "side_drawer" in by_event
    assert "fullscreen_overlay" in by_event
    assert any("[data-tooltip]" in s for s in by_event["tooltip"]["selectors"])
    assert any("overlay" in s.lower() for s in by_event["fullscreen_overlay"]["selectors"])


def test_gtm_hover_family_inject_uses_hover_source_not_click():
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal
    from core.platform.gtm.heal_executor import (
        _collect_gtm_click_inject_specs,
        _collect_gtm_hover_inject_specs,
        _ensure_gtm_click_link_parameters,
        _gtm_hover_source_html,
        _is_gtm_click_event_definition,
        _is_gtm_hover_event_definition,
    )

    hover_selector = resolve_element_selector_for_heal("hover", {})
    dropdown_selector = resolve_element_selector_for_heal("hover_dropdown", {})
    assert '[data-hover]' in hover_selector or '[class*="hover"' in hover_selector
    assert "dropdown" in dropdown_selector.lower()

    assert _is_gtm_hover_event_definition({"event_name": "hover_dropdown", "parameters": {}})
    assert _is_gtm_click_event_definition({"event_name": "hover_dropdown", "parameters": {}}) is False

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "hover_dropdown",
                "interaction_filter_key": "hover_dropdown",
            },
            "element_metadata": {},
        },
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "hover_tooltip",
                "interaction_filter_key": "hover_tooltip",
            },
            "element_metadata": {},
        },
    ]
    ensured = _ensure_gtm_click_link_parameters(
        [{"event_name": r["expected_contract"]["datalayer_event_name"], "parameters": {}} for r in heal_rows]
    )
    assert _collect_gtm_click_inject_specs(heal_rows, ensured) == []

    specs = _collect_gtm_hover_inject_specs(heal_rows, ensured)
    by_event = {spec["event_name"]: spec for spec in specs}
    assert "hover_dropdown" in by_event
    assert "hover_tooltip" in by_event
    assert any("dropdown" in s.lower() for s in by_event["hover_dropdown"]["selectors"])
    assert any("tooltip" in s.lower() for s in by_event["hover_tooltip"]["selectors"])

    html = _gtm_hover_source_html(
        "hover_dropdown",
        by_event["hover_dropdown"]["selectors"],
    )
    assert 'var eventName = "hover_dropdown"' in html
    assert "document.addEventListener('mouseover'" in html
    assert "relatedTarget" in html
    assert "window.dataLayer.push(payload)" in html
    assert "document.addEventListener('click'" not in html


def test_gtm_media_family_inject_uses_family_selectors():
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal
    from core.platform.gtm.heal_executor import (
        _collect_gtm_click_inject_specs,
        _ensure_gtm_click_link_parameters,
        _is_gtm_click_event_definition,
    )

    assert "carousel" in resolve_element_selector_for_heal("carousel_slider", {}).lower()
    assert "video" in resolve_element_selector_for_heal("video_play_pause", {}).lower()
    assert "[data-zoom]" in resolve_element_selector_for_heal("image_zoom", {})
    assert "[data-lightbox]" in resolve_element_selector_for_heal("lightbox_interaction", {})
    assert "[data-gallery]" in resolve_element_selector_for_heal("gallery_interaction", {})
    assert _is_gtm_click_event_definition({"event_name": "carousel_slider", "parameters": {}})

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": key,
                "interaction_filter_key": key,
            },
            "element_metadata": {},
        }
        for key in (
            "carousel_slider",
            "video_play_pause",
            "image_zoom",
            "lightbox_interaction",
            "gallery_interaction",
        )
    ]
    ensured = _ensure_gtm_click_link_parameters(
        [{"event_name": r["expected_contract"]["datalayer_event_name"], "parameters": {}} for r in heal_rows]
    )
    specs = _collect_gtm_click_inject_specs(heal_rows, ensured)
    by_event = {spec["event_name"]: spec for spec in specs}
    assert "carousel_slider" in by_event
    assert "video_play_pause" in by_event
    assert any("video" in s for s in by_event["video_play_pause"]["selectors"])
    assert any("[data-gallery]" in s for s in by_event["gallery_interaction"]["selectors"])


def test_gtm_toast_heal_row_keeps_toast_event_when_remapped_to_cta_click():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows

    defs = build_gtm_event_definitions_from_heal_rows(
        [
            {
                "expected_contract": {
                    "platform": "gtm",
                    "datalayer_event_name": "cta_click",
                    "interaction_filter_key": "toast_notifications",
                    "dimension_mappings": [
                        {"name": "Link Text", "data_layer_path": "link_text"},
                    ],
                }
            }
        ]
    )
    names = {str(d.get("event_name") or "") for d in defs}
    assert "toast_notifications" in names
    assert "cta_click" not in names


def test_build_gtm_event_definitions_from_heal_rows_hover_fallback_event_name():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows

    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "cta_click",
                "event_trigger_type": "mouseover",
                "interaction_filter_key": "hover_dropdown",
                "dimension_mappings": [
                    {"name": "Hover Element", "data_layer_path": "hover.element"},
                ],
                "required_field_paths": ["hover.element"],
            }
        }
    ]

    defs = build_gtm_event_definitions_from_heal_rows(heal_rows)
    assert len(defs) == 1
    assert defs[0]["event_name"] == "hover_dropdown"
    assert defs[0]["parameters"]["hoverElement"] == "hover.element"


def test_gtm_feedback_family_inject_uses_family_selectors():
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal
    from core.platform.gtm.heal_executor import (
        _collect_gtm_click_inject_specs,
        _collect_gtm_visibility_inject_specs,
        _ensure_gtm_click_link_parameters,
        _gtm_visibility_source_html,
        _is_gtm_click_event_definition,
        _is_gtm_visibility_event_definition,
    )

    assert "toast" in resolve_element_selector_for_heal("toast_notifications", {}).lower()
    assert "notification" in resolve_element_selector_for_heal("toast_notifications", {}).lower()
    assert "dialog" in resolve_element_selector_for_heal("confirmation_dialogs", {}).lower()
    assert "spinner" in resolve_element_selector_for_heal("loading_indicators", {}).lower()
    assert "progress" in resolve_element_selector_for_heal("progress_bars", {}).lower()
    assert "alert" in resolve_element_selector_for_heal("error_messages", {}).lower()
    assert "success" in resolve_element_selector_for_heal("success_messages", {}).lower()
    assert _is_gtm_visibility_event_definition(
        {"event_name": "toast_notifications", "parameters": {}}
    )
    assert not _is_gtm_click_event_definition(
        {"event_name": "toast_notifications", "parameters": {}}
    )
    assert _is_gtm_click_event_definition(
        {"event_name": "confirmation_dialogs", "parameters": {}}
    )

    impression_keys = (
        "toast_notifications",
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
    )
    click_keys = ("confirmation_dialogs",)
    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": key,
                "interaction_filter_key": key,
            },
            "element_metadata": {},
        }
        for key in impression_keys + click_keys
    ]
    # Define Goals remapping toast → cta_click must not steal the toast event name.
    remapped = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": "cta_click",
                "interaction_filter_key": "toast_notifications",
            },
            "element_metadata": {},
        }
    ]
    ensured = _ensure_gtm_click_link_parameters(
        [{"event_name": r["expected_contract"]["datalayer_event_name"], "parameters": {}} for r in heal_rows]
        + [{"event_name": "cta_click", "parameters": {}}]
    )
    click_specs = _collect_gtm_click_inject_specs(heal_rows + remapped, ensured)
    click_by_event = {spec["event_name"]: spec for spec in click_specs}
    assert "confirmation_dialogs" in click_by_event
    assert "toast_notifications" not in click_by_event
    assert "cta_click" not in click_by_event or all(
        "toast" not in s.lower() for s in click_by_event.get("cta_click", {}).get("selectors", [])
    )

    vis_specs = _collect_gtm_visibility_inject_specs(heal_rows + remapped, ensured)
    vis_by_event = {spec["event_name"]: spec for spec in vis_specs}
    for key in impression_keys:
        assert key in vis_by_event
    assert "toast_notifications" in vis_by_event
    assert any("toast" in s.lower() for s in vis_by_event["toast_notifications"]["selectors"])
    html = _gtm_visibility_source_html(
        "toast_notifications",
        vis_by_event["toast_notifications"]["selectors"],
    )
    assert "MutationObserver" in html
    assert "toast_notifications" in html
    assert "dataLayer.push" in html


def test_gtm_gesture_family_inject_uses_family_selectors():
    from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal
    from core.platform.gtm.heal_executor import (
        _collect_gtm_click_inject_specs,
        _collect_gtm_gesture_inject_specs,
        _drop_gesture_selectors,
        _ensure_gtm_click_link_parameters,
        _gtm_gesture_source_html,
        _is_gtm_click_event_definition,
        _merge_gtm_click_selectors,
    )

    assert "swiper" in resolve_element_selector_for_heal("swipe", {}).lower() or "carousel" in resolve_element_selector_for_heal("swipe", {}).lower()
    assert "draggable" in resolve_element_selector_for_heal("drag_and_drop", {}).lower()
    assert "pinch" in resolve_element_selector_for_heal("pinch_zoom", {}).lower() or "leaflet" in resolve_element_selector_for_heal("pinch_zoom", {}).lower()
    assert "pull" in resolve_element_selector_for_heal("pull_to_refresh", {}).lower() or "ptr" in resolve_element_selector_for_heal("pull_to_refresh", {}).lower()
    assert "long-press" in resolve_element_selector_for_heal("long_press", {}).lower() or "context-menu" in resolve_element_selector_for_heal("long_press", {}).lower()
    assert _is_gtm_click_event_definition({"event_name": "swipe", "parameters": {}}) is False

    keys = (
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    )
    heal_rows = [
        {
            "expected_contract": {
                "platform": "gtm",
                "datalayer_event_name": key,
                "interaction_filter_key": key,
            },
            "element_metadata": {},
        }
        for key in keys
    ]
    ensured = _ensure_gtm_click_link_parameters(
        [{"event_name": r["expected_contract"]["datalayer_event_name"], "parameters": {}} for r in heal_rows]
    )
    assert _collect_gtm_click_inject_specs(heal_rows, ensured) == []
    specs = _collect_gtm_gesture_inject_specs(heal_rows, ensured)
    by_event = {spec["event_name"]: spec for spec in specs}
    for key in keys:
        assert key in by_event
        assert ensured[keys.index(key)]["parameters"].get("link_text") == "link_text"
    assert any("swiper" in s.lower() or "carousel" in s.lower() for s in by_event["swipe"]["selectors"])
    assert any("draggable" in s.lower() for s in by_event["drag_and_drop"]["selectors"])

    html = _gtm_gesture_source_html(
        "swipe",
        by_event["swipe"]["selectors"],
        filter_key="swipe",
    )
    assert "touchstart" in html
    assert "pointerdown" in html
    assert "Math.abs(dx) > 40" in html
    assert "swiper-button-next" in html
    assert "dataLayer.push" in html
    assert "aaFireGesture" in html
    assert '"gtm"' in html
    assert "__aaSwipeHealLastFireByNs" in html
    assert "function trigger(" not in html
    assert "addEventListener('click'" not in html
    assert "eventName" in html

    merged = _merge_gtm_click_selectors(
        [".cta-apply", ".swiper", "[class*='carousel']"],
        [".hero-cta"],
    )
    assert ".cta-apply" in merged
    assert ".hero-cta" in merged
    assert ".swiper" not in merged
    assert _drop_gesture_selectors([".swiper", ".apply-now"]) == [".apply-now"]


def test_gtm_search_submit_inject_on_enter_not_click():
    from core.heal.launch.core.contract_bridge import stamp_heal_rows_for_platform
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows
    from core.platform.gtm.heal_executor import (
        _collect_gtm_change_inject_specs,
        _collect_gtm_click_inject_specs,
        _collect_gtm_search_inject_specs,
        _ensure_gtm_click_link_parameters,
        _gtm_search_source_html,
    )

    row = {
        "scenario_id": "internal_search_tracking",
        "scenario_title": "Internal Search",
        "interaction_filter_key": "search",
        "category": "Internal search",
        "element_metadata": {
            "tag": "input",
            "selector": 'input[placeholder*="Search"]',
            "selector_unique": True,
            "type": "search",
        },
    }
    rows = stamp_heal_rows_for_platform([row], platform="gtm")
    defs = _ensure_gtm_click_link_parameters(
        build_gtm_event_definitions_from_heal_rows(rows)
    )
    assert defs
    assert defs[0]["event_name"] == "search"
    assert defs[0]["parameters"].get("search_term") == "search_term"
    assert "searchTerm" not in defs[0]["parameters"]

    assert _collect_gtm_click_inject_specs(rows, defs) == []
    assert _collect_gtm_change_inject_specs(rows, defs) == []
    specs = _collect_gtm_search_inject_specs(rows, defs)
    assert len(specs) == 1
    assert specs[0]["event_name"] == "search"
    assert specs[0]["search_term_key"] == "search_term"
    assert any("Search" in s or "search" in s for s in specs[0]["selectors"])

    html = _gtm_search_source_html(
        "search",
        specs[0]["selectors"],
        search_term_key="search_term",
    )
    assert 'var eventName = "search"' in html
    assert 'var termKey = "search_term"' in html
    assert "document.addEventListener('keydown'" in html
    assert "document.addEventListener('submit'" in html
    assert "document.addEventListener('click'" not in html
    assert "window.dataLayer.push(payload)" in html
    assert "payload[termKey] = term" in html


def test_gtm_form_start_inject_on_focus_not_click():
    from core.heal.launch.core.contract_bridge import stamp_heal_rows_for_platform
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows
    from core.platform.gtm.heal_executor import (
        _collect_gtm_change_inject_specs,
        _collect_gtm_click_inject_specs,
        _collect_gtm_form_start_inject_specs,
        _ensure_gtm_click_link_parameters,
        _gtm_form_start_source_html,
        _gtm_trigger_event_name,
    )

    assert _gtm_trigger_event_name("form_start") == "formStart"

    row = {
        "scenario_id": "gtm_form_start",
        "scenario_title": "Form Start",
        "interaction_filter_key": "form",
        "category": "Form",
        "element_metadata": {
            "tag": "form",
            "selector": "form.contact-form",
            "selector_unique": True,
        },
    }
    rows = stamp_heal_rows_for_platform([row], platform="gtm")
    defs = _ensure_gtm_click_link_parameters(
        build_gtm_event_definitions_from_heal_rows(rows)
    )
    assert defs
    assert defs[0]["event_name"] == "formStart"
    assert defs[0]["parameters"].get("form_id") == "form_id"
    assert defs[0]["parameters"].get("form_name") == "form_name"

    assert _collect_gtm_click_inject_specs(rows, defs) == []
    assert _collect_gtm_change_inject_specs(rows, defs) == []
    specs = _collect_gtm_form_start_inject_specs(rows, defs)
    assert len(specs) == 1
    assert specs[0]["event_name"] == "formStart"
    assert any("form" in s.lower() for s in specs[0]["selectors"])

    html = _gtm_form_start_source_html(
        "formStart",
        specs[0]["selectors"],
        form_id_key="form_id",
        form_name_key="form_name",
    )
    assert 'var eventName = "formStart"' in html
    assert "document.addEventListener('focusin'" in html
    assert "document.addEventListener('input'" in html
    assert "document.addEventListener('click'" not in html
    assert "window.dataLayer.push(payload)" in html
    assert "started[id]" in html


def test_gtm_form_start_event_def_invents_when_datalayer_event_empty():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows

    defs = build_gtm_event_definitions_from_heal_rows(
        [
            {
                "expected_contract": {
                    "platform": "gtm",
                    "interaction_filter_key": "form",
                    "datalayer_event_name": "",
                    "event_trigger_type": "focus",
                    "dimension_mappings": [
                        {"name": "Form ID", "data_layer_path": "form_id"},
                        {"name": "Form Name", "data_layer_path": "form_name"},
                    ],
                }
            }
        ]
    )
    assert defs[0]["event_name"] == "formStart"
    assert defs[0]["parameters"]["form_id"] == "form_id"
    assert defs[0]["parameters"]["form_name"] == "form_name"


def test_gtm_search_event_def_invents_when_datalayer_event_empty():
    from core.platform.gtm.deploy_catalog import build_gtm_event_definitions_from_heal_rows

    defs = build_gtm_event_definitions_from_heal_rows(
        [
            {
                "expected_contract": {
                    "platform": "gtm",
                    "interaction_filter_key": "search",
                    "datalayer_event_name": "",
                    "event_trigger_type": "submit",
                    "dimension_mappings": [
                        {"name": "Search Term", "data_layer_path": "search_term"},
                    ],
                }
            }
        ]
    )
    assert defs == [
        {"event_name": "search", "parameters": {"search_term": "search_term"}}
    ]

