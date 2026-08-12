"""GTM API request retry covers transient timeouts (Auto Heal flakiness)."""

from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest


def test_gtm_request_with_retry_retries_read_timeout_then_succeeds(monkeypatch):
    from core.platform.gtm import api_client

    sleeps: list[float] = []
    monkeypatch.setattr(api_client.time, "sleep", sleeps.append)

    ok = httpx.Response(200, json={"ok": True})
    client = MagicMock()
    client.request.side_effect = [
        httpx.ReadTimeout("The read operation timed out"),
        ok,
    ]

    resp = api_client.gtm_request_with_retry(
        client,
        "GET",
        "https://tagmanager.googleapis.com/tagmanager/v2/accounts/1/containers/2/workspaces",
        headers={"Authorization": "Bearer x"},
        max_retries=2,
        base_backoff_seconds=0.01,
        min_pacing_seconds=0.0,
    )
    assert resp.status_code == 200
    assert client.request.call_count == 2
    assert sleeps  # backoff after timeout


def test_gtm_request_with_retry_exhausts_timeouts(monkeypatch):
    from core.platform.gtm import api_client

    monkeypatch.setattr(api_client.time, "sleep", lambda *_: None)
    client = MagicMock()
    client.request.side_effect = httpx.ReadTimeout("The read operation timed out")

    with pytest.raises(RuntimeError, match="timed out|failed after"):
        api_client.gtm_request_with_retry(
            client,
            "GET",
            "https://tagmanager.googleapis.com/tagmanager/v2/accounts/1/containers/2/workspaces",
            max_retries=2,
            base_backoff_seconds=0.01,
            min_pacing_seconds=0.0,
        )
    assert client.request.call_count == 3


def test_gtm_http_timeout_default_is_at_least_60(monkeypatch):
    from core.platform.gtm.api_client import gtm_http_timeout

    monkeypatch.delenv("GTM_HTTP_TIMEOUT_SECONDS", raising=False)
    timeout = gtm_http_timeout()
    assert float(timeout.read) >= 60.0
