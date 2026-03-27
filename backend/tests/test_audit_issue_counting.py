"""Tests for category-aligned total issue counts (matches Audit UI)."""

from services.audit_issue_counting import count_ui_aligned_total_issues, map_scenario_to_category


def test_map_scenario_to_category_interaction_and_error():
    assert map_scenario_to_category("AEP Button Click Tracking", "aep_button_click_tracking") == "Interaction Tracking Audit"
    assert map_scenario_to_category("AEP 404 Error Page Tagging", "aep_404_error_page_tagging") == "Error Detection"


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
