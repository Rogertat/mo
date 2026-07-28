"""Tests for user-facing platform display labels."""

from core.platform.display_labels import (
    format_platforms_for_log,
    parser_platform_label,
    platform_display_label,
    platforms_for_user_display,
)


def test_platforms_for_user_display_collapses_launch_under_aep_context():
    result = platforms_for_user_display(
        ["adobe_launch", "gtm"],
        audit_context="aep",
    )
    assert result == ["aep", "gtm"]


def test_platforms_for_user_display_keeps_launch_without_aep_context():
    result = platforms_for_user_display(
        ["adobe_launch", "gtm"],
        audit_context="launch",
    )
    assert result == ["launch", "gtm"]


def test_format_platforms_for_log_uses_human_labels():
    labels = format_platforms_for_log(
        ["adobe_launch", "gtm"],
        audit_context="aep",
    )
    assert labels == ["AEP", "GTM"]


def test_parser_platform_label_aep():
    assert parser_platform_label("aep") == "AEP"
    assert parser_platform_label("launch") == "Adobe Launch"
    assert platform_display_label("aep") == "AEP"
