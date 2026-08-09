"""Env-driven Deep Scan scale limits (discovery / sitemap / in-process batch)."""

from __future__ import annotations

from core.audit.deep_scan.cdp_bfs_crawler import _max_pages
from core.audit.deep_scan.inventory_reconciler import _resolve_sitemap_seed_limit
from core.audit.orchestrator import ComprehensiveAuditService
from env_defaults import (
    env_audit_batch_timeout_seconds,
    env_audit_deep_cdp_discovery_max_pages,
    env_audit_deep_sitemap_seed_limit,
    env_audit_max_concurrent_urls,
)


def test_discovery_max_pages_default(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", raising=False)
    monkeypatch.delenv("AUDIT_MAX_PAGES_PER_RUN", raising=False)
    assert env_audit_deep_cdp_discovery_max_pages() == 20000
    assert _max_pages() == 20000


def test_discovery_max_pages_env(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", "12000")
    monkeypatch.setenv("AUDIT_MAX_PAGES_PER_RUN", "20000")
    assert env_audit_deep_cdp_discovery_max_pages() == 12000
    assert _max_pages() == 12000


def test_sitemap_seed_limit_default_and_env(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_SITEMAP_SEED_LIMIT", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", raising=False)
    monkeypatch.delenv("AUDIT_MAX_PAGES_PER_RUN", raising=False)
    assert env_audit_deep_sitemap_seed_limit() == 20000
    assert _resolve_sitemap_seed_limit(None) == 20000
    monkeypatch.setenv("AUDIT_DEEP_SITEMAP_SEED_LIMIT", "12000")
    assert _resolve_sitemap_seed_limit(None) == 12000
    assert _resolve_sitemap_seed_limit(50) == 50


def test_in_process_batch_limits_env(monkeypatch):
    monkeypatch.delenv("AUDIT_MAX_CONCURRENT_URLS", raising=False)
    monkeypatch.delenv("AUDIT_BATCH_TIMEOUT_SECONDS", raising=False)
    assert env_audit_max_concurrent_urls() == 6
    assert env_audit_batch_timeout_seconds() == 2400
    assert ComprehensiveAuditService._max_concurrent_audits() == 6
    assert ComprehensiveAuditService._batch_timeout_seconds() == 2400

    monkeypatch.setenv("AUDIT_MAX_CONCURRENT_URLS", "3")
    monkeypatch.setenv("AUDIT_BATCH_TIMEOUT_SECONDS", "3600")
    assert ComprehensiveAuditService._max_concurrent_audits() == 3
    assert ComprehensiveAuditService._batch_timeout_seconds() == 3600
