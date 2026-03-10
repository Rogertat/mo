"""
Lightweight launcher detection service.
Detects presence of Adobe Launch and/or Google Tag Manager on a given URL
using Playwright (network requests + page JS checks).
"""

import asyncio
import logging
import re
from typing import Dict, Any

from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)

# Network patterns
ADOBE_LAUNCH_PATTERNS = [
    re.compile(r"launch-[a-zA-Z0-9]+\.min\.js", re.I),
    re.compile(r"satelliteLib-[a-zA-Z0-9]+", re.I),
    re.compile(r"adobedtm\.com", re.I),
    re.compile(r"/b/ss/", re.I),
]
GTM_PATTERNS = [
    re.compile(r"googletagmanager\.com.*gtm\.js", re.I),
    re.compile(r"googletagmanager\.com/gtm\.js\?id=GTM-", re.I),
    re.compile(r"gtm\.js\?id=GTM-[A-Z0-9]+", re.I),
]


async def detect_launchers(url: str, timeout_ms: int = 15000) -> Dict[str, Any]:
    """
    Load the URL with Playwright and detect Adobe Launch and/or GTM presence.

    Returns:
        {
            "adobe": bool,
            "gtm": bool,
            "error": str | None,
            "detection_method": "network" | "js" | "both"
        }
    """
    if not url or not url.strip():
        return {"adobe": False, "gtm": False, "error": "URL is required", "detection_method": "none"}

    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    adobe_from_network = False
    gtm_from_network = False
    adobe_from_js = False
    gtm_from_js = False
    request_urls: list = []

    async def handle_request(request):
        request_urls.append(request.url)

    playwright = None
    browser = None

    try:
        playwright = await async_playwright().start()
        browser = await playwright.chromium.launch(
            headless=True,
            args=[
                "--ignore-certificate-errors",
                "--disable-web-security",
            ],
        )
        context = await browser.new_context(
            ignore_https_errors=True,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
        )
        page = await context.new_page()
        page.on("request", handle_request)

        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        await asyncio.sleep(2)
        try:
            await page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        await asyncio.sleep(1)

        for req_url in request_urls:
            for pattern in ADOBE_LAUNCH_PATTERNS:
                if pattern.search(req_url):
                    adobe_from_network = True
                    break
            for pattern in GTM_PATTERNS:
                if pattern.search(req_url):
                    gtm_from_network = True
                    break

        js_check = await page.evaluate(
            """
            () => {
                return {
                    adobe: typeof window._satellite !== 'undefined' || typeof window.s !== 'undefined' || typeof window.AppMeasurement !== 'undefined',
                    gtm: typeof window.google_tag_manager !== 'undefined' || (Array.isArray(window.dataLayer) && window.dataLayer.length >= 0)
                };
            }
            """
        )
        adobe_from_js = js_check.get("adobe", False)
        gtm_from_js = js_check.get("gtm", False)

        adobe = adobe_from_network or adobe_from_js
        gtm_network_seen = any("googletagmanager" in u for u in request_urls)
        gtm = gtm_from_network or (gtm_from_js and gtm_network_seen)

        method = "both" if (request_urls and js_check) else ("network" if request_urls else "js")
        return {
            "adobe": bool(adobe),
            "gtm": bool(gtm),
            "error": None,
            "detection_method": method,
        }
    except Exception as e:
        logger.exception("Launcher detection failed: %s", e)
        return {
            "adobe": False,
            "gtm": False,
            "error": str(e),
            "detection_method": "none",
        }
    finally:
        if browser:
            await browser.close()
        if playwright:
            await playwright.stop()
