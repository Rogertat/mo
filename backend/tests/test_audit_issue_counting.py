"""Tests for category-aligned total issue counts (matches Audit UI)."""

import pytest

from services.audit_issue_counting import count_ui_aligned_total_issues, map_scenario_to_category


def test_map_scenario_to_category_interaction_and_error():
    assert map_scenario_to_category("AEP Button Click Tracking", "aep_button_click_tracking") == "Interaction Tracking Audit"
    assert map_scenario_to_category("AEP 404 Error Page Tagging", "aep_404_error_page_tagging") == "Error Detection"


@pytest.mark.parametrize(
    "scenario_id,expected",
    [
        # Previously fell through to the default "Tag Presence Audit" (so AEP showed no numbers in
        # these category cards) -> now categorized:
        ("aep_hover_tracking", "Interaction Tracking Audit"),
        ("hover_interaction_tracking", "Interaction Tracking Audit"),
        ("hover_tooltip_tracking", "Interaction Tracking Audit"),
        ("dropdown_menu_tracking", "Interaction Tracking Audit"),
        ("aep_dropdown_tracking", "Interaction Tracking Audit"),
        ("location_interaction_tracking", "Interaction Tracking Audit"),
        ("aep_location_tracking", "Interaction Tracking Audit"),
        ("aep_commerce_events_classified", "Interaction Tracking Audit"),
        ("aep_config_id", "Library Validation"),
        ("aep_org_id", "Library Validation"),
        # Regression guard: AEP ids that already mapped correctly via generic substrings
        ("aep_click_tracking_classified", "Interaction Tracking Audit"),
        ("aep_internal_search_classified", "Internal Search Audit"),
        ("aep_form_submit_classified", "Form & Engagement Tracking Audit"),
        ("aep_scroll_depth", "Form & Engagement Tracking Audit"),
        ("aep_duplicate_events", "Tag Firing Behavior"),
        ("aep_excessive_firing", "Tag Firing Behavior"),
    ],
)
def test_aep_scenarios_map_to_expected_categories(scenario_id, expected):
    # title left empty on purpose: AEP audit findings are categorized by scenario_id.
    assert map_scenario_to_category("", scenario_id) == expected


def test_two_distinct_categories_same_url_counts_two():
    scenarios = [
        {
            "scenario_id": "aep_button_click_tracking",
            "scenario_title": "AEP Button Click Tracking",
            "status": "WARN",
            "source_url": "https://timbertech.com",
        },
        {
            "scenario_id": "aep_404_error_page_tagging",
            "scenario_title": "AEP 404 Error Page Tagging",
            "status": "FAIL",
            "source_url": "https://timbertech.com",
        },
    ]
    n = count_ui_aligned_total_issues(
        scenarios,
        audit_root_url="https://timbertech.com",
        requested_urls=["https://timbertech.com"],
    )
    assert n == 2


def test_same_category_multiple_warns_counts_one():
    scenarios = [
        {
            "scenario_id": "aep_cta_1",
            "scenario_title": 'AEP Button Click - <a> "Home"',
            "status": "WARN",
            "source_url": "https://example.com",
        },
        {
            "scenario_id": "aep_cta_2",
            "scenario_title": 'AEP Button Click - <a> "Privacy"',
            "status": "WARN",
            "source_url": "https://example.com",
        },
    ]
    n = count_ui_aligned_total_issues(
        scenarios,
        audit_root_url="https://example.com",
        requested_urls=["https://example.com"],
    )
    assert n == 1


def test_missing_source_url_uses_audit_root():
    scenarios = [
        {
            "scenario_id": "aep_button_click_tracking",
            "scenario_title": "AEP Button Click Tracking",
            "status": "WARN",
        },
    ]
    n = count_ui_aligned_total_issues(
        scenarios,
        audit_root_url="https://example.com/foo",
        requested_urls=["https://example.com/foo"],
    )
    assert n == 1


def test_failed_url_not_in_requested_adds_one():
    n = count_ui_aligned_total_issues(
        [],
        audit_root_url="https://example.com",
        requested_urls=["https://example.com"],
        failed_url_details=[{"url": "https://other-site.com/only-failed"}],
    )
    assert n == 1


def test_info_only_category_not_counted_as_issue():
    """An INFO-only category (AEP Internal Search on a site with no search box) is a neutral
    'N/A on this site' finding and must NOT inflate the issue count (the UI excludes it)."""
    scenarios = [
        {
            "scenario_id": "aep_internal_search_classified",
            "scenario_title": "AEP Internal Search Tracking",
            "status": "INFO",
            "source_url": "https://example.com",
        },
    ]
    n = count_ui_aligned_total_issues(
        scenarios,
        audit_root_url="https://example.com",
        requested_urls=["https://example.com"],
    )
    assert n == 0


def test_info_does_not_inflate_count_next_to_real_issue():
    scenarios = [
        {
            "scenario_id": "aep_internal_search_classified",
            "scenario_title": "AEP Internal Search Tracking",
            "status": "INFO",
            "source_url": "https://example.com",
        },
        {
            "scenario_id": "aep_button_click_tracking",
            "scenario_title": "AEP Button Click Tracking",
            "status": "FAIL",
            "source_url": "https://example.com",
        },
    ]
    n = count_ui_aligned_total_issues(
        scenarios,
        audit_root_url="https://example.com",
        requested_urls=["https://example.com"],
    )
    # Only the failing Interaction category is an issue; the INFO-only Internal Search is not.
    assert n == 1


def test_orphan_category_is_counted_as_issue_like_frontend():
    """Frontend parity: ORPHAN (priority 4) outranks PASS, so an ORPHAN row makes its category
    an issue — unlike INFO. This is the divergence the prior `_STATUS_PRIORITY` (no ORPHAN) had."""
    scenarios = [
        {
            "scenario_id": "aep_button_click_tracking",
            "scenario_title": "AEP Button Click Tracking",
            "status": "ORPHAN",
            "source_url": "https://example.com",
        },
    ]
    n = count_ui_aligned_total_issues(
        scenarios,
        audit_root_url="https://example.com",
        requested_urls=["https://example.com"],
    )
    assert n == 1


def test_orphan_plus_pass_same_category_still_counts():
    scenarios = [
        {
            "scenario_id": "aep_button_click_tracking",
            "scenario_title": "AEP Button Click Tracking",
            "status": "PASS",
            "source_url": "https://example.com",
        },
        {
            "scenario_id": "aep_cta_2",
            "scenario_title": "AEP Button Click - link",
            "status": "ORPHAN",
            "source_url": "https://example.com",
        },
    ]
    n = count_ui_aligned_total_issues(
        scenarios,
        audit_root_url="https://example.com",
        requested_urls=["https://example.com"],
    )
    # Both map to Interaction Tracking Audit; ORPHAN outranks PASS -> the category is an issue.
    assert n == 1
