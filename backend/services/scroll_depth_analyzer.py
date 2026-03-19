import asyncio
import json
from urllib.parse import urlparse, parse_qs
from playwright.async_api import async_playwright
from .cta_tracking_engine import handle_cookie_consent

# Constants
ADOBE_ANALYTICS_TYPE = "Adobe Analytics"
WEBSDK_TYPE = "WebSDK"
GA4_TYPE = "GA4"
HTTPS_PROTOCOL = "https://"
HTTP_PROTOCOL = "http://"

# --- GA4 helpers ---
def _is_ga4_collect_url(u: str) -> bool:
    """Return True if the URL looks like a GA4 Measurement Protocol collect beacon."""
    if not u:
        return False
    u_low = u.lower()
    # Common GA4 endpoints:
    # - https://www.google-analytics.com/g/collect?v=2&tid=G-...&en=...
    # - https://www.google-analytics.com/collect?v=2&tid=G-...&en=...
    return (
        ("google-analytics.com" in u_low or "analytics.google.com" in u_low) and
        ("/g/collect" in u_low or "/collect" in u_low)
    )

def _parse_ga4_event_from_url(u: str) -> dict:
    """Best-effort parse of GA4 event name, tracking id, and scroll percent from URL query params."""
    try:
        parsed = urlparse(u)
        qs = parse_qs(parsed.query)

        def first(key: str):
            v = qs.get(key)
            return v[0] if v else None

        # GA4 generally uses `en=<event_name>` for v=2 beacons
        event_name = first("en") or first("t")
        tracking_id = first("tid")

        # Common ways scroll depth may be encoded by implementations/templates
        percent = (
            first("epn.percent_scrolled") or first("ep.percent_scrolled") or
            first("epn.scroll_percent") or first("ep.scroll_percent") or
            first("ep.event_label") or first("ep.label")
        )

        return {"event_name": event_name, "tracking_id": tracking_id, "percent": percent}
    except Exception:
        return {"event_name": None, "tracking_id": None, "percent": None}

