"""Tests for durable discovery Chrome / sitemap fallback + runtime mode logs."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core.audit.crawler import (
    _discover_sitemap_urls,
    collect_sitemap_candidate_urls,
)
from core.audit.deep_scan.discovery_runtime import (
    EXTRACT_CHROME_BFS,
    EXTRACT_HTTP_SITEMAP,
    EXTRACT_HOW_CHROME,
    EXTRACT_HOW_SITEMAP,
    MODE_CDP_CHROME,
    MODE_ENTRY_ONLY,
    MODE_SITEMAP_FALLBACK,
    MODE_SITEMAP_ONLY,
    SKIP_CDP_FLAG_OFF,
    SKIP_FORCE_SITEMAP,
    SKIP_NODRIVER_OFF,
    describe_chrome_bfs_gate,
    discover_urls_with_chrome_or_fallback,
    extraction_log_fields,
    seed_only_discovery_mode,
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
    assert result["discovery_meta"]["extraction_method"] == EXTRACT_CHROME_BFS
    assert result["discovery_meta"]["chrome_bfs"] == "on"
    assert EXTRACT_HOW_CHROME in result["discovery_meta"]["extraction_how"]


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
    assert result["discovery_meta"]["extraction_method"] == EXTRACT_HTTP_SITEMAP
    assert result["discovery_meta"]["chrome_bfs"] == "off"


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
    assert result["discovery_meta"]["extraction_method"] == EXTRACT_HTTP_SITEMAP
    assert result["discovery_meta"]["skip_reason"] == SKIP_NODRIVER_OFF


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
    assert result["discovery_meta"]["extraction_method"] == EXTRACT_HTTP_SITEMAP
    assert result["discovery_meta"]["chrome_bfs"] == "off"


@pytest.mark.unit
def test_discovery_env_flag_off_skips_chrome_bfs(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "false")
    seeds = {
        "entry": ["https://example.com/"],
        "inventory_seeds": ["https://example.com/seed"],
        "sitemap": ["https://example.com/a"],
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
        side_effect=AssertionError("chrome BFS must stay off"),
    ):
        result = discover_urls_with_chrome_or_fallback(
            audit_session_id="sess-env-off",
            entry_url="https://example.com/",
            platforms=["gtm"],
        )
    assert result["discovery_mode"] == MODE_SITEMAP_ONLY
    assert result["discovery_meta"]["chrome_bfs"] == "off"
    assert result["discovery_meta"]["skip_reason"] == SKIP_CDP_FLAG_OFF
    assert result["discovery_meta"]["extraction_method"] == EXTRACT_HTTP_SITEMAP
    assert EXTRACT_HOW_SITEMAP in result["discovery_meta"]["extraction_how"]


@pytest.mark.unit
def test_discovery_env_flag_off_without_seeds_is_entry_only(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "false")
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
    ):
        result = discover_urls_with_chrome_or_fallback(
            audit_session_id="sess-env-entry",
            entry_url="https://example.com/",
            platforms=["gtm"],
        )
    assert result["discovery_mode"] == MODE_ENTRY_ONLY
    assert result["discovery_meta"]["skip_reason"] == SKIP_CDP_FLAG_OFF


@pytest.mark.unit
def test_discovery_force_sitemap_fallback_skips_chrome(monkeypatch):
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
        return_value=True,
    ), patch(
        "core.audit.deep_scan.discovery_runtime.run_cdp_bfs_discovery_sync",
        side_effect=AssertionError("chrome BFS must stay off"),
    ):
        result = discover_urls_with_chrome_or_fallback(
            audit_session_id="sess-force",
            entry_url="https://example.com/",
            platforms=["launch"],
            force_sitemap_fallback=True,
        )
    assert result["discovery_mode"] == MODE_SITEMAP_FALLBACK
    assert result["fallback_reason"] == SKIP_FORCE_SITEMAP
    assert result["discovery_meta"]["chrome_bfs"] == "off"


@pytest.mark.unit
@pytest.mark.parametrize(
    "cdp_flag,nodriver_on,force,chrome_on,skip",
    [
        (True, True, False, True, ""),
        (False, True, False, False, SKIP_CDP_FLAG_OFF),
        (True, False, False, False, SKIP_NODRIVER_OFF),
        (True, True, True, False, SKIP_FORCE_SITEMAP),
    ],
)
def test_describe_chrome_bfs_gate(monkeypatch, cdp_flag, nodriver_on, force, chrome_on, skip):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "true" if cdp_flag else "false")
    with patch(
        "core.browser.nodriver_pool.nodriver_enabled",
        return_value=nodriver_on,
    ):
        gate = describe_chrome_bfs_gate(force_sitemap_fallback=force)
    assert gate["chrome_bfs_on"] is chrome_on
    assert gate["skip_reason"] == skip
    fields = extraction_log_fields(gate)
    assert fields["chrome_bfs"] == ("on" if chrome_on else "off")
    assert fields["skip_reason"] == skip


@pytest.mark.unit
def test_extraction_log_fields_defaults_when_gate_empty():
    fields = extraction_log_fields({})
    assert fields["chrome_bfs"] == "off"
    assert fields["extraction_method"] == EXTRACT_HTTP_SITEMAP
    assert fields["extraction_how"] == EXTRACT_HOW_SITEMAP
    assert fields["skip_reason"] == ""


@pytest.mark.unit
@pytest.mark.parametrize(
    "has_seeds,force,expected",
    [
        (True, True, MODE_SITEMAP_FALLBACK),
        (True, False, MODE_SITEMAP_ONLY),
        (False, True, MODE_ENTRY_ONLY),
        (False, False, MODE_ENTRY_ONLY),
    ],
)
def test_seed_only_discovery_mode(has_seeds, force, expected):
    assert (
        seed_only_discovery_mode(has_seeds=has_seeds, force_sitemap_fallback=force)
        == expected
    )


@pytest.mark.unit
def test_collect_sitemap_candidate_urls_from_robots():
    meta = collect_sitemap_candidate_urls(
        "https://example.com",
        "User-agent: *\nSitemap:\nSitemap: https://example.com/extra-sitemap.xml\n",
    )
    assert meta["robots_fetched"] is True
    assert meta["robots_sitemap_refs"] == 1
    assert meta["extraction_method"] == EXTRACT_HTTP_SITEMAP
    assert "https://example.com/sitemap.xml" in meta["candidates"]
    assert "https://example.com/extra-sitemap.xml" in meta["candidates"]


@pytest.mark.unit
def test_collect_sitemap_candidate_urls_without_robots():
    meta = collect_sitemap_candidate_urls("https://example.com", None)
    assert meta["robots_fetched"] is False
    assert meta["robots_sitemap_refs"] == 0
    assert len(meta["candidates"]) == 4
    assert EXTRACT_HOW_SITEMAP in meta["extraction_how"]


@pytest.mark.unit
@pytest.mark.asyncio
async def test_discover_sitemap_urls_logs_http_extraction():
    urlset = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://example.com/a</loc></url>"
        "</urlset>"
    )
    robots = "User-agent: *\nSitemap: https://example.com/sitemap.xml\n"
    captured = {}

    class _AuditLog:
        def info(self, message, data=None):
            captured["message"] = message
            captured["data"] = data

    async def _fake_read(url, *args, **kwargs):
        if str(url).endswith("robots.txt"):
            return robots
        return urlset

    with patch("core.audit.crawler._read_text_url_async", side_effect=_fake_read):
        found = await _discover_sitemap_urls(
            "https://example.com/",
            "example.com",
            20,
            audit_logger=_AuditLog(),
        )
    assert any(str(item).rstrip("/") == "https://example.com/a" for item in found)
    assert captured["data"]["extraction_method"] == EXTRACT_HTTP_SITEMAP
    assert captured["data"]["robots_fetched"] is True
    assert captured["data"]["robots_sitemap_refs"] >= 1
    assert captured["data"]["sitemap_urls"] >= 1
