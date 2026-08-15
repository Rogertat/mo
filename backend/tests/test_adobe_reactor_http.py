import asyncio
from unittest.mock import AsyncMock

import httpx
import pytest

from core.platform.launch.reactor_client import (
    format_reactor_transport_error,
    parse_reactor_retry_after_seconds,
    reactor_request_with_retry,
)


def test_parse_reactor_retry_after_seconds():
    assert parse_reactor_retry_after_seconds("2.5") == 2.5
    assert parse_reactor_retry_after_seconds("") is None
    assert parse_reactor_retry_after_seconds("invalid") is None


def test_reactor_request_with_retry_returns_non_429_immediately():
    client = AsyncMock()
    ok_response = httpx.Response(200, request=httpx.Request("GET", "https://reactor.adobe.io/rules/RL1"))
    client.request = AsyncMock(return_value=ok_response)

    response = asyncio.run(
        reactor_request_with_retry(
            client,
            "GET",
            "https://reactor.adobe.io/rules/RL1",
            max_retries=3,
            base_backoff_sec=0.01,
        )
    )
    assert response.status_code == 200
    assert client.request.await_count == 1


def test_reactor_request_with_retry_retries_429_until_success():
    client = AsyncMock()
    rate_limited = httpx.Response(
        429,
        headers={"Retry-After": "0.01"},
        request=httpx.Request("GET", "https://reactor.adobe.io/rules/RL1"),
    )
    ok_response = httpx.Response(200, request=httpx.Request("GET", "https://reactor.adobe.io/rules/RL1"))
    client.request = AsyncMock(side_effect=[rate_limited, ok_response])

    response = asyncio.run(
        reactor_request_with_retry(
            client,
            "GET",
            "https://reactor.adobe.io/rules/RL1",
            max_retries=3,
            base_backoff_sec=0.01,
        )
    )
    assert response.status_code == 200
    assert client.request.await_count == 2


def test_reactor_request_with_retry_retries_connect_timeout_then_succeeds():
    client = AsyncMock()
    request = httpx.Request("POST", "https://reactor.adobe.io/rules")
    timeout = httpx.ConnectTimeout("", request=request)
    ok_response = httpx.Response(201, request=request)
    client.request = AsyncMock(side_effect=[timeout, ok_response])

    response = asyncio.run(
        reactor_request_with_retry(
            client,
            "POST",
            "https://reactor.adobe.io/rules",
            max_retries=3,
            base_backoff_sec=0.01,
        )
    )
    assert response.status_code == 201
    assert client.request.await_count == 2


def test_reactor_request_with_retry_raises_clear_error_after_timeouts():
    client = AsyncMock()
    request = httpx.Request("POST", "https://reactor.adobe.io/rules")
    timeout = httpx.ConnectTimeout("", request=request)
    client.request = AsyncMock(side_effect=timeout)

    with pytest.raises(RuntimeError, match="Adobe Launch API ConnectTimeout"):
        asyncio.run(
            reactor_request_with_retry(
                client,
                "POST",
                "https://reactor.adobe.io/rules",
                max_retries=1,
                base_backoff_sec=0.01,
            )
        )
    assert client.request.await_count == 2


def test_format_reactor_transport_error_includes_retry_guidance():
    exc = httpx.ConnectTimeout(
        "",
        request=httpx.Request("POST", "https://reactor.adobe.io/rules"),
    )
    message = format_reactor_transport_error(exc, "POST", "https://reactor.adobe.io/rules")
    assert "ConnectTimeout" in message
    assert "POST" in message
    assert "retry Auto Heal" in message
