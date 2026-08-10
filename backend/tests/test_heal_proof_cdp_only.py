"""Post-heal proof must use CDP/nodriver only — never Playwright."""

from __future__ import annotations

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.heal.aep.proof_service import real_audit_page_factory


@pytest.mark.asyncio
async def test_real_audit_page_factory_requires_nodriver(monkeypatch):
    monkeypatch.setenv("AUDIT_BROWSER_ENGINE", "playwright")
    with pytest.raises(RuntimeError, match="AUDIT_BROWSER_ENGINE=nodriver|cdp"):
        async with real_audit_page_factory():
            pass


@pytest.mark.asyncio
async def test_real_audit_page_factory_uses_open_cdp_page(monkeypatch):
    monkeypatch.setenv("AUDIT_BROWSER_ENGINE", "nodriver")
    page = object()

    @asynccontextmanager
    async def _fake_open_cdp_page():
        yield page

    with patch(
        "core.browser.cdp_page_adapter.open_cdp_page",
        _fake_open_cdp_page,
    ):
        async with real_audit_page_factory() as leased:
            assert leased is page


@pytest.mark.asyncio
async def test_launch_runtime_proof_skips_without_cdp(monkeypatch):
    from core.heal.launch.core import runtime_proof as rp

    monkeypatch.setenv("AUDIT_BROWSER_ENGINE", "playwright")
    monkeypatch.setattr(
        rp,
        "build_runtime_proof_contracts",
        lambda *_a, **_k: [{"storage_key": "row1", "source_url": "https://x.test"}],
    )
    with patch("core.heal.launch.core.status_logging.log_heal_runtime_proof_result"):
        result = await rp.run_heal_runtime_proof(
            {"project_id": 1},
            [{"row_key": "row1"}],
            heal_url="https://x.test",
        )
    assert result["skipped"] is True
    assert result["reason"] == "cdp_unavailable"


@pytest.mark.asyncio
async def test_launch_runtime_proof_uses_cdp_session_not_playwright(monkeypatch):
    from core.heal.launch.core import runtime_proof as rp

    monkeypatch.setenv("AUDIT_BROWSER_ENGINE", "nodriver")
    monkeypatch.setattr(
        rp,
        "build_runtime_proof_contracts",
        lambda *_a, **_k: [{"storage_key": "row1", "source_url": "https://x.test"}],
    )

    fake_page = MagicMock()
    fake_page.close = AsyncMock()

    class _FakeSession:
        async def start(self):
            return self

        async def new_page(self):
            return fake_page

        async def close(self):
            return None

    with patch("core.browser.cdp_page_adapter.CdpBrowserSession", _FakeSession), patch(
        "playwright.async_api.async_playwright",
        side_effect=AssertionError("Playwright must not be used for heal proof"),
    ), patch.object(
        rp,
        "run_runtime_proof_for_contract",
        AsyncMock(return_value={"storage_key": "row1", "status": "PASS"}),
    ), patch(
        "core.heal.launch.core.status_logging.log_heal_runtime_proof_result"
    ):
        result = await rp.run_heal_runtime_proof(
            {"project_id": 1},
            [{"row_key": "row1"}],
            heal_url="https://x.test",
        )
    assert result["skipped"] is False
    assert "row1" in result["row_results"]


@pytest.mark.asyncio
async def test_gtm_collect_page_requires_cdp(monkeypatch):
    from core.platform.gtm.data_layer import GtmDataLayerService

    monkeypatch.setenv("AUDIT_BROWSER_ENGINE", "playwright")
    service = GtmDataLayerService(headless=True)
    with pytest.raises(RuntimeError, match="AUDIT_BROWSER_ENGINE=nodriver|cdp"):
        await service.collect_page("https://example.com/")
