"""Phase 3.6 — AdobeAuthService lives in platform.launch.auth_client."""

from __future__ import annotations

from core.platform.launch.auth_client import AdobeAuthService, LaunchAuthClient, token_storage


def test_adobe_auth_service_is_launch_auth_client_alias():
    assert AdobeAuthService is LaunchAuthClient
    assert isinstance(token_storage, dict)
