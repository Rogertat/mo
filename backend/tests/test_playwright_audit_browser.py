"""Tests for audit Playwright stealth helpers and CTA timing defaults."""

import os

from services.playwright_audit_browser import (
    get_chromium_launch_args,
    get_cta_audit_timing,
    is_playwright_stealth_enabled,
)


def test_chromium_launch_args_include_automation_control_disable():
    args = get_chromium_launch_args()
    assert "--disable-blink-features=AutomationControlled" in args


def test_cta_timing_defaults_are_higher_than_legacy():
    timing = get_cta_audit_timing()
    assert timing.ga4_expect_timeout_ms >= 22000
    assert timing.ga4_expect_retry_ms >= 14000
    assert timing.post_click_max_wait_ms >= 28000


def test_cta_timing_env_override(monkeypatch):
    monkeypatch.setenv("AUDIT_CTA_POST_CLICK_MAX_WAIT_MS", "35000")
    timing = get_cta_audit_timing()
    assert timing.post_click_max_wait_ms == 35000


def test_stealth_enabled_by_default(monkeypatch):
    monkeypatch.delenv("AUDIT_PLAYWRIGHT_STEALTH", raising=False)
    assert is_playwright_stealth_enabled() is True


def test_stealth_can_be_disabled(monkeypatch):
    monkeypatch.setenv("AUDIT_PLAYWRIGHT_STEALTH", "false")
    assert is_playwright_stealth_enabled() is False
