from __future__ import annotations

import pytest

from core.audit.cdp_slice.runner import run_cdp_interaction_slice


class _FakeTab:
    async def get(self, _url):
        return None

    async def close(self):
        return None


class _FakeBrowser:
    async def get(self, _url, new_tab=True):
        return _FakeTab()


class _FakeLease:
    def __init__(self):
        self.browser = _FakeBrowser()


class _FakePool:
    async def checkout(self):
        return _FakeLease()

    async def checkin(self, _lease):
        return None

    @classmethod
    def get(cls):
        return cls()


@pytest.mark.asyncio
async def test_run_cdp_interaction_slice_passes_inventory_sink(monkeypatch):
    monkeypatch.setattr(
        "core.audit.cdp_slice.runner.NodriverBrowserPool",
        _FakePool,
    )

    async def _noop(*args, **kwargs):
        return None

    monkeypatch.setattr("core.audit.cdp_slice.runner.cdp_runtime.attach_network", _noop)
    monkeypatch.setattr("core.audit.cdp_slice.runner.cdp_runtime.install_hooks", _noop)
    monkeypatch.setattr("core.audit.cdp_slice.runner.cdp_runtime.apply_consent", _noop)
    monkeypatch.setattr(
        "core.audit.cdp_slice.runner.cdp_runtime.wait_for_platform_beacon",
        _noop,
    )
    monkeypatch.setattr("core.audit.cdp_slice.runner.cdp_runtime.drain_hooks", _noop)

    async def _fake_catalog_slice(*args, **kwargs):
        sink = kwargs.get("inventory_sink")
        sink.append(
            {
                "discovery_id": "abc123",
                "interaction_filter_key": "button_click",
                "page_url": "https://example.com/",
            }
        )
        return [
            {
                "interaction_filter_key": "button_click",
                "status": "PASS",
            }
        ]

    monkeypatch.setattr(
        "core.audit.cdp_slice.runner._run_catalog_slice",
        _fake_catalog_slice,
    )

    sink = []
    scenarios = await run_cdp_interaction_slice(
        "https://example.com/",
        "launch",
        inventory_sink=sink,
    )
    assert len(scenarios) == 1
    assert sink == [
        {
            "discovery_id": "abc123",
            "interaction_filter_key": "button_click",
            "page_url": "https://example.com/",
        }
    ]