class ScrollDepthAnalyzer:
    def __init__(self, url):
        self.url = url
        self.page_load_events = []
        self.scroll_events = []
        self.page_loaded = False
        
    async def capture_network(self, route, request):
        """Capture network requests for Adobe Analytics, WebSDK, and GA4"""
        url = request.url
        
        # Adobe Analytics detection
        if any(x in url for x in ['/b/ss/', 'omtrdc.net', 'sc.omtrdc.net']):
            event_data = {
                'type': ADOBE_ANALYTICS_TYPE,
                'url': url,
                'during_scroll': not self.page_loaded
            }
            
            if self.page_loaded:
                self.scroll_events.append(event_data)
            else:
                self.page_load_events.append(event_data)
        
        # WebSDK detection
        elif any(x in url for x in ['interact', 'collect', 'edge']) and \
             any(x in url for x in ['adobe.com', 'adobedc.net', 'adobedtm.com', 'experiencecloud.adobe.com']):
            event_data = {
                'type': WEBSDK_TYPE,
                'url': url,
                'during_scroll': not self.page_loaded
            }
            
            if self.page_loaded:
                self.scroll_events.append(event_data)
            else:
                self.page_load_events.append(event_data)

        # GA4 detection (NEW)
        elif _is_ga4_collect_url(url):
            ga4 = _parse_ga4_event_from_url(url)
            event_data = {
                'type': GA4_TYPE,
                'url': url,
                'event_name': ga4.get('event_name'),
                'tracking_id': ga4.get('tracking_id'),
                'percent': ga4.get('percent'),
                'during_scroll': not self.page_loaded
            }

            if self.page_loaded:
                self.scroll_events.append(event_data)
            else:
                self.page_load_events.append(event_data)
        
        await route.continue_()
    
    async def analyze_scroll(self):
        """Main analysis function"""
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
            page = await context.new_page()
            
            # Setup network interception
            await page.route('**/*', self.capture_network)
            
            print(f"Loading URL: {self.url}")
            await page.goto(self.url, wait_until='networkidle')
            await asyncio.sleep(3)
            
            # Mark page as loaded
            self.page_loaded = True
            
            # Get page height
            page_height = await page.evaluate('document.body.scrollHeight')
            
            print("Scrolling page...")
            
            # Scroll to 25%
            await page.evaluate(f'window.scrollTo({{top: {page_height * 0.25}, behavior: "smooth"}})')
            await asyncio.sleep(2)
            
            # Scroll to 50%
            await page.evaluate(f'window.scrollTo({{top: {page_height * 0.50}, behavior: "smooth"}})')
            await asyncio.sleep(2)
            
            # Scroll to 75%
            await page.evaluate(f'window.scrollTo({{top: {page_height * 0.75}, behavior: "smooth"}})')
            await asyncio.sleep(2)
            
            # Scroll to 90%
            await page.evaluate(f'window.scrollTo({{top: {page_height * 0.90}, behavior: "smooth"}})')
            await asyncio.sleep(2)
            
            # Scroll to 100%
            await page.evaluate(f'window.scrollTo({{top: {page_height}, behavior: "smooth"}})')
            await asyncio.sleep(2)
            
            await browser.close()
            
            # Analyze results
            self._analyze_results()
    
    def _analyze_results(self):
        """Analyze captured events and determine PASS/FAIL"""
        print("\n" + "="*50)
        
        page_load_captured = len(self.page_load_events) > 0
        scroll_events_captured = len(self.scroll_events) > 0
        
        # Determine result
        if page_load_captured:
            # Page load was captured, check if scroll events exist
            result = "PASS" if scroll_events_captured else "FAIL"
        else:
            # No page load captured, any events during scroll count
            result = "PASS" if scroll_events_captured else "FAIL"
        
        # Output
        print(f"Scroll tracking: {result}")
        print("="*50)
        
        if result == "PASS":
            print(f"✓ Events captured during scroll: {len(self.scroll_events)}")
            adobe_analytics = sum(1 for e in self.scroll_events if e['type'] == ADOBE_ANALYTICS_TYPE)
            websdk = sum(1 for e in self.scroll_events if e['type'] == WEBSDK_TYPE)
            if adobe_analytics > 0:
                print(f"  - Adobe Analytics: {adobe_analytics} event(s)")
            if websdk > 0:
                print(f"  - Adobe WebSDK: {websdk} event(s)")
        else:
            print("✗ No Adobe Scroll events captured during scroll")

async def main():
    url = input("Enter URL to analyze: ").strip()
    
    if not url.startswith('http'):
        url = HTTPS_PROTOCOL + url
    
    analyzer = ScrollDepthAnalyzer(url)
    await analyzer.analyze_scroll()

if __name__ == "__main__":
    asyncio.run(main())

# Helper functions to reduce cognitive complexity
def _normalize_url(url: str) -> str:
    """Normalize URL by adding protocol if missing"""
    if not url.startswith((HTTP_PROTOCOL, HTTPS_PROTOCOL)):
        return HTTPS_PROTOCOL + url
    return url

def _strip_protocol(url: str) -> str:
    """Remove protocol from URL for comparison"""
    return url.replace(HTTPS_PROTOCOL, '').replace(HTTP_PROTOCOL, '').rstrip('/')

async def _ensure_navigation(page, url: str) -> None:
    """Ensure page is navigated to the target URL"""
    try:
        current_url = page.url
    except Exception:
        current_url = ''
    
    normalized_current = _strip_protocol(current_url)
    normalized_target = _strip_protocol(url)
    
    if normalized_current != normalized_target and not normalized_current.startswith(normalized_target):
        await page.goto(url, wait_until="networkidle", timeout=60000)
    else:
        try:
            await page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass

async def _perform_scroll_sequence(page) -> None:
    """Perform incremental scrolls through the page"""
    page_height = await page.evaluate('document.body.scrollHeight')
    
    for ratio in [0.25, 0.50, 0.75, 0.90, 1.0]:
        await page.evaluate(
            'percent => window.scrollTo({ top: document.body.scrollHeight * percent, behavior: "smooth" })',
            ratio
        )
        await asyncio.sleep(2)

