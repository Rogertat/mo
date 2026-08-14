"""Unit tests for CDP Phase 10 canary env helpers (default off)."""

from __future__ import annotations

from env_defaults import env_cdp_browser_canary_percent, project_in_cdp_browser_canary


def test_env_cdp_browser_canary_percent_defaults_to_zero(monkeypatch):
    monkeypatch.delenv("CDP_BROWSER_CANARY_PERCENT", raising=False)
    assert env_cdp_browser_canary_percent() == 0
    assert project_in_cdp_browser_canary(42) is False


def test_env_cdp_browser_canary_percent_clamps(monkeypatch):
    monkeypatch.setenv("CDP_BROWSER_CANARY_PERCENT", "150")
    assert env_cdp_browser_canary_percent() == 100
    monkeypatch.setenv("CDP_BROWSER_CANARY_PERCENT", "-5")
    assert env_cdp_browser_canary_percent() == 0
    monkeypatch.setenv("CDP_BROWSER_CANARY_PERCENT", "not-a-number")
    assert env_cdp_browser_canary_percent() == 0


def test_project_in_cdp_browser_canary_sticky(monkeypatch):
    monkeypatch.setenv("CDP_BROWSER_CANARY_PERCENT", "100")
    assert project_in_cdp_browser_canary(1) is True
    monkeypatch.setenv("CDP_BROWSER_CANARY_PERCENT", "0")
    assert project_in_cdp_browser_canary(1) is False
    monkeypatch.setenv("CDP_BROWSER_CANARY_PERCENT", "50")
    # Sticky: same project always maps the same way for a fixed percent.
    a = project_in_cdp_browser_canary("proj-sticky-a")
    b = project_in_cdp_browser_canary("proj-sticky-a")
    assert a is b
