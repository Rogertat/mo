"""Diagnose stay-on-page — flag default ON."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from core.audit.cdp_slice.stay_on_page import (
    PICK_TIMEOUT_S,
    RESTORE_TIMEOUT_S,
    bind_diagnose_tab,
    click_staying_on_page,
    pick_timeout_s,
    restore_timeout_s,
    stay_on_page_enabled,
)
from core.audit.cdp_slice.waits import PageStepTimeout


def test_flag_on_is_default(monkeypatch):
    monkeypatch.delenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", raising=False)
    assert stay_on_page_enabled() is True
    assert pick_timeout_s() == PICK_TIMEOUT_S
    assert restore_timeout_s() == RESTORE_TIMEOUT_S


def test_flag_off_when_explicitly_disabled(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "false")
    assert stay_on_page_enabled() is False


def test_flag_on(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "true")
    assert stay_on_page_enabled() is True


def test_bind_diagnose_tab_noop_when_flag_off(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "false")

    class Tab:
        async def get(self, url):
            return url

    tab = Tab()
    assert bind_diagnose_tab(tab) is tab
    assert getattr(tab, "_audit_timeouts_bound", False) is False


def test_bind_diagnose_tab_wraps_when_flag_on(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "true")

    class Tab:
        async def get(self, url):
            return url

        async def evaluate(self, script):
            return True

    tab = bind_diagnose_tab(Tab())
    assert getattr(tab, "_audit_timeouts_bound", False) is True


@pytest.mark.asyncio
async def test_click_staying_on_page_passes_prevent_navigation():
    tab = object()
    with patch(
        "core.audit.cdp_slice.runtime.click_selector",
        new_callable=AsyncMock,
        return_value=True,
    ) as click:
        assert await click_staying_on_page(tab, "a.logo") is True
        click.assert_awaited_once_with(tab, "a.logo", prevent_navigation=True)


@pytest.mark.asyncio
async def test_pick_returns_none_when_flag_on_and_hangs(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "true")
    from core.celery_audit_consumer import pick

    class HangTab:
        async def query_selector_all(self, selector):
            await asyncio.sleep(30)
            return []

    with patch(
        "core.audit.cdp_slice.stay_on_page.pick_timeout_s",
        return_value=0.2,
    ):
        assert await pick(HangTab(), "input[type=file]") is None


@pytest.mark.asyncio
async def test_pick_unbounded_when_flag_off(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "false")
    from core.celery_audit_consumer import pick

    class FastTab:
        async def query_selector_all(self, selector):
            return []

    assert await pick(FastTab(), "a.logo") is None


@pytest.mark.asyncio
async def test_act_click_uses_stay_on_page(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "true")
    from core.celery_audit_consumer import act

    spec = SimpleNamespace(action="click", selector="a.logo", key="logo_home")
    with patch(
        "core.celery_audit_consumer.click_staying_on_page",
        new_callable=AsyncMock,
        return_value=True,
    ) as click:
        out = await act(object(), spec)
    assert out == {"exercised": True, "reason": "click"}
    click.assert_awaited_once()


@pytest.mark.asyncio
async def test_restore_url_times_out_when_flag_on(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "true")
    from core.celery_audit_consumer import _restore_url

    class HangTab:
        async def evaluate(self, script):
            return "https://other.example/"

        async def get(self, url):
            await asyncio.sleep(30)

    with patch(
        "core.celery_audit_consumer.restore_timeout_s",
        return_value=0.2,
    ):
        await asyncio.wait_for(_restore_url(HangTab(), "https://stay.example/"), timeout=2.0)


@pytest.mark.asyncio
async def test_restore_skips_get_when_url_matches(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "true")
    from core.celery_audit_consumer import _restore_url

    class Tab:
        def __init__(self):
            self.got = []

        async def evaluate(self, script):
            return "https://stay.example/"

        async def get(self, url):
            self.got.append(url)

    tab = Tab()
    await _restore_url(tab, "https://stay.example/")
    assert tab.got == []


@pytest.mark.asyncio
async def test_restore_url_if_needed_times_out_on_hanging_get():
    from core.audit.cdp_slice.runtime import restore_url_if_needed

    class HangTab:
        async def evaluate(self, script):
            return "https://other.example/"

        async def get(self, url):
            await asyncio.sleep(30)

    with patch(
        "core.audit.cdp_slice.runtime.restore_timeout_s",
        return_value=0.2,
    ):
        await asyncio.wait_for(
            restore_url_if_needed(HangTab(), "https://stay.example/"),
            timeout=2.0,
        )


@pytest.mark.asyncio
async def test_bind_tab_get_times_out(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_STAY_ON_PAGE", "true")

    class HangTab:
        async def get(self, url):
            await asyncio.sleep(30)
            return url

        async def evaluate(self, script):
            return True

    with patch(
        "core.audit.cdp_slice.waits.env_page_nav_timeout_s",
        return_value=0.2,
    ):
        tab = bind_diagnose_tab(HangTab())
        with pytest.raises(PageStepTimeout):
            await tab.get("https://hang.example/")
