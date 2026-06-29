"""Tests for URL crawler disk cache."""

from __future__ import annotations

import json
import time

import pytest

from services.url_crawler_cache import (
    get_url_crawler_cache_dir,
    load_cached_urls,
    save_cached_urls,
)


@pytest.fixture
def cache_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("URL_CRAWLER_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("URL_CRAWLER_CACHE_ENABLED", "true")
    monkeypatch.setenv("URL_CRAWLER_CACHE_TTL_S", "3600")
    return tmp_path


def test_save_and_load_cached_urls(cache_dir):
    save_cached_urls(
        "xerabank.xerago.com",
        "https://xerabank.xerago.com/",
        [
            "https://xerabank.xerago.com/about.html",
            "https://xerabank.xerago.com/contact.html",
        ],
    )

    path = cache_dir / "xerabank.xerago.com.json"
    assert path.is_file()

    loaded = load_cached_urls("xerabank.xerago.com")
    assert loaded == [
        "https://xerabank.xerago.com/about.html",
        "https://xerabank.xerago.com/contact.html",
    ]


def test_cache_miss_when_expired(cache_dir, monkeypatch):
    monkeypatch.setenv("URL_CRAWLER_CACHE_TTL_S", "1")
    save_cached_urls("example.com", "https://example.com/", ["https://example.com/a"])

    path = cache_dir / "example.com.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["cached_at"] = time.time() - 10
    path.write_text(json.dumps(payload), encoding="utf-8")

    assert load_cached_urls("example.com") is None


def test_default_cache_dir_under_backend():
    assert get_url_crawler_cache_dir().name == "url_discovery"
