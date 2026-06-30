"""Tests for URL + analytics tool project uniqueness."""

from unittest.mock import MagicMock

from services.project_uniqueness import (
    canonical_analytics_tool_key,
    duplicate_project_detail,
    find_conflicting_project,
)


def test_canonical_analytics_tool_key_normalizes_labels():
    assert canonical_analytics_tool_key("Google Tag Manager") == "gtm"
    assert canonical_analytics_tool_key("Adobe Analytics") == "adobe_launch"
    assert canonical_analytics_tool_key("Google Analytics") == "google_analytics"
    assert canonical_analytics_tool_key("Adobe Experience Platform Web SDK") == "aep_websdk"
    assert (
        canonical_analytics_tool_key("Google Tag Manager, Adobe Analytics")
        == "multi:google tag manager, adobe analytics"
    )
    assert canonical_analytics_tool_key(None) is None
    assert canonical_analytics_tool_key("No analytics implemented") is None


def test_find_conflicting_project_matches_url_and_tool_only():
    gtm_project = MagicMock()
    gtm_project.id = 10
    gtm_project.project_analytics_tool = "Google Tag Manager"

    launch_project = MagicMock()
    launch_project.id = 11
    launch_project.project_analytics_tool = "Adobe Analytics"

    db = MagicMock()
    query = db.query.return_value
    query.filter.return_value = query
    query.all.return_value = [gtm_project, launch_project]

    conflict = find_conflicting_project(
        db,
        owner="user@example.com",
        domain_url="example.com",
        analytics_tool="Google Tag Manager",
    )
    assert conflict is gtm_project

    query.all.return_value = [gtm_project]
    no_conflict = find_conflicting_project(
        db,
        owner="user@example.com",
        domain_url="example.com",
        analytics_tool="Adobe Launch",
        exclude_project_id=11,
    )
    assert no_conflict is None


def test_find_conflicting_project_skips_when_tool_unknown():
    db = MagicMock()
    assert (
        find_conflicting_project(
            db,
            owner="user@example.com",
            domain_url="example.com",
            analytics_tool=None,
        )
        is None
    )
    db.query.assert_not_called()


def test_duplicate_project_detail_message():
    existing = MagicMock()
    existing.id = 378
    existing.project_analytics_tool = "Google Tag Manager"
    msg = duplicate_project_detail(existing, "tkadmin@xerago.com")
    assert "project_id=378" in msg
    assert "Google Tag Manager" in msg
