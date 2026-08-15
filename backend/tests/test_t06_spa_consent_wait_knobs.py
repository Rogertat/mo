"""T06 — config-driven SPA readiness / consent / discovery wait knobs."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.audit.cdp_slice import runner as cdp_runner
from core.audit.deep_scan import cdp_bfs_crawler
from env_defaults import (
    env_audit_cdp_beacon_wait_seconds,
    env_audit_consent_dismiss_timeout_s,
    env_audit_consent_recollect,
    env_audit_discovery_readiness_max_s,
    env_audit_page_readiness_max_s,
)


@pytest.mark.unit
def test_env_page_readiness_max_s(monkeypatch):
    monkeypatch.setenv("AUDIT_PAGE_READINESS_MAX_S", "7.5")
    assert env_audit_page_readiness_max_s() == pytest.approx(7.5)


@pytest.mark.unit
def test_env_discovery_readiness_max_s(monkeypatch):
    monkeypatch.setenv("AUDIT_DISCOVERY_READINESS_MAX_S", "3")
    assert env_audit_discovery_readiness_max_s() == pytest.approx(3.0)


@pytest.mark.unit
def test_env_beacon_wait_and_consent(monkeypatch):
    monkeypatch.setenv("AUDIT_CDP_BEACON_WAIT_SECONDS", "6")
    monkeypatch.setenv("AUDIT_CONSENT_RECOLLECT", "0")
    monkeypatch.setenv("AUDIT_CONSENT_DISMISS_TIMEOUT_S", "2.5")
    assert env_audit_cdp_beacon_wait_seconds() == pytest.approx(6.0)
    assert env_audit_consent_recollect() is False
    assert env_audit_consent_dismiss_timeout_s() == pytest.approx(2.5)


@pytest.mark.unit
def test_runner_helpers_read_env(monkeypatch):
    monkeypatch.setenv("AUDIT_PAGE_READINESS_MAX_S", "4.25")
    monkeypatch.setenv("AUDIT_CONSENT_DISMISS_TIMEOUT_S", "1.5")
    monkeypatch.setenv("AUDIT_CDP_BEACON_WAIT_SECONDS", "5")
    monkeypatch.setenv("AUDIT_CONSENT_RECOLLECT", "true")
    assert cdp_runner._page_readiness_max_s() == pytest.approx(4.25)
    assert cdp_runner._consent_dismiss_timeout_s() == pytest.approx(1.5)
    assert cdp_runner._beacon_wait_s() == pytest.approx(5.0)
    assert cdp_runner._consent_recollect_enabled() is True


@pytest.mark.unit
@pytest.mark.asyncio
async def test_bfs_uses_readiness_before_link_extract(monkeypatch):
    """Discovery must wait for SPA readiness instead of a fixed sleep."""
    monkeypatch.setenv("AUDIT_DISCOVERY_READINESS_MAX_S", "2.5")
    monkeypatch.setenv("AUDIT_BROWSER_ENGINE", "nodriver")

    readiness = AsyncMock(return_value={"ready": True})
    apply_consent = AsyncMock(return_value={"cmp_detected": False})
    scroll = AsyncMock()

    fake_tab = MagicMock()
    fake_tab.get = AsyncMock()
    fake_tab.evaluate = AsyncMock(
        return_value='<html><a href="/spa/route">r</a></html>'
    )
    fake_tab.close = AsyncMock()

    fake_lease = MagicMock()
    fake_supervisor = MagicMock()
    fake_supervisor.checkout = AsyncMock(return_value=fake_lease)
    fake_supervisor.checkin = AsyncMock()
    fake_supervisor.open_tab = AsyncMock(return_value=fake_tab)
    fake_supervisor.record_page = MagicMock()
    fake_supervisor.should_recycle = MagicMock(return_value=False)
    fake_supervisor.recycle_if_needed = AsyncMock(return_value=fake_lease)
    fake_supervisor.recover_from_crash = AsyncMock(return_value=fake_lease)

    snap = MagicMock(
        discovered=["https://example.com/"],
        visited=["https://example.com/"],
        failed=[],
        excluded=[],
    )
    fr = MagicMock()
    fr.is_cancelled = MagicMock(return_value=False)
    fr.lease_next = MagicMock(side_effect=["https://example.com/", None])
    fr.enqueue = MagicMock()
    fr.mark_visited = MagicMock()
    fr.mark_failed = MagicMock()
    fr.is_empty = MagicMock(return_value=True)
    fr.snapshot = MagicMock(return_value=snap)

    with patch(
        "core.audit.deep_scan.cdp_bfs_crawler.create_frontier",
        return_value=fr,
    ):
        with patch(
            "core.browser.cdp_browser_supervisor.CdpBrowserSupervisor",
            return_value=fake_supervisor,
        ):
            with patch(
                "core.browser.nodriver_pool.nodriver_enabled",
                return_value=True,
            ):
                with patch(
                    "core.audit.cdp_slice.runtime.wait_for_page_readiness",
                    readiness,
                ):
                    with patch(
                        "core.audit.cdp_slice.runtime.apply_consent",
                        apply_consent,
                    ):
                        with patch(
                            "core.audit.cdp_slice.runtime.bounded_scroll",
                            scroll,
                        ):
                            result = await cdp_bfs_crawler.run_cdp_bfs_discovery(
                                "https://example.com/",
                                max_pages=1,
                            )

    readiness.assert_awaited()
    assert readiness.await_args.kwargs.get("max_s") == pytest.approx(2.5)
    apply_consent.assert_awaited()
    assert result.urls == ["https://example.com/"]
