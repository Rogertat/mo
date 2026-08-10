"""P2 — unified Deep Scan caps (manual / diagnose / schedule)."""

from __future__ import annotations

from core.audit.depth_limits import (
    effective_discovery_max_pages,
    effective_sitemap_seed_limit,
    parse_audit_depth_to_limit,
    resolve_deep_scan_page_cap,
)
from env_defaults import (
    env_audit_deep_cdp_discovery_max_pages,
    env_audit_deep_sitemap_seed_limit,
    env_audit_max_pages_per_run,
)


def test_unified_defaults_are_20k(monkeypatch):
    for key in (
        "AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES",
        "AUDIT_DEEP_SITEMAP_SEED_LIMIT",
        "AUDIT_MAX_PAGES_PER_RUN",
    ):
        monkeypatch.delenv(key, raising=False)
    assert env_audit_max_pages_per_run() == 20000
    assert env_audit_deep_cdp_discovery_max_pages() == 20000
    assert env_audit_deep_sitemap_seed_limit() == 20000
    assert effective_discovery_max_pages() == 20000
    assert effective_sitemap_seed_limit() == 20000
    assert parse_audit_depth_to_limit("all") == 20000
    assert parse_audit_depth_to_limit("entire") == 20000
    assert resolve_deep_scan_page_cap(audit_depth="all") == 20000


def test_ui_depth_tiers_win_over_20k_default(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", raising=False)
    assert effective_discovery_max_pages(requested_page_target=50) == 50
    assert resolve_deep_scan_page_cap(audit_depth="50") == 50
    assert resolve_deep_scan_page_cap(requested_page_target=25) == 25
    assert effective_sitemap_seed_limit(requested_page_target=50) == 50


def test_safety_cap_clamps_high_targets(monkeypatch):
    monkeypatch.setenv("AUDIT_MAX_PAGES_PER_RUN", "20000")
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", raising=False)
    assert effective_discovery_max_pages(requested_page_target=100000) == 20000
    assert parse_audit_depth_to_limit("50000") == 20000


def test_seed_limit_never_exceeds_discovery_cap(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_SITEMAP_SEED_LIMIT", "50000")
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES", "20000")
    monkeypatch.setenv("AUDIT_MAX_PAGES_PER_RUN", "20000")
    assert effective_sitemap_seed_limit() == 20000
    assert effective_sitemap_seed_limit(requested_page_target=100) == 100
