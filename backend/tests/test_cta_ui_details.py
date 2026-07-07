"""Plain-language CTA detail copy for audit UI."""

from services.tracking_contract_comparator import (
    GAP_DUPLICATE_TRACKING,
    GAP_MISSING_TRACKING,
    build_cta_prescriptive_ui_details,
)


def test_missing_tracking_ui_details_with_section():
    text = build_cta_prescriptive_ui_details(
        status="FAIL",
        gap_code=GAP_MISSING_TRACKING,
        label="Shop Women's",
        section="WHAT'S NEW",
    )
    assert text == 'No tracking fired when "Shop Women\'s" in "WHAT\'S NEW" was clicked.'


def test_missing_tracking_ui_details_label_only():
    text = build_cta_prescriptive_ui_details(
        status="FAIL",
        gap_code=GAP_MISSING_TRACKING,
        label="Sign In",
    )
    assert text == 'No tracking fired when "Sign In" was clicked.'


def test_click_failed_ui_details():
    text = build_cta_prescriptive_ui_details(
        status="FAIL",
        label="Sign In",
        section="Header",
        click_failed=True,
    )
    assert text == 'Could not click "Sign In" in "Header" to test tracking.'


def test_duplicate_tracking_ui_details():
    text = build_cta_prescriptive_ui_details(
        status="WARN",
        gap_code=GAP_DUPLICATE_TRACKING,
        label="Talk to Us",
    )
    assert text == 'More than one tracking call fired when "Talk to Us" was clicked.'
