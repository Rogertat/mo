"""Launch property id resolution for multi-instance Adobe deploy."""

from core.deploy.orchestrator import (
    is_usable_launch_property_id,
    normalize_launch_property_id,
    resolve_configured_launch_property_id,
)


def test_is_usable_launch_property_id_rejects_placeholder():
    assert is_usable_launch_property_id("mock_property_123") is False
    assert is_usable_launch_property_id("") is False


def test_is_usable_launch_property_id_accepts_reactor_id():
    assert is_usable_launch_property_id("PR36f1d508309b43f685c1b71cea5a22eb") is True


def test_resolve_configured_launch_property_id_prefers_selected_existing():
    schema = {
        "property_mode": "existing",
        "selected_existing_property": "PRabc",
        "property_id": "mock_property_999",
    }
    assert resolve_configured_launch_property_id(schema) == "PRabc"


def test_resolve_configured_launch_property_id_ignores_mock_for_new_mode():
    schema = {
        "property_mode": "new",
        "property_id": "",
        "selected_existing_property": "",
    }
    assert resolve_configured_launch_property_id(schema) == ""
