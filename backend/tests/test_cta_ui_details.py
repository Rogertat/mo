"""Plain-language CTA detail copy for audit UI."""

from core.contract.comparator import (
    GAP_DUPLICATE_TRACKING,
    GAP_MISSING_TRACKING,
    build_cta_prescriptive_ui_details,
    build_scoped_prescriptive_ui_details,
)


def test_missing_tracking_ui_details_with_section():
    text = build_cta_prescriptive_ui_details(
        status="FAIL",
        gap_code=GAP_MISSING_TRACKING,
        label="Shop Women's",
        section="WHAT'S NEW",
        platform="gtm",
    )
    assert text == 'While clicking "Shop Women\'s" in "WHAT\'S NEW", no GA4 calls were observed.'


def test_missing_tracking_ui_details_label_only():
    text = build_cta_prescriptive_ui_details(
        status="FAIL",
        gap_code=GAP_MISSING_TRACKING,
        label="Sign In",
        platform="gtm",
    )
    assert text == 'While clicking "Sign In", no GA4 calls were observed.'


def test_click_failed_ui_details():
    text = build_cta_prescriptive_ui_details(
        status="FAIL",
        label="Sign In",
        section="Header",
        click_failed=True,
        platform="adobe_launch",
    )
    assert text == 'Could not click "Sign In" in "Header" to test tracking.'


def test_duplicate_tracking_ui_details():
    text = build_cta_prescriptive_ui_details(
        status="WARN",
        gap_code=GAP_DUPLICATE_TRACKING,
        label="Talk to Us",
        platform="gtm",
    )
    assert text == 'While clicking "Talk to Us", more than one GA4 call was observed.'


def test_adobe_launch_missing_tracking_ui_details():
    text = build_cta_prescriptive_ui_details(
        status="FAIL",
        gap_code=GAP_MISSING_TRACKING,
        label="About Us",
        section="Header",
        platform="adobe_launch",
    )
    assert (
        text
        == 'While clicking "About Us" in "Header", no Adobe Analytics beacons were observed.'
    )


def test_aep_missing_tracking_ui_details():
    text = build_cta_prescriptive_ui_details(
        status="FAIL",
        gap_code=GAP_MISSING_TRACKING,
        label="Sign In",
        platform="aep_websdk",
    )
    assert text == 'While clicking "Sign In", no AEP Edge calls were observed.'


def test_tab_pass_ui_details_with_tracking_count():
    text = build_scoped_prescriptive_ui_details(
        status="PASS",
        label="General",
        section="Account Details",
        interaction_filter_key="tabs",
        tracking_count=2,
        platform="aep_websdk",
    )
    assert (
        text
        == 'While clicking the tab "General" in "Account Details", 2 AEP Edge calls were observed.'
    )


def test_dropdown_missing_tracking_ui_details():
    text = build_scoped_prescriptive_ui_details(
        status="FAIL",
        gap_code=GAP_MISSING_TRACKING,
        label="Products",
        section="Navigation",
        interaction_filter_key="dropdown",
        platform="aep_websdk",
    )
    assert (
        text
        == 'While clicking the dropdown menu "Products" in "Navigation", no AEP Edge calls were observed.'
    )


def test_popup_pass_ui_details_with_tracking_count():
    text = build_scoped_prescriptive_ui_details(
        status="PASS",
        label="View Profile",
        section="Arun Mehta",
        interaction_filter_key="popup",
        tracking_count=2,
        platform="aep_websdk",
    )
    assert (
        text
        == 'While opening the pop up menu "View Profile" in "Arun Mehta", 2 AEP Edge calls were observed.'
    )
