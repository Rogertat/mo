"""Tests for plain-language Adobe/HTTP error mapping (WBS 1.3)."""

import pytest

from core.platform.launch.error_messages import humanize_adobe_error, humanize_adobe_error_dict


# (status_code, detail) -> expected stable code
ERROR_TABLE = [
    # The verified live AEP entitlement gap.
    (403, '{"error_code":"403003","message":"Api Key is invalid"}', "aep_not_entitled"),
    (403, "Failed to retrieve tenant ID: Api Key is invalid", "aep_not_entitled"),
    # Tags/Launch not authorized.
    (403, "Adobe Launch access is not authorized for this technical account", "launch_not_authorized"),
    (400, '{"errors":[{"code":"no-available-orgs"}]}', "launch_not_authorized"),
    # Sandbox-specific.
    (404, "The sandbox 'xerago3' could not be found", "sandbox_no_access"),
    # Auth.
    (401, "Unauthorized", "auth_failed"),
    (400, "Authentication failed: invalid client secret", "auth_failed"),
    # Rate limit.
    (429, "Too Many Requests", "rate_limited"),
    # Idempotent reuse.
    (400, "Title not unique", "already_exists"),
    (409, "Dataset already exists", "already_exists"),
    # Not found.
    (404, "schema not found", "not_found"),
    # Server errors.
    (500, "Internal Server Error", "adobe_server_error"),
    (503, "Service Unavailable", "adobe_server_error"),
    # Generic client error.
    (422, "Unprocessable Entity", "bad_request"),
    # Network / unknown.
    (None, "Connection refused", "unknown"),
]


@pytest.mark.parametrize("status,detail,expected_code", ERROR_TABLE)
def test_error_maps_to_expected_code(status, detail, expected_code):
    friendly = humanize_adobe_error(status, detail)
    assert friendly.code == expected_code
    # Every mapping yields a non-empty message + actionable next step.
    assert friendly.message.strip()
    assert friendly.next_action.strip()


def test_aep_403_message_mentions_entitlement_and_admin_action():
    friendly = humanize_adobe_error(403, "Api Key is invalid")
    assert "Experience Platform" in friendly.message
    assert "Adobe Experience Platform API" in friendly.next_action
    assert "admin" in friendly.next_action.lower() or "System Admin" in friendly.next_action


def test_already_exists_is_reassuring_not_alarming():
    friendly = humanize_adobe_error(409, "Dataset already exists")
    assert friendly.code == "already_exists"
    assert "no action" in friendly.next_action.lower()


def test_context_is_woven_into_generic_messages():
    friendly = humanize_adobe_error(404, "missing", context="creating the dataset")
    assert "creating the dataset" in friendly.message


def test_sandbox_403_distinguished_from_blanket_403():
    # 403 that names the sandbox -> sandbox_no_access (not aep_not_entitled).
    friendly = humanize_adobe_error(403, "Profile has no access to sandbox dev1")
    assert friendly.code == "sandbox_no_access"


def test_to_dict_shape():
    data = humanize_adobe_error_dict(429, "rate limit")
    assert set(data) == {"code", "message", "next_action"}
    assert data["code"] == "rate_limited"


def test_none_status_is_network_message():
    friendly = humanize_adobe_error(None, "ConnectError")
    assert friendly.code == "unknown"
    assert "reach Adobe" in friendly.message
