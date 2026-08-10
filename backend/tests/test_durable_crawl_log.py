"""Tests for durable Celery crawl-file logging (Page / Deep Scan)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.audit.deep_scan.durable_crawl_log import (
    audit_type_for_platforms,
    log_durable_event,
    make_durable_audit_logger,
)
from core.audit.deep_scan.discovery_runtime import (
    MODE_CDP_CHROME,
    discover_urls_with_chrome_or_fallback,
)


@pytest.mark.unit
@pytest.mark.parametrize(
    "platforms,expected",
    [
        (["gtm"], "gtm"),
        (["launch"], "launch"),
        (["aep"], "aep_websdk"),
        (["aep_websdk"], "aep_websdk"),
        (None, "launch"),
        ([], "launch"),
    ],
)
def test_audit_type_for_platforms(platforms, expected):
    assert audit_type_for_platforms(platforms) == expected


@pytest.mark.unit
def test_make_durable_audit_logger_routes_gtm_crawl_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("ENABLE_LOGS", "true")
    monkeypatch.setenv("INTERACTION_LOG", "true")

    with patch(
        "monitoring.logging_config.get_main_logs_dir",
        return_value=tmp_path,
    ), patch(
        "core.audit.deep_scan.durable_crawl_log.resolve_project_id_for_audit",
        return_value=42,
    ):
        crawl_log = make_durable_audit_logger(
            "sess-gtm-1",
            platforms=["gtm"],
            audit_id=1042,
            task_id="task-1",
        )

    assert crawl_log.audit_type == "gtm"
    assert crawl_log.project_id == 42
    assert crawl_log.log_file_path is not None
    assert crawl_log.log_file_path.parent.name == "gtm_crawl"
    crawl_log.info("discovery starting")
    assert crawl_log.log_file_path.exists()
    text = Path(crawl_log.log_file_path).read_text(encoding="utf-8")
    assert "discovery starting" in text


@pytest.mark.unit
def test_log_durable_event_never_raises():
    bad = MagicMock()
    bad.info.side_effect = RuntimeError("boom")
    log_durable_event(bad, "hello")  # must not raise
    log_durable_event(None, "noop")


@pytest.mark.unit
def test_discovery_passes_audit_logger_to_cdp_sync(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY", "1")
    seeds = {
        "entry": ["https://example.com/"],
        "inventory_seeds": [],
        "sitemap": [],
        "historical": [],
    }
    discovery = SimpleNamespace(
        urls=["https://example.com/"],
        frontier_empty=True,
        as_metadata=lambda: {},
    )
    audit_logger = MagicMock()
    with patch(
        "core.audit.deep_scan.discovery_runtime.collect_seed_sources_sync",
        return_value=seeds,
    ), patch(
        "core.browser.nodriver_pool.nodriver_enabled",
        return_value=True,
    ), patch(
        "core.audit.deep_scan.discovery_runtime.run_cdp_bfs_discovery_sync",
        return_value=discovery,
    ) as cdp_sync:
        result = discover_urls_with_chrome_or_fallback(
            audit_session_id="sess-log",
            entry_url="https://example.com/",
            platforms=["gtm"],
            audit_logger=audit_logger,
        )
    assert result["discovery_mode"] == MODE_CDP_CHROME
    assert cdp_sync.call_args.kwargs.get("audit_logger") is audit_logger
    assert audit_logger.info.called or audit_logger.warning.called
