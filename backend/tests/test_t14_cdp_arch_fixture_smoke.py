"""T14 — promoted cdp_arch fixtures + nodriver smoke."""

from __future__ import annotations

import asyncio

import nodriver as uc
import pytest

from core.audit.cdp_slice.beacon import classify_platform, is_page_view_beacon
from core.browser.cdp_network_collector import CdpNetworkCollector
from tests.support.detection_fixtures import (
    CDP_ARCH_DIR,
    REQUIRED_CDP_ARCH_FILES,
    fetch_fixture_page,
    start_fixture_server,
)

SCROLL_JS = """
(() => {
  const before = window.scrollY || 0;
  const view = window.innerHeight || 600;
  const height = Math.max(
    document.body ? document.body.scrollHeight : 0,
    document.documentElement ? document.documentElement.scrollHeight : 0
  );
  window.scrollBy(0, Math.max(200, Math.floor(view * 0.8)));
  return { before: before, after: window.scrollY || 0, height: height };
})()
"""


def test_cdp_arch_fixtures_present():
    for name in REQUIRED_CDP_ARCH_FILES:
        assert (CDP_ARCH_DIR / name).is_file(), name


def test_fixture_server_serves_cdp_arch_pages():
    with start_fixture_server(directory=CDP_ARCH_DIR) as base_url:
        for name in REQUIRED_CDP_ARCH_FILES:
            html = fetch_fixture_page(base_url, name)
            assert "<html" in html.lower(), name


@pytest.mark.asyncio
async def test_nodriver_page_view_click_scroll_no_beacon():
    """Nodriver smoke: page_view, click, scroll, no-beacon on localhost."""
    with start_fixture_server(directory=CDP_ARCH_DIR) as base_url:
        browser = await uc.start(headless=True)
        tab = await browser.get("about:blank")
        collector = CdpNetworkCollector(page_id="t14", interaction_id="smoke")
        await collector.attach(tab)
        await collector.install_hooks(tab)

        await tab.get(f"{base_url}/index.html")
        await asyncio.sleep(0.8)
        await collector.drain_hooks(tab)
        page_beacons = collector.qualifying_beacons()
        assert page_beacons, "page_view expected beacons"
        assert any(
            is_page_view_beacon(
                str(b.get("platform") or ""),
                str(b.get("url") or ""),
                str(b.get("body") or b.get("post_data") or ""),
            )
            or "page_view" in str(b.get("url") or "").lower()
            or "pageName=" in str(b.get("url") or "")
            for b in page_beacons
        )
        before_click = len(collector.requests)
        await tab.evaluate("document.getElementById('cta-home').click(); true;")
        await asyncio.sleep(0.6)
        await collector.drain_hooks(tab)
        click_rows = collector.requests[before_click:]
        assert any(
            "pev2=cta_click" in str(r.get("url") or "")
            or "pev2=cta_click" in str(r.get("body") or "")
            or "en=cta_click" in str(r.get("url") or "")
            for r in click_rows
        ), "click expected cta beacon"

        scroll_meta = await tab.evaluate(SCROLL_JS)
        assert scroll_meta is not None
        if isinstance(scroll_meta, dict):
            assert float(scroll_meta.get("after") or 0) >= float(
                scroll_meta.get("before") or 0
            )

        collector2 = CdpNetworkCollector(page_id="t14", interaction_id="none")
        await collector2.attach(tab)
        await collector2.install_hooks(tab)
        await tab.get(f"{base_url}/no-beacon.html")
        await asyncio.sleep(0.5)
        await collector2.drain_hooks(tab)
        assert collector2.summary()["beacon_count"] == 0
        assert not any(
            classify_platform(str(r.get("url") or "")) for r in collector2.requests
        )
        await browser.aclose()
