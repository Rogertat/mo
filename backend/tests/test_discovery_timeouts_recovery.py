"""P0 discovery timeouts, deadline fallback, and DISCOVERING stuck recovery."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.audit.deep_scan.cdp_bfs_crawler import DiscoveryResult
from core.audit.deep_scan.discovery_runtime import (
    MODE_CDP_CHROME,
    MODE_SITEMAP_FALLBACK,
    discover_urls_with_chrome_or_fallback,
)
from core.jobs.audit_stuck_recovery import recover_stuck_discovering_audits_sync
from core.jobs.audit_task_config import load_audit_task_limits


@pytest.mark.unit
def test_visibility_timeout_covers_discovery_hard(monkeypatch):
    monkeypatch.delenv("AUDIT_TASK_VISIBILITY_TIMEOUT", raising=False)
    monkeypatch.setenv("AUDIT_TASK_DISCOVERY_HARD", "2700")
    monkeypatch.setenv("AUDIT_TASK_ORCHESTRATOR_HARD", "3600")
    monkeypatch.setenv("AUDIT_TASK_PAGE_HARD", "420")
    limits = load_audit_task_limits()
    assert limits.visibility_timeout >= limits.discovery_hard
    assert limits.visibility_timeout >= 3600


@pytest.mark.unit
def test_force_sitemap_fallback_skips_cdp(monkeypatch):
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
    ) as cdp_sync:
        result = discover_urls_with_chrome_or_fallback(
            audit_session_id="sess-force",
            entry_url="https://example.com/",
            platforms=["gtm"],
            force_sitemap_fallback=True,
        )
    assert result["discovery_mode"] == MODE_SITEMAP_FALLBACK
    assert result["fallback_reason"] == "force_sitemap_fallback"
    cdp_sync.assert_not_called()


@pytest.mark.unit
def test_deadline_with_single_url_falls_back_to_sitemap(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "1")
    seeds = {
        "entry": ["https://example.com/"],
        "inventory_seeds": [],
        "sitemap": ["https://example.com/a", "https://example.com/b"],
        "historical": [],
    }
    discovery = DiscoveryResult(
        urls=["https://example.com/"],
        frontier_empty=False,
        inventory_truncated=True,
        deadline_exceeded=True,
        discovery_max_pages=200,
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
            audit_session_id="sess-dl",
            entry_url="https://example.com/",
            platforms=["launch"],
        )
    assert result["discovery_mode"] == MODE_SITEMAP_FALLBACK
    assert "deadline" in (result["fallback_reason"] or "")


@pytest.mark.unit
def test_deadline_with_partial_urls_keeps_cdp_mode(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "1")
    seeds = {
        "entry": ["https://example.com/"],
        "inventory_seeds": [],
        "sitemap": ["https://example.com/a"],
        "historical": [],
    }
    discovery = DiscoveryResult(
        urls=["https://example.com/", "https://example.com/a", "https://example.com/b"],
        frontier_empty=False,
        inventory_truncated=True,
        deadline_exceeded=True,
        discovery_max_pages=200,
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
            audit_session_id="sess-partial",
            entry_url="https://example.com/",
            platforms=["gtm"],
        )
    assert result["discovery_mode"] == MODE_CDP_CHROME
    assert len(result["rendered_urls"]) == 3
    assert result["discovery_meta"].get("deadline_exceeded") is True


@pytest.mark.unit
def test_recover_stuck_discovering_redispatches_sitemap(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DISCOVERING_STUCK_SECONDS", "60")

    old_audit = MagicMock()
    old_audit.id = 1043
    old_audit.audit_session_id = "audit_stuck_disc"
    old_audit.overall_status = "RUNNING"
    old_audit.total_scenarios = 0
    old_audit.technical_details = {
        "durable_orchestration": True,
        "entry_url": "https://xerago.ai/",
        "platforms": ["gtm"],
        "audit_type": "gtm",
    }
    old_audit.created_date = datetime.now(timezone.utc) - timedelta(seconds=900)

    session = MagicMock()
    session.exec.return_value.all.return_value = [old_audit]

    ledger = SimpleNamespace(snapshot=lambda: SimpleNamespace(page_count=0))
    send_calls = []

    with patch("sqlmodel.Session") as mock_session_cls, patch(
        "core.audit.deep_scan.page_ledger.get_page_ledger",
        return_value=ledger,
    ), patch(
        "core.jobs.audit_stuck_recovery._discovery_heartbeat_fresh",
        return_value=False,
    ), patch(
        "core.jobs.audit_celery_app.audit_celery_app.send_task",
        side_effect=lambda *a, **k: send_calls.append((a, k)),
    ):
        mock_session_cls.return_value.__enter__.return_value = session
        result = recover_stuck_discovering_audits_sync()

    assert result["redispatched_count"] == 1
    assert send_calls
    assert send_calls[0][0][0] == "audit.discover_urls"
    assert send_calls[0][1]["kwargs"]["force_sitemap_fallback"] is True
    assert old_audit.technical_details["discovery_redispatch_count"] == 1


@pytest.mark.unit
def test_recover_stuck_discovering_fails_after_redispatch(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.setenv("AUDIT_DISCOVERING_STUCK_SECONDS", "60")

    old_audit = MagicMock()
    old_audit.id = 1044
    old_audit.audit_session_id = "audit_stuck_disc2"
    old_audit.overall_status = "RUNNING"
    old_audit.total_scenarios = 0
    old_audit.technical_details = {
        "durable_orchestration": True,
        "entry_url": "https://xerago.ai/",
        "platforms": ["gtm"],
        "discovery_redispatch_count": 1,
    }
    old_audit.created_date = datetime.now(timezone.utc) - timedelta(seconds=900)

    session = MagicMock()
    session.exec.return_value.all.return_value = [old_audit]
    ledger = SimpleNamespace(snapshot=lambda: SimpleNamespace(page_count=0))

    with patch("sqlmodel.Session") as mock_session_cls, patch(
        "core.audit.deep_scan.page_ledger.get_page_ledger",
        return_value=ledger,
    ), patch(
        "core.jobs.audit_stuck_recovery._discovery_heartbeat_fresh",
        return_value=False,
    ), patch(
        "core.jobs.audit_task_config.set_cancel_requested"
    ) as mock_cancel:
        mock_session_cls.return_value.__enter__.return_value = session
        result = recover_stuck_discovering_audits_sync()

    mock_cancel.assert_called_once()
    assert result["failed_count"] == 1
    assert old_audit.overall_status == "FAILED"
