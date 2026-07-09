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
    assert text == 'While clicking "Shop Women\'s" in "WHAT\'S NEW", no GA4 calls were observed.'


def test_missing_tracking_ui_details_label_only():
    text = build_cta_prescriptive_ui_details(
        status="FAIL",
        gap_code=GAP_MISSING_TRACKING,
        label="Sign In",
    )
    assert text == 'While clicking "Sign In", no GA4 calls were observed.'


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
    assert text == 'While clicking "Talk to Us", more than one GA4 call was observed.'
