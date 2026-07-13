"""
Lightweight launcher detection service.
Detects presence of Adobe Launch on a given URL
using Playwright (network requests + page JS checks).
"""

import asyncio
import logging
import re
from urllib.parse import urlparse
from typing import Dict, Any

from playwright.async_api import async_playwright

from core.platform.launch.library_registry import LAUNCH_SCRIPT_RE

logger = logging.getLogger(__name__)

# Network patterns
# Adobe Launch / Adobe Analytics
ADOBE_LAUNCH_PATTERNS = [
    LAUNCH_SCRIPT_RE,
    re.compile(r"satelliteLib-[a-zA-Z0-9]+", re.I),
    re.compile(r"adobedtm\.com", re.I),
    re.compile(r"/b/ss/", re.I),
]
# Google Tag Manager (supports gtm.js from default and custom hosts)
GTM_PATTERNS = [
    # Standard GTM script
    re.compile(r"gtm\.js\?id=GTM-[A-Z0-9]+", re.I),
    # Common alternate host patterns (e.g. metrics.unionbankph.com/gtm.js?id=GTM-XXXX)
    re.compile(r"/gtm\.js\?id=GTM-[A-Z0-9]+", re.I),
    re.compile(r"metrics\.unionbankph\.com/gtm\.js\?id=GTM-[A-Z0-9]+", re.I),
]
AEP_WEB_SDK_PATTERNS = [
    re.compile(r"alloy\.min\.js", re.I),
    re.compile(r"/alloy/", re.I),
    re.compile(r"adobedc\.net/.*/alloy", re.I),
]

CONSENT_COOKIE_CANDIDATES = [
    ("cookie_consent_level", "functional,marketing"),
    ("cookie_consent_level", "functional|marketing"),
]


async def _apply_tracking_consent_cookies(context, page_url: str) -> None:
    """Preseed common consent cookie values so consent-gated tags can execute."""
    try:
        parsed = urlparse(page_url or "")
        host = (parsed.hostname or "").strip().lower()
        if not host:
            return
        domain_values = {host}
        if host.startswith("www.") and len(host) > 4:
            domain_values.add(host[4:])

        cookies = []
        for domain in domain_values:
            for cookie_name, cookie_value in CONSENT_COOKIE_CANDIDATES:
                cookies.append(
                    {
                        "name": cookie_name,
                        "value": cookie_value,
                        "domain": domain,
                        "path": "/",
                    }
                )
        await context.add_cookies(cookies)
    except Exception as e:
        logger.debug("Consent cookie preseed skipped: %s", e)


async def detect_launchers(url: str, timeout_ms: int = 15000) -> Dict[str, Any]:
    """
    Load the URL with Playwright and detect Adobe Launch and GTM presence.
    """
    if not url or not url.strip():
        return {"adobe": False, "error": "URL is required", "detection_method": "none"}

    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    adobe_from_network = False
    gtm_from_network = False
    aep_from_network = False
    adobe_from_js = False
    gtm_from_js = False
    aep_from_js = False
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
        await _apply_tracking_consent_cookies(context, url)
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
            # Adobe patterns
            for pattern in ADOBE_LAUNCH_PATTERNS:
                if pattern.search(req_url):
                    adobe_from_network = True
                    break
            # GTM patterns
            if not gtm_from_network:
                for pattern in GTM_PATTERNS:
                    if pattern.search(req_url):
                        gtm_from_network = True
                        break
            if not aep_from_network:
                for pattern in AEP_WEB_SDK_PATTERNS:
                    if pattern.search(req_url):
                        aep_from_network = True
                        break

        js_check = await page.evaluate(
            """
            () => {
                return {
                    adobe: typeof window._satellite !== 'undefined' || typeof window.s !== 'undefined' || typeof window.AppMeasurement !== 'undefined',
                    gtm: (Array.isArray(window.dataLayer) && window.dataLayer.length > 0) ||
                         typeof window.google_tag_manager !== 'undefined',
                    aep: typeof window.alloy === 'function' || typeof window.adobeDataLayer !== 'undefined',
                };
            }
            """
        )
        adobe_from_js = js_check.get("adobe", False)
        gtm_from_js = js_check.get("gtm", False)
        aep_from_js = js_check.get("aep", False)

        adobe = adobe_from_network or adobe_from_js
        gtm = gtm_from_network or gtm_from_js
        aep = aep_from_network or aep_from_js

        method = "both" if (request_urls and js_check) else ("network" if request_urls else "js")
        return {
            "adobe": bool(adobe),
            "gtm": bool(gtm),
            "aep": bool(aep),
            "error": None,
            "detection_method": method,
        }
    except Exception as e:
        err = str(e)
        if "ERR_NAME_NOT_RESOLVED" in err or "ENOTFOUND" in err.upper():
            logger.warning("Launcher detection DNS error for %s: %s", url, err)
        else:
            logger.exception("Launcher detection failed: %s", e)
        return {
            "adobe": False,
            "gtm": False,
            "aep": False,
            "error": err,
            "detection_method": "none",
        }
    finally:
        if browser:
            await browser.close()
        if playwright:
            await playwright.stop()
