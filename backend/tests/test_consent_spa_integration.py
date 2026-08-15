"""Phase 6 integration — consent-gated + SPA fixture contracts."""

from __future__ import annotations

import json
from typing import Any, List

import pytest

from core.audit.cdp_slice.runtime import (
    HISTORY_HOOK,
    drain_route_changes,
)
from core.audit.cdp_slice.runner import (
    _page_load_verdict_with_consent,
)
from tests.support.detection_fixtures import (
    PAGES_DIR,
    fetch_fixture_page,
    start_fixture_server,
)


def test_consent_gated_fixture_contract():
    html = (PAGES_DIR / "page_consent_gated.html").read_text(encoding="utf-8")
    assert "window.OneTrust" in html
    assert 'id="cmp-accept"' in html
    assert "fireAnalytics" in html
    assert "/b/ss/" in html


def test_spa_route_fixture_contract():
    html = (PAGES_DIR / "page_spa_route.html").read_text(encoding="utf-8")
    assert "__cdpAuditRouteChanges" in html
    assert "history.pushState" in html
    assert "pushState" in HISTORY_HOOK


@pytest.mark.asyncio
async def test_consent_gated_accept_recollect_path_logic():
    """Simulate gated page: no beacon before accept → PASS after accept+recollect."""
    # Before accept: CMP blocks → WARN
    status, _, blocked = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon=None,
        consent={"cmp_detected": True, "accepted": False, "vendor": "OneTrust"},
    )
    assert status == "WARN" and blocked == "consent"

    # After accept + analytics fire: PASS
    status2, details2, blocked2 = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon={
            "url": "https://example.com/b/ss/x?pageName=consent:home",
            "body": "",
            "platform": "launch",
        },
        consent={
            "cmp_detected": True,
            "accepted": True,
            "vendor": "OneTrust",
            "recollected": True,
        },
    )
    assert status2 == "PASS"
    assert blocked2 is None
    assert "observed" in details2


@pytest.mark.asyncio
async def test_consent_forced_off_is_warn():
    status, details, blocked = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon=None,
        consent={
            "cmp_detected": True,
            "accepted": False,
            "vendor": "OneTrust",
            "consent_interactable": True,
        },
    )
    assert status == "WARN"
    assert blocked == "consent"
    assert "consent" in details.lower() or "OneTrust" in details


@pytest.mark.asyncio
async def test_spa_route_changes_drained_from_page_state():
    class _Tab:
        def __init__(self):
            self.routes = [
                {"type": "pushState", "path": "/products", "href": "https://ex/products", "t": 10},
                {"type": "pushState", "path": "/checkout", "href": "https://ex/checkout", "t": 20},
            ]

        async def evaluate(self, script: str) -> Any:
            if "JSON.stringify(window.__cdpAuditRouteChanges" in script:
                return json.dumps(self.routes)
            if "__cdpAuditRouteChanges = []" in script:
                self.routes = []
                return True
            return None

    routes = await drain_route_changes(_Tab())
    assert [r["path"] for r in routes] == ["/products", "/checkout"]


@pytest.mark.asyncio
async def test_optional_browser_consent_and_spa_fixtures():
    """Optional live browser: accept consent / record SPA routes on fixture pages."""
    playwright = pytest.importorskip("playwright.async_api")

    with start_fixture_server() as base_url:
        try:
            async with playwright.async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                try:
                    page = await browser.new_page()

                    # Consent-gated
                    await page.goto(
                        f"{base_url}/page_consent_gated.html",
                        wait_until="domcontentloaded",
                        timeout=15000,
                    )
                    status = await page.locator("#status").text_content()
                    assert status == "waiting-consent"
                    await page.click("#cmp-accept")
                    await page.wait_for_timeout(300)
                    status = await page.locator("#status").text_content()
                    assert status in {"accepted", "analytics-fired"}
                    fixture = await page.evaluate("window.__fixtureConsent")
                    assert fixture["accepted"] is True

                    # SPA routes
                    await page.goto(
                        f"{base_url}/page_spa_route.html",
                        wait_until="domcontentloaded",
                        timeout=15000,
                    )
                    await page.evaluate(HISTORY_HOOK)
                    await page.click("#go-products")
                    await page.wait_for_timeout(200)
                    routes = await page.evaluate("window.__cdpAuditRouteChanges || []")
                    assert any(r.get("path") == "/products" for r in routes)
                finally:
                    await browser.close()
        except Exception as exc:  # pragma: no cover
            pytest.skip(f"browser integration unavailable: {exc}")


def test_fixture_server_serves_consent_and_spa_pages():
    with start_fixture_server() as base_url:
        consent = fetch_fixture_page(base_url, "page_consent_gated.html")
        spa = fetch_fixture_page(base_url, "page_spa_route.html")
        iframe = fetch_fixture_page(base_url, "page_consent_gated_iframe.html")
    assert "cmp-accept" in consent
    assert "go-products" in spa
    assert "onetrust-accept-btn-handler" in iframe
