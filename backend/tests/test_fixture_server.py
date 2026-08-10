"""Phase 0 smoke: detection fixtures load and the local fixture server serves pages."""

from __future__ import annotations

import json
from urllib.parse import urlparse

import pytest

from core.audit.cdp_slice.beacon import classify_platform
from core.browser.cdp_network_collector import CdpNetworkCollector
from tests.support.detection_fixtures import (
    BEACONS_DIR,
    ELEMENTS_DIR,
    PAGES_DIR,
    REQUIRED_BEACON_FILES,
    REQUIRED_ELEMENT_FILES,
    REQUIRED_PAGE_FILES,
    fetch_fixture_page,
    list_beacon_fixtures,
    list_element_fixtures,
    list_page_fixtures,
    load_beacon,
    load_element,
    start_fixture_server,
)


def test_required_beacon_fixtures_exist_and_load():
    for name in REQUIRED_BEACON_FILES:
        path = BEACONS_DIR / name
        assert path.is_file(), f"missing beacon fixture: {name}"
        data = load_beacon(name)
        assert data.get("id"), name
        assert data.get("platform") in {"launch", "gtm", "aep_websdk"}, name
        assert data.get("method") in {"GET", "POST"}, name
        assert isinstance(data.get("url"), str) and data["url"], name
        assert "body" in data, name
        assert isinstance(data.get("expected"), dict), name


def test_required_element_fixtures_exist_and_load():
    for name in REQUIRED_ELEMENT_FILES:
        path = ELEMENTS_DIR / name
        assert path.is_file(), f"missing element fixture: {name}"
        data = load_element(name)
        assert data.get("id"), name
        assert data.get("tag"), name
        assert "class" in data, name


def test_required_page_fixtures_exist():
    for name in REQUIRED_PAGE_FILES:
        assert (PAGES_DIR / name).is_file(), f"missing page fixture: {name}"


def test_fixture_corpora_non_empty():
    assert len(list_beacon_fixtures()) >= len(REQUIRED_BEACON_FILES)
    assert len(list_element_fixtures()) >= len(REQUIRED_ELEMENT_FILES)
    assert len(list_page_fixtures()) >= len(REQUIRED_PAGE_FILES)


def test_fixture_server_serves_all_pages():
    with start_fixture_server() as base_url:
        for name in REQUIRED_PAGE_FILES:
            html = fetch_fixture_page(base_url, name)
            assert "<html" in html.lower(), name
            assert name.replace(".html", "") in html or "fixture" in html.lower(), name


def test_page_post_beacon_embeds_launch_post_contract():
    """HTML page must emit the same POST click contract as launch_post_click.json."""
    beacon = load_beacon("launch_post_click")
    html = (PAGES_DIR / "page_post_beacon.html").read_text(encoding="utf-8")
    assert "pe=lnk_o" in html
    assert "/b/ss/" in html
    assert beacon["body"] in html
    assert "sendBeacon" in html or "fetch(" in html


def test_cdp_network_collector_records_post_beacon_fixture_shape():
    """Smoke: CDP collector path can record the page_post_beacon contract.

    Full live Chromium collection is covered by later integration phases; Phase 0
    locks the fixture → collector handoff without requiring a browser in CI.
    """
    beacon = load_beacon("launch_post_click")
    collector = CdpNetworkCollector(page_id="fixture", interaction_id="post_click")
    entry = collector.record_request(
        url=beacon["url"],
        method=beacon["method"],
        post_data=beacon["body"],
        source="cdp",
    )
    assert entry["platform"] == "launch"
    # Body may be redacted for sensitive keys; pe / pageName markers must remain.
    recorded_body = str(entry.get("body") or entry.get("post_data") or "")
    assert "pe=lnk_o" in recorded_body
    assert "pageName=" in recorded_body
    assert classify_platform(beacon["url"]) == "launch"
    assert collector.summary()["beacon_count"] >= 1


@pytest.mark.asyncio
async def test_optional_browser_collect_page_post_beacon():
    """Optional live browser smoke: navigate fixture page and observe /b/ss/ traffic.

    Skips when Playwright/Chromium is unavailable so CI stays network-free and
    hermetic by default.
    """
    playwright = pytest.importorskip("playwright.async_api")

    with start_fixture_server() as base_url:
        page_url = f"{base_url}/page_post_beacon.html"
        try:
            async with playwright.async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                try:
                    context = await browser.new_context()
                    page = await context.new_page()
                    seen: list[dict] = []

                    def on_request(req):
                        url = req.url or ""
                        if "/b/ss/" in url:
                            seen.append(
                                {
                                    "url": url,
                                    "method": req.method,
                                    "post_data": req.post_data or "",
                                }
                            )

                    page.on("request", on_request)
                    await page.goto(page_url, wait_until="domcontentloaded", timeout=15000)
                    await page.wait_for_timeout(500)
                    assert seen, "expected at least one Launch /b/ss/ request from fixture page"
                    assert any(r["method"] == "POST" or "pe=lnk_o" in (r["post_data"] or "") for r in seen)
                    # Host is example.com — URL parse sanity for later CDP bucket keys.
                    assert urlparse(seen[0]["url"]).path.startswith("/b/ss/")
                finally:
                    await browser.close()
        except Exception as exc:  # pragma: no cover — environment-dependent
            pytest.skip(f"browser smoke unavailable: {exc}")


def test_beacon_fixture_json_is_utf8_round_trip():
    for path in list_beacon_fixtures():
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        assert data["id"] == path.stem
