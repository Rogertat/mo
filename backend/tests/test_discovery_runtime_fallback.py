"""Tests for durable discovery Chrome / sitemap fallback + runtime mode logs."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core.audit.deep_scan.discovery_runtime import (
    MODE_CDP_CHROME,
    MODE_ENTRY_ONLY,
    MODE_SITEMAP_FALLBACK,
    MODE_SITEMAP_ONLY,
    discover_urls_with_chrome_or_fallback,
)
from core.jobs.audit_runtime_mode import (
    PROCESS_FASTAPI,
    build_audit_runtime_mode_snapshot,
    log_audit_runtime_mode,
)


@pytest.mark.unit
def test_runtime_mode_snapshot_includes_platforms(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "false")
    snap = build_audit_runtime_mode_snapshot(process=PROCESS_FASTAPI, redis_ping=False)
    assert snap["process"] == PROCESS_FASTAPI
    assert snap["platforms_supported"] == ["launch", "gtm", "aep"]
    assert "durable_orchestration" in snap
    out = log_audit_runtime_mode(process=PROCESS_FASTAPI, redis_ping=False)
    assert out["process"] == PROCESS_FASTAPI


@pytest.mark.unit
def test_discovery_cdp_success_logs_chrome_mode(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "1")
    seeds = {
        "entry": ["https://example.com/"],
        "inventory_seeds": [],
        "sitemap": ["https://example.com/a", "https://example.com/b"],
        "historical": [],
    }
    discovery = SimpleNamespace(
        urls=["https://example.com/", "https://example.com/a"],
        frontier_empty=True,
        as_metadata=lambda: {"cdp": True},
    )
    with patch(
        "core.audit.deep_scan.discovery_runtime.collect_seed_sources_sync",
        return_value=seeds,
    ), patch(
        "core.browser.nodriver_pool.nodriver_enabled",
        return_value=True,
    ), patch(
        "core.audit.deep_scan.discovery_runtime.run_cdp_bfs_discovery_sync",
        return_value=discovery,
    ):
        result = discover_urls_with_chrome_or_fallback(
            audit_session_id="sess-ok",
            entry_url="https://example.com/",
            platforms=["gtm"],
        )
    assert result["discovery_mode"] == MODE_CDP_CHROME
    assert result["platform"] == "gtm"
    assert len(result["rendered_urls"]) == 2


@pytest.mark.unit
@pytest.mark.parametrize(
    "platform,expected",
    [
        ("launch", "launch"),
        ("gtm", "gtm"),
        ("aep", "aep_websdk"),
        ("aep_websdk", "aep_websdk"),
    ],
)
def test_discovery_chrome_failure_uses_sitemap_fallback(monkeypatch, platform, expected):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "1")
    seeds = {
        "entry": ["https://example.com/"],
        "inventory_seeds": ["https://example.com/seed"],
        "sitemap": ["https://example.com/a", "https://example.com/b"],
        "historical": [],
    }
    with patch(
        "core.audit.deep_scan.discovery_runtime.collect_seed_sources_sync",
        return_value=seeds,
    ), patch(
        "core.browser.nodriver_pool.nodriver_enabled",
        return_value=True,
    ), patch(
        "core.audit.deep_scan.discovery_runtime.run_cdp_bfs_discovery_sync",
        side_effect=RuntimeError("NotImplementedError"),
    ):
        result = discover_urls_with_chrome_or_fallback(
            audit_session_id="sess-fb",
            entry_url="https://example.com/",
            platforms=[platform],
        )
    assert result["discovery_mode"] == MODE_SITEMAP_FALLBACK
    assert result["platform"] == expected
    assert result["seed_sources"]["sitemap"]
    assert result["discovery_meta"]["discovery_engine"] == MODE_SITEMAP_FALLBACK


@pytest.mark.unit
def test_discovery_nodriver_off_uses_sitemap_only(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "1")
    seeds = {
        "entry": ["https://example.com/"],
        "inventory_seeds": [],
        "sitemap": ["https://example.com/a"],
        "historical": [],
    }
    with patch(
        "core.audit.deep_scan.discovery_runtime.collect_seed_sources_sync",
        return_value=seeds,
    ), patch(
        "core.browser.nodriver_pool.nodriver_enabled",
        return_value=False,
    ):
        result = discover_urls_with_chrome_or_fallback(
            audit_session_id="sess-soff",
            entry_url="https://example.com/",
            platforms=["aep"],
        )
    assert result["discovery_mode"] == MODE_SITEMAP_ONLY


@pytest.mark.unit
def test_discovery_no_seeds_entry_only_on_chrome_fail(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "1")
    seeds = {
        "entry": ["https://example.com/"],
        "inventory_seeds": [],
        "sitemap": [],
        "historical": [],
    }
    with patch(
        "core.audit.deep_scan.discovery_runtime.collect_seed_sources_sync",
        return_value=seeds,
    ), patch(
        "core.browser.nodriver_pool.nodriver_enabled",
        return_value=True,
    ), patch(
        "core.audit.deep_scan.discovery_runtime.run_cdp_bfs_discovery_sync",
        side_effect=OSError(""),
    ):
        result = discover_urls_with_chrome_or_fallback(
            audit_session_id="sess-entry",
            entry_url="https://example.com/",
            platforms=["launch"],
        )
    assert result["discovery_mode"] == MODE_ENTRY_ONLY
