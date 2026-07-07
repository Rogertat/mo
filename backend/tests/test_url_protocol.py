"""Tests for localhost-aware URL scheme helpers."""

import pytest

from services.url_protocol import (
    ensure_url_with_protocol,
    is_localhost_host,
)
from services.quick_scan.url_utils import normalize_url


@pytest.mark.parametrize(
    "value,expected",
    [
        ("localhost", True),
        ("localhost:8001", True),
        ("127.0.0.1", True),
        ("127.0.0.1:3000", True),
        ("http://localhost:8001/", True),
        ("example.com", False),
        ("https://www.example.com", False),
    ],
)
def test_is_localhost_host(value, expected):
    assert is_localhost_host(value) is expected


def test_ensure_url_with_protocol_uses_http_for_localhost():
    assert ensure_url_with_protocol("localhost:8001") == "http://localhost:8001"
    assert ensure_url_with_protocol("http://localhost:8001") == "http://localhost:8001"


def test_ensure_url_with_protocol_uses_https_for_public_hosts():
    assert ensure_url_with_protocol("example.com") == "https://example.com"
    assert ensure_url_with_protocol("https://example.com") == "https://example.com"


def test_normalize_url_preserves_localhost_http():
    assert normalize_url("localhost:8001") == "http://localhost:8001"
    assert normalize_url("http://localhost:8001/") == "http://localhost:8001"


def test_normalize_url_still_defaults_public_hosts_to_https():
    assert normalize_url("example.com") == "https://example.com"
