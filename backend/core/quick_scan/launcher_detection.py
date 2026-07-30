"""
Lightweight launcher detection service.
Detects presence of Adobe Launch on a given URL
using nodriver/CDP when enabled, else Playwright.
"""

import asyncio
import logging
import re
from urllib.parse import urlparse
from typing import Dict, Any

from core.browser.nodriver_pool import nodriver_enabled
from core.platform.aep_websdk.scan_detector import aep_websdk_present
from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url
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
    # Google tag/GA loaders map to the same GTM/GA audit category.
    re.compile(r"/gtag/js\?[^#]*\bid=[^&]+", re.I),
]

CONSENT_COOKIE_CANDIDATES = [
    ("cookie_consent_level", "functional,marketing"),
    ("cookie_consent_level", "functional|marketing"),
]

_JS_CHECK = """
() => {
    return {
        adobe: typeof window._satellite !== 'undefined' || typeof window.s !== 'undefined' || typeof window.AppMeasurement !== 'undefined',
        launch: typeof window._satellite !== 'undefined',
        gtm: typeof window.google_tag_manager !== 'undefined' ||
             typeof window.gtag !== 'undefined',
        alloy: typeof window.alloy !== 'undefined' ||
               (Array.isArray(window.__alloyNS) && window.__alloyNS.length > 0),
    };
}
"""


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


def _classify_requests(request_urls: list) -> Dict[str, bool]:
    adobe_from_network = False
    gtm_from_network = False
    launch_from_network = False
    aep_edge_from_network = False
    for req_url in request_urls:
        for pattern in ADOBE_LAUNCH_PATTERNS:
            if pattern.search(req_url):
                adobe_from_network = True
                break
        if LAUNCH_SCRIPT_RE.search(req_url) or re.search(
            r"satelliteLib-[a-zA-Z0-9]+", req_url, re.I
        ):
            launch_from_network = True
        if not gtm_from_network:
            for pattern in GTM_PATTERNS:
                if pattern.search(req_url):
                    gtm_from_network = True
                    break
        if not aep_edge_from_network and is_aep_tracking_url(req_url):
            aep_edge_from_network = True
    return {
        "adobe_from_network": adobe_from_network,
        "gtm_from_network": gtm_from_network,
        "launch_from_network": launch_from_network,
        "aep_edge_from_network": aep_edge_from_network,
    }


def _build_result(
    *,
    request_urls: list,
    js_check: Dict[str, Any],
    network: Dict[str, bool],
) -> Dict[str, Any]:
    adobe_from_js = bool(js_check.get("adobe", False))
    launch_from_js = bool(js_check.get("launch", False))
    gtm_from_js = bool(js_check.get("gtm", False))
    has_alloy_from_js = bool(js_check.get("alloy", False))
    adobe = network["adobe_from_network"] or adobe_from_js
    gtm = network["gtm_from_network"] or gtm_from_js
    aep = aep_websdk_present(
        has_alloy=has_alloy_from_js,
        has_launch=network["launch_from_network"] or launch_from_js,
        has_interact_ee=network["aep_edge_from_network"],
    )
    method = "both" if (request_urls and js_check) else ("network" if request_urls else "js")
    return {
        "adobe": bool(adobe),
        "gtm": bool(gtm),
        "aep": bool(aep),
        "error": None,
        "detection_method": method,
    }


async def _detect_launchers_cdp(url: str, timeout_ms: int) -> Dict[str, Any]:
    from core.browser.cdp_page_adapter import open_cdp_page

    request_urls: list = []

    async with open_cdp_page() as page:
        page.on("request", lambda req: request_urls.append(getattr(req, "url", "") or ""))
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        await asyncio.sleep(2)
        try:
            await page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        await asyncio.sleep(1)
        js_check = await page.evaluate(_JS_CHECK)
        if not isinstance(js_check, dict):
            try:
                from core.browser.cdp_page_adapter import coerce_evaluate_object

                js_check = coerce_evaluate_object(js_check)
            except Exception:
                js_check = {}
        network = _classify_requests(request_urls)
        return _build_result(request_urls=request_urls, js_check=js_check, network=network)


async def _detect_launchers_playwright(url: str, timeout_ms: int) -> Dict[str, Any]:
    from playwright.async_api import async_playwright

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

        js_check = await page.evaluate(_JS_CHECK)
        if not isinstance(js_check, dict):
            try:
                from core.browser.cdp_page_adapter import coerce_evaluate_object

                js_check = coerce_evaluate_object(js_check)
            except Exception:
                js_check = {}
        network = _classify_requests(request_urls)
        return _build_result(request_urls=request_urls, js_check=js_check, network=network)
    finally:
        if browser:
            await browser.close()
        if playwright:
            await playwright.stop()


async def detect_launchers(url: str, timeout_ms: int = 15000) -> Dict[str, Any]:
    """
    Load the URL and detect Adobe Launch / GTM / AEP presence.
    Uses nodriver/CDP when AUDIT_BROWSER_ENGINE enables it.
    """
    if not url or not url.strip():
        return {"adobe": False, "error": "URL is required", "detection_method": "none"}

    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    try:
        if nodriver_enabled():
            logger.info("Launcher detection using AUDIT_BROWSER_ENGINE=nodriver (CDP)")
            return await _detect_launchers_cdp(url, timeout_ms)
        return await _detect_launchers_playwright(url, timeout_ms)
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
