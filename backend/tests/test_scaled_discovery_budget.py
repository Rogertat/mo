"""Scaled CDP discovery budget: base + pages × avg (URL factor)."""

from __future__ import annotations


def test_scaled_budget_floor_for_small_sites(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_BASE_S", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_AVG_S_PER_PAGE", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S", raising=False)
    from env_defaults import scaled_deep_cdp_discovery_budget_s

    # 50 pages: 300 + 50*1.5 = 375 → floor 900
    assert (
        scaled_deep_cdp_discovery_budget_s(
            requested_page_target=50,
            entry_url="https://example.com/",
        )
        == 900
    )


def test_scaled_budget_grows_with_page_target(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_BASE_S", raising=False)
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_AVG_S_PER_PAGE", "1.5")
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S", raising=False)
    from env_defaults import scaled_deep_cdp_discovery_budget_s

    # xerago-like: 300 + 706*1.5 = 1359
    budget = scaled_deep_cdp_discovery_budget_s(
        requested_page_target=706,
        entry_url="https://xerago.ai/",
    )
    assert budget == 1359

    # estimated seeds alone also scale
    budget2 = scaled_deep_cdp_discovery_budget_s(
        estimated_pages=2000,
        entry_url="https://example.com/",
    )
    assert budget2 == 3300  # 300 + 2000*1.5


def test_scaled_budget_respects_explicit_max_cap(monkeypatch):
    """Explicit MAX still throttles; without it, ideal wins."""
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S", "2000")
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_AVG_S_PER_PAGE", "1.5")
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_BASE_S", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", raising=False)
    from env_defaults import scaled_deep_cdp_discovery_budget_s

    assert (
        scaled_deep_cdp_discovery_budget_s(
            requested_page_target=20000,
            entry_url="https://example.com/",
        )
        == 2000
    )


def test_scaled_budget_uses_ideal_for_10k_without_max(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S", raising=False)
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_BASE_S", raising=False)
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_AVG_S_PER_PAGE", "1.5")
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", raising=False)
    from env_defaults import scaled_deep_cdp_discovery_budget_s

    # 300 + 10000*1.5 = 15300 (ideal), not truncated to 7200
    assert (
        scaled_deep_cdp_discovery_budget_s(
            requested_page_target=10000,
            entry_url="https://example.com/",
        )
        == 15300
    )


def test_scaled_budget_url_factor_increases_deep_paths(monkeypatch):
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S", raising=False)
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_BASE_S", "300")
    monkeypatch.setenv("AUDIT_DEEP_CDP_DISCOVERY_AVG_S_PER_PAGE", "1.0")
    monkeypatch.delenv("AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S", raising=False)
    from env_defaults import scaled_deep_cdp_discovery_budget_s

    flat = scaled_deep_cdp_discovery_budget_s(
        requested_page_target=1000,
        entry_url="https://example.com/",
    )
    deep = scaled_deep_cdp_discovery_budget_s(
        requested_page_target=1000,
        entry_url="https://example.com/a/b/c/d?x=1&y=2",
    )
    assert deep > flat


def test_discovering_stuck_uses_stamped_scaled_budget(monkeypatch):
    monkeypatch.delenv("AUDIT_DISCOVERING_STUCK_SECONDS", raising=False)
    from core.jobs.audit_task_config import discovering_stuck_threshold_seconds

    assert discovering_stuck_threshold_seconds(discovery_budget_s=1359) == 1359 + 180