def _build_analysis_result(page_load_events: list, scroll_events: list) -> dict:
    """Build analysis result dictionary"""
    result = "PASS" if len(scroll_events) > 0 else "FAIL"
    adobe_scroll = sum(1 for e in scroll_events if e['type'] == ADOBE_ANALYTICS_TYPE)
    websdk_scroll = sum(1 for e in scroll_events if e['type'] == WEBSDK_TYPE)
    ga4_scroll = sum(1 for e in scroll_events if e.get('type') == GA4_TYPE)

    ga4_percents = []
    for e in scroll_events:
        if e.get('type') == GA4_TYPE and e.get('percent'):
            ga4_percents.append(str(e.get('percent')))
    
    return {
        'result': result,
        'page_load_events': page_load_events,
        'scroll_events': scroll_events,
        'scroll_events_count': len(scroll_events),
        'adobe_analytics_scroll_count': adobe_scroll,
        'websdk_scroll_count': websdk_scroll,
        'ga4_scroll_count': ga4_scroll,
        'ga4_scroll_percents': sorted(set(ga4_percents)),
    }

# New reusable function for integration with existing Playwright Page
async def run_scroll_depth_analysis(page, url, logger=None):
    """Run scroll depth analysis on an existing Playwright Page.

    Returns a dict shaped similarly to the standalone output logic so it can
    be evaluated as PASS when scroll events are captured after initial load.
    """
    page_load_events = []
    scroll_events = []
    page_loaded = False

    def _is_adobe_analytics(u: str) -> bool:
        return any(x in u for x in ['/b/ss/', 'omtrdc.net', 'sc.omtrdc.net'])

    def _is_websdk(u: str) -> bool:
        return (any(x in u for x in ['interact', 'collect', 'edge']) and
                any(x in u for x in ['adobe.com', 'adobedc.net', 'adobedtm.com', 'experiencecloud.adobe.com']))

    def _is_ga4(u: str) -> bool:
        return _is_ga4_collect_url(u)

    async def _on_request(request):
        nonlocal page_loaded
        req_url = request.url
        if _is_adobe_analytics(req_url):
            event = {'type': ADOBE_ANALYTICS_TYPE, 'url': req_url}
            if page_loaded:
                scroll_events.append(event)
            else:
                page_load_events.append(event)
        elif _is_websdk(req_url):
            event = {'type': WEBSDK_TYPE, 'url': req_url}
            if page_loaded:
                scroll_events.append(event)
            else:
                page_load_events.append(event)
        elif _is_ga4(req_url):
            ga4 = _parse_ga4_event_from_url(req_url)
            event = {
                'type': GA4_TYPE,
                'url': req_url,
                'event_name': ga4.get('event_name'),
                'tracking_id': ga4.get('tracking_id'),
                'percent': ga4.get('percent'),
            }
            if page_loaded:
                scroll_events.append(event)
            else:
                page_load_events.append(event)

    # Attach request listener
    page.on("request", _on_request)
    try:
        # Ensure proper URL
        url = _normalize_url(url)

        if logger:
            logger.info(f"[ScrollDepth] Navigating to: {url}")

        # Navigate if needed
        await _ensure_navigation(page, url)

        # attempt cookie consent before scroll so analytics can fire
        try:
            if logger:
                logger.info("[ScrollDepth] Attempting cookie consent")
            await handle_cookie_consent(page)
        except Exception:
            pass

        # small buffer before starting scroll
        await asyncio.sleep(3)
        page_loaded = True

        # Perform scroll sequence
        await _perform_scroll_sequence(page)

        # Build and return result
        result_dict = _build_analysis_result(page_load_events, scroll_events)
        
        if logger:
            logger.info(
                f"[ScrollDepth] Result={result_dict['result']}, scroll_events={result_dict['scroll_events_count']}, "
                f"AA={result_dict['adobe_analytics_scroll_count']}, WebSDK={result_dict['websdk_scroll_count']}"
            )

        return result_dict
    finally:
        # Detach listener to avoid leaks for future analyses
        try:
            page.off("request", _on_request)
        except Exception:
            pass