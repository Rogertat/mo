#!/usr/bin/env python3
"""
Quick Adobe Analytics Scan Service
Lightweight service for fast Adobe Analytics presence detection
"""

import asyncio
import re
import sys
import time
import platform
import logging
import os
import random
from datetime import datetime
from typing import Dict, Any, Optional
from playwright.async_api import async_playwright

logger = logging.getLogger(__name__)

# AEP Web SDK: Launch or _satellite or window.alloy + /interact or /ee (no Edge host)
AEP_WEBSDK_PATHS = ["/interact", "/ee/", "/ee"]


def _load_proxy_from_env() -> Optional[Dict[str, str]]:
    """
    Load a single proxy configuration for Playwright from WEBSHARE_PROXIES.

    WEBSHARE_PROXIES format (in .env):
      WEBSHARE_PROXIES=host:port:user:pass,host2:port2:user2:pass2,...

    Returns a dict suitable for Playwright's 'proxy' option or None if disabled/unavailable.
    """
    enable_proxy_rotation = (
        os.getenv("ENABLE_PROXY_ROTATION", "false").lower() == "true"
    )
    if not enable_proxy_rotation:
        return None

    raw = os.getenv("WEBSHARE_PROXIES", "")
    entries = [e.strip() for e in raw.split(",") if e.strip()]
    if not entries:
        logger.info(
            "ENABLE_PROXY_ROTATION=true but WEBSHARE_PROXIES is empty; running quick scan without proxy."
        )
        return None

    valid_proxies: list[Dict[str, str]] = []
    for entry in entries:
        parts = entry.split(":")
        if len(parts) != 4:
            logger.warning(
                "Invalid proxy entry in WEBSHARE_PROXIES "
                "(expected host:port:user:pass): %s",
                entry,
            )
            continue
        host, port, user, pwd = parts
        valid_proxies.append(
            {
                "server": f"http://{host}:{port}",
                "username": user,
                "password": pwd,
            }
        )

    if not valid_proxies:
        logger.info(
            "No valid proxies parsed from WEBSHARE_PROXIES; running quick scan without proxy."
        )
        return None

    chosen = random.choice(valid_proxies)
    logger.info(
        "Quick analytics scan using Webshare proxy with host %s (rotation enabled).",
        chosen.get("server", ""),
    )
    return chosen


def run_quick_scan_in_thread(scan_url: str, scan_session_id: Optional[str]) -> Dict[str, Any]:
    """
    Run the quick scan in a dedicated thread with its own event loop.
    On Windows, uses ProactorEventLoop so Playwright's create_subprocess_exec works.
    Call this from run_in_executor to avoid NotImplementedError on Windows.
    """
    if platform.system() == "Windows" and sys.version_info >= (3, 8):
        policy = asyncio.WindowsProactorEventLoopPolicy()
        loop = policy.new_event_loop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        scanner = QuickAnalyticsScanService()
        return loop.run_until_complete(scanner.scan(scan_url, scan_session_id))
    finally:
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        except Exception:
            pass
        loop.close()


class QuickAnalyticsScanService:
    """Lightweight Adobe Analytics scanner service"""
    
    def __init__(self):
        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None
    
    async def scan(self, url: str, scan_session_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Quick scan for Adobe Analytics presence
        
        Args:
            url: Website URL to scan
            scan_session_id: Optional session ID for progress tracking
            
        Returns:
            Dict containing scan results
        """
        # Import status manager
        from services.quick_scan_status_manager import scan_status_manager
        
        # Track start time
        start_time = time.time()
        start_datetime = datetime.now()
        
        logger.info(f"Starting quick analytics scan for URL: {url}")
        
        try:
            # Phase 1: Initialize browser (0-15%)
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 5, "initializing", "Initializing browser..."
                )
            
            # Normalize URL (handle missing protocol, www, etc.)
            original_url = url
            url = self._normalize_url(url)
            if url != original_url:
                logger.info(f"Normalized URL: {original_url} → {url}")
            
            # Initialize browser
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 10, "initializing", "Starting browser..."
                )
            
            await self._initialize_browser()
            
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 15, "loading", "Browser ready, loading page..."
                )
            
            # Phase 2: Load page and detect analytics (15-70%)
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 20, "loading", "Loading page and detecting analytics..."
                )
            
            results = await self._detect_adobe_analytics(url, scan_session_id)
            
            # Phase 3: Analyze JavaScript objects (70-90%)
            # Note: JS object checking is now done in _check_javascript_objects() method
            # which is called at the end of _detect_adobe_analytics()
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 80, "analyzing", "Phase 3 complete: JavaScript analysis finished"
                )
            
            # Calculate duration
            end_time = time.time()
            duration_seconds = end_time - start_time
            duration_formatted = self._format_duration(duration_seconds)
            
            # Add timing information to results
            results['scan_duration_seconds'] = round(duration_seconds, 2)
            results['scan_duration_formatted'] = duration_formatted
            results['scan_start_time'] = start_datetime.isoformat()
            results['scan_end_time'] = datetime.now().isoformat()
            
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 90, "finalizing", "Finalizing results..."
                )
            
            logger.info(f"Quick scan completed successfully in {duration_formatted}")
            
            return results
            
        except Exception as e:
            # Calculate duration even on failure
            end_time = time.time()
            duration_seconds = end_time - start_time
            duration_formatted = self._format_duration(duration_seconds)
            
            # Categorize errors for appropriate handling
            error_str = str(e)
            
            # Check for DNS/domain errors (user input issues, not system errors)
            is_dns_error = (
                'name not resolved' in error_str.lower() or
                'ERR_NAME_NOT_RESOLVED' in error_str or
                'domain' in error_str.lower() and 'could not be found' in error_str.lower() or
                isinstance(e, ValueError) and 'domain' in error_str.lower()
            )
            
            # Check for timeout errors (expected for sites without analytics)
            is_timeout_error = (
                isinstance(e, TimeoutError) or
                'timeout' in error_str.lower() or
                'Page.wait_for_function' in error_str or
                'wait_for_function' in error_str
            )
            
            # Log errors appropriately
            if is_dns_error:
                # DNS errors are user input issues - log as warning, not error
                logger.warning(f"Quick scan DNS error: {error_str}")
            elif is_timeout_error:
                logger.debug(f"Quick scan timeout (expected): {error_str}")
            else:
                logger.error(f"Quick scan failed: {error_str}")
            
            if scan_session_id:
                from services.quick_scan_status_manager import scan_status_manager
                # Only fail scan for non-timeout, non-DNS errors
                # DNS errors are handled gracefully with user-friendly messages
                if not is_timeout_error and not is_dns_error:
                    scan_status_manager.fail_scan(scan_session_id, error_str)
            
            return {
                "success": False,
                "error": str(e),
                "url": url,
                "adobe_beacons_detected": False,
                "launch_container_detected": False,
                "rsids_found": [],
                "beacon_count": 0,
                "websdk_detected": False,
                "websdk_edge_requests": [],
                "tealium_detected": False,
                "tealium_requests": [],
                "scan_duration_seconds": round(duration_seconds, 2),
                "scan_duration_formatted": duration_formatted,
                "scan_start_time": start_datetime.isoformat(),
                "scan_end_time": datetime.now().isoformat(),
                "js_objects": {
                    "hasS": False,
                    "hasSatellite": False,
                    "hasAppMeasurement": False,
                    "hasAlloy": False,
                    "hasUtag": False,
                    "hasDataLayer": False,
                    "hasGoogleTagManager": False,
                    "hasGtag": False
                }
            }
        finally:
            await self._cleanup()
            if scan_session_id:
                from services.quick_scan_status_manager import scan_status_manager
                scan_status_manager.update_progress(
                    scan_session_id, 100, "completed", "Scan complete"
                )
    
    def _normalize_url(self, url: str) -> str:
        """
        Normalize URL to handle missing protocol, www, and other common issues
        
        Args:
            url: Raw URL string that may be missing protocol or www
            
        Returns:
            Normalized URL with protocol and www if needed
        """
        if not url:
            raise ValueError("URL cannot be empty")
        
        # Strip whitespace from both ends
        url = url.strip()
        
        # Remove any leading/trailing slashes (except protocol slashes)
        url = url.lstrip('/').rstrip('/')
        
        # Check if URL already has protocol
        has_protocol = url.startswith(('http://', 'https://'))
        protocol = ''
        
        if has_protocol:
            # Extract protocol and domain separately
            if url.startswith('https://'):
                protocol = 'https://'
                url_without_protocol = url[8:]  # Remove 'https://'
            else:
                protocol = 'http://'
                url_without_protocol = url[7:]  # Remove 'http://'
        else:
            url_without_protocol = url
        
        # Extract domain part to check for www (before any path)
        domain_part = url_without_protocol.split('/')[0]  # Get domain before any path
        original_domain = domain_part  # Store original for replacement
        
        # Check if www. is missing from domain (only for top-level domains)
        if '.' in domain_part and not domain_part.startswith('www.') and 'www.' not in domain_part:
            # Check if it looks like a top-level domain (has TLD like .com, .org, etc.)
            parts = domain_part.split('.')
            if len(parts) == 2:  # example.com format (not subdomain.example.com)
                # Add www. prefix to domain
                domain_part = f'www.{domain_part}'
                # Replace original domain with www version in the URL
                url_without_protocol = url_without_protocol.replace(original_domain, domain_part, 1)
        
        # Add protocol if missing (prefer https://)
        if not has_protocol:
            protocol = 'https://'
        
        # Reconstruct the full URL
        url = f"{protocol}{url_without_protocol}"
        
        return url
    
    async def _initialize_browser(self):
        """Initialize Playwright browser"""
        logger.debug("Initializing browser...")

        # Windows: ensure ProactorEventLoop so Playwright's subprocess spawn works
        if platform.system() == "Windows" and sys.version_info >= (3, 8):
            try:
                policy = asyncio.get_event_loop_policy()
                if type(policy).__name__ != "WindowsProactorEventLoopPolicy":
                    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
                    logger.debug("Set WindowsProactorEventLoopPolicy for Playwright subprocess")
            except Exception as e:
                logger.warning("Could not set Windows event loop policy: %s", e)

        try:
            self.playwright = await async_playwright().start()

            # Load a single proxy for this quick scan run if enabled
            proxy = _load_proxy_from_env()

            launch_kwargs: Dict[str, Any] = {
                "headless": True,
                "args": [
                    "--ignore-certificate-errors",
                    "--ignore-certificate-errors-spki-list",
                    "--disable-web-security",
                    "--disable-features=IsolateOrigins,site-per-process",
                ],
            }
            if proxy:
                launch_kwargs["proxy"] = proxy

            self.browser = await self.playwright.chromium.launch(**launch_kwargs)
            
            self.context = await self.browser.new_context(
                ignore_https_errors=True,
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                viewport={'width': 1920, 'height': 1080}
            )
            
            self.page = await self.context.new_page()
            logger.debug("Browser ready")
        except Exception as e:
            error_msg = str(e)
            if "Executable doesn't exist" in error_msg or "playwright install" in error_msg.lower():
                logger.error("Playwright browsers not installed. Please run: playwright install chromium")
                raise Exception(
                    "Playwright browsers are not installed. "
                    "Please run 'playwright install chromium' in your backend directory. "
                    f"Original error: {error_msg}"
                )
            raise
    
    async def _detect_adobe_analytics(self, url: str, scan_session_id: Optional[str] = None) -> Dict[str, Any]:
        """Detect Adobe Analytics implementation"""
        from services.quick_scan_status_manager import scan_status_manager
        
        # Storage for detection
        beacon_urls = []
        launch_scripts = []
        dtm_scripts = []
        websdk_edge_requests = []
        all_requests = []
        rsids_found = set()
        tealium_requests = []
        tealium_seen = False
        gtm_requests = []
        gtm_seen = False
        ga_requests = []
        ga_seen = False

        # Network request handler - capture ALL requests
        async def handle_request(request):
            nonlocal tealium_seen, gtm_seen, ga_seen
            url_str = request.url
            resource_type = request.resource_type
            all_requests.append({'url': url_str, 'type': resource_type})

            # Detect Adobe Analytics beacons (/b/ss/)
            if '/b/ss/' in url_str:
                beacon_urls.append(url_str)

                # Extract RSID from beacon URL
                try:
                    match = re.search(r'/b/ss/([^/]+)/', url_str)
                    if match:
                        rsid = match.group(1)
                        rsid_list = [r.strip() for r in rsid.split(',')]
                        rsids_found.update(rsid_list)
                except (AttributeError, IndexError, ValueError):
                    pass

            # Detect Adobe Launch scripts
            if re.search(r'launch-[a-zA-Z0-9]+\.min\.js', url_str):
                launch_scripts.append(url_str)

            # Detect DTM (Dynamic Tag Management)
            if re.search(r'satelliteLib-[a-zA-Z0-9]+(?:\.min)?\.js', url_str):
                dtm_scripts.append(url_str)

            # Detect AEP Web SDK /interact or /ee (no Edge host filter)
            if any(p in url_str for p in AEP_WEBSDK_PATHS):
                if url_str not in websdk_edge_requests:
                    websdk_edge_requests.append(url_str)

            # Detect Tealium iQ
            # - tags.tiqcdn.com (common Tealium CDN host)
            # - utag.js / utag.sync.js (Tealium loader)
            if ("tags.tiqcdn.com" in url_str) or re.search(r'(^|/|\?)utag(\.sync)?\.js(\?|$)', url_str):
                tealium_seen = True
                if url_str not in tealium_requests:
                    tealium_requests.append(url_str)

            # Detect Google Tag Manager (GTM) - gtm.js
            # - googletagmanager.com domain (common GTM host)
            # - gtm.js in path or query parameters
            if ("googletagmanager.com" in url_str and "gtm.js" in url_str) or \
               ("gtm.js" in url_str.lower()):
                gtm_seen = True
                if url_str not in gtm_requests:
                    gtm_requests.append(url_str)

            # Detect Google Analytics (GA4) - /gtag/js?id=G-
            if "/gtag/js" in url_str and "?id=G-" in url_str:
                ga_seen = True
                if url_str not in ga_requests:
                    ga_requests.append(url_str)
        
        self.page.on("request", handle_request)
        
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 30, "loading", "Page loaded, waiting for network..."
            )
        
        logger.debug(f"Loading page: {url}")
        try:
            await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
            logger.debug("Page loaded")
        except Exception as goto_error:
            error_str = str(goto_error)
            # Check for DNS/network errors
            is_dns_error = (
                'ERR_NAME_NOT_RESOLVED' in error_str or
                'net::ERR_NAME_NOT_RESOLVED' in error_str or
                'name not resolved' in error_str.lower() or
                'dns' in error_str.lower() and 'error' in error_str.lower()
            )
            
            if is_dns_error:
                # Extract domain from URL for better error message
                from urllib.parse import urlparse
                try:
                    parsed = urlparse(url)
                    domain = parsed.netloc or parsed.path.split('/')[0]
                except:
                    domain = url
                
                error_msg = f"Domain '{domain}' could not be found. Please check that the domain name is correct and exists."
                logger.warning(f"DNS resolution failed for {url}: {error_msg}")
                raise ValueError(error_msg) from goto_error
            else:
                # Re-raise other navigation errors
                raise
        
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 40, "loading", "Network idle, handling cookies..."
            )
        
        # Wait for network to settle
        try:
            await self.page.wait_for_load_state("networkidle", timeout=5000)
        except Exception as e:
            # Network idle timeout is expected for busy sites
            if 'timeout' in str(e).lower():
                logger.debug("Network idle timeout (expected for busy sites)")
            pass
        
        # Additional buffer for delayed scripts after network idle
        await asyncio.sleep(2)
        
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 50, "loading", "Cookie consent handled, waiting for analytics..."
            )
        
        # Handle cookie consent
        await self._handle_cookies()
        
        # Wait for scripts to load after cookie consent
        await asyncio.sleep(3)
        
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 60, "loading", "Checking for analytics scripts..."
            )
        
        # First, check if we already detected analytics (beacons or scripts)
        # If we already have evidence, we don't need to wait
        analytics_already_detected = (
            len(beacon_urls) > 0 or 
            len(launch_scripts) > 0 or 
            len(dtm_scripts) > 0
        )
        
        # Also check if JavaScript objects are already present (incl. window.alloy for Web SDK)
        try:
            js_check_early = await self.page.evaluate("""
                () => ({
                    hasS: typeof window.s !== 'undefined',
                    hasSatellite: typeof window._satellite !== 'undefined',
                    hasAppMeasurement: typeof window.AppMeasurement !== 'undefined',
                    hasAlloy: typeof window.alloy !== 'undefined',
                    hasUtag: typeof window.utag !== 'undefined',
                    hasDataLayer: typeof window.dataLayer !== 'undefined',
                    hasGoogleTagManager: typeof window.google_tag_manager !== 'undefined',
                    hasGtag: typeof window.gtag !== 'undefined'
                })
            """)
            analytics_already_detected = analytics_already_detected or (
                js_check_early.get('hasS') or 
                js_check_early.get('hasSatellite') or 
                js_check_early.get('hasAppMeasurement') or
                js_check_early.get('hasAlloy') or
                js_check_early.get('hasUtag') or
                js_check_early.get('hasDataLayer') or
                js_check_early.get('hasGoogleTagManager') or
                js_check_early.get('hasGtag')
            )
        except Exception:
            pass

        # Only wait for analytics scripts if we haven't detected anything yet
        # This prevents unnecessary timeouts for sites without analytics or sites where analytics is already working
        if not analytics_already_detected:
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 62, "loading", "Waiting for analytics scripts to load..."
                )
            
            logger.debug("No analytics detected yet, waiting for scripts to load...")
            try:
                # Wait for Launch, AppMeasurement, Web SDK (window.alloy), GTM, or GA
                await self.page.wait_for_function(
                    "typeof window._satellite !== 'undefined' || typeof window.s !== 'undefined' || typeof window.AppMeasurement !== 'undefined' || typeof window.alloy !== 'undefined' || typeof window.dataLayer !== 'undefined' || typeof window.google_tag_manager !== 'undefined' || typeof window.gtag !== 'undefined'",
                    timeout=5000
                )
                logger.debug("Analytics scripts detected after wait")
                if scan_session_id:
                    scan_status_manager.update_progress(
                        scan_session_id, 65, "loading", "Analytics scripts detected"
                    )
            except Exception as e:
                # This is expected for sites without analytics - no need to log as error
                if 'timeout' in str(e).lower() or 'Page.wait_for_function' in str(e):
                    logger.debug("Analytics scripts not found (site may not have analytics)")
                pass
        else:
            logger.debug("Analytics already detected via beacons/scripts, skipping wait")
            if scan_session_id:
                scan_status_manager.update_progress(
                    scan_session_id, 65, "loading", "Analytics already detected"
                )
        
        # Simulate user interactions to trigger delayed analytics
        logger.debug("Simulating user interactions...")
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 67, "loading", "Simulating user interactions..."
            )
        
        await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
        await asyncio.sleep(1)
        
        # Scroll back to top
        await self.page.evaluate("window.scrollTo(0, 0)")
        await asyncio.sleep(1)
        
        try:
            await self.page.mouse.move(100, 100)
            await self.page.mouse.move(500, 500)
        except Exception:
            pass
        
        # Final wait for any delayed beacons
        await asyncio.sleep(5)
        
        # Search through all requests for beacon patterns (catch any missed beacons)
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 69, "loading", "Finalizing beacon detection..."
            )
        
        for req in all_requests:
            req_url = req['url']
            if '/b/ss/' in req_url and req_url not in beacon_urls:
                beacon_urls.append(req_url)
                # Extract RSID if not already found
                try:
                    match = re.search(r'/b/ss/([^/]+)/', req_url)
                    if match:
                        rsid = match.group(1)
                        rsid_list = [r.strip() for r in rsid.split(',')]
                        rsids_found.update(rsid_list)
                except (AttributeError, IndexError, ValueError):
                    pass
            # Catch Web SDK /interact or /ee from second pass
            if any(p in req_url for p in AEP_WEBSDK_PATHS):
                if req_url not in websdk_edge_requests:
                    websdk_edge_requests.append(req_url)
            # Catch GTM from second pass
            if (("googletagmanager.com" in req_url and "gtm.js" in req_url) or \
                ("gtm.js" in req_url.lower())) and req_url not in gtm_requests:
                gtm_requests.append(req_url)
                gtm_seen = True
            # Catch GA from second pass
            if "/gtag/js" in req_url and "?id=G-" in req_url and req_url not in ga_requests:
                ga_requests.append(req_url)

        # Phase 2 complete - end at 70%
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 70, "loading", "Phase 2 complete: Analytics detection finished"
            )
        
        # Check JavaScript objects (moved to Phase 3)
        js_check = await self._check_javascript_objects(scan_session_id)

        # AEP Web SDK: (Launch OR _satellite OR window.alloy) AND /interact or /ee
        has_launch_or_alloy = (
            len(launch_scripts) > 0 or
            js_check.get('hasSatellite') or
            js_check.get('hasAlloy', False)
        )
        has_interact_ee = len(websdk_edge_requests) > 0
        websdk_detected = has_launch_or_alloy and has_interact_ee

        tealium_detected = bool(tealium_seen) or bool(js_check.get("hasUtag", False))
        gtm_detected = bool(gtm_seen) or bool(js_check.get("hasDataLayer", False)) or bool(js_check.get("hasGoogleTagManager", False))
        ga_detected = bool(ga_seen) or bool(js_check.get("hasGtag", False))

        logger.info(
            f"AEP Web SDK scan result: launch_or_alloy={has_launch_or_alloy} "
            f"(Launch={len(launch_scripts)}, _satellite={js_check.get('hasSatellite')}, window.alloy={js_check.get('hasAlloy')}), "
            f"interact_ee={has_interact_ee} (count={len(websdk_edge_requests)}), websdk_detected={websdk_detected}, "
            f"GTM detected={gtm_detected}, GA detected={ga_detected}"
        )

        # Compile results
        adobe_detected = len(beacon_urls) > 0 or js_check['hasS'] or js_check['hasAppMeasurement']
        launch_detected = len(launch_scripts) > 0 or js_check['hasSatellite']

        return {
            "success": True,
            "url": url,
            "adobe_beacons_detected": len(beacon_urls) > 0,
            "launch_container_detected": launch_detected,
            "rsids_found": list(rsids_found),
            "beacon_count": len(beacon_urls),
            "beacon_urls": beacon_urls,
            "launch_scripts": launch_scripts,
            "dtm_scripts": dtm_scripts,
            "websdk_detected": websdk_detected,
            "websdk_edge_requests": websdk_edge_requests,
            "tealium_detected": tealium_detected,
            "tealium_requests": tealium_requests,
            "gtm_detected": gtm_detected,
            "gtm_requests": gtm_requests,
            "ga_detected": ga_detected,
            "ga_requests": ga_requests,
            "js_objects": js_check,
            "scan_timestamp": datetime.now().isoformat()
        }
    
    async def _check_javascript_objects(self, scan_session_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Phase 3: Check JavaScript objects for Adobe Analytics (70-90%)
        
        This method performs comprehensive JavaScript object analysis to detect
        Adobe Analytics implementations including:
        - AppMeasurement.js (window.s)
        - Adobe Launch (window._satellite)
        - Legacy AppMeasurement (window.AppMeasurement)
        
        Args:
            scan_session_id: Optional session ID for progress tracking
            
        Returns:
            Dict containing JavaScript object check results with version information
        """
        from services.quick_scan_status_manager import scan_status_manager
        
        # Phase 3 start - Begin JavaScript object analysis
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 72, "analyzing", "Starting JavaScript object analysis..."
            )
        
        logger.debug("Phase 3: Checking JavaScript objects for Adobe Analytics...")
        
        # Evaluate JavaScript objects (Adobe Analytics + AEP Web SDK window.alloy + GTM + GA)
        js_check = await self.page.evaluate("""
            () => {
                return {
                    hasS: typeof window.s !== 'undefined',
                    hasSatellite: typeof window._satellite !== 'undefined',
                    hasAppMeasurement: typeof window.AppMeasurement !== 'undefined',
                    hasAlloy: typeof window.alloy !== 'undefined',
                    hasUtag: typeof window.utag !== 'undefined',
                    hasDataLayer: typeof window.dataLayer !== 'undefined',
                    hasGoogleTagManager: typeof window.google_tag_manager !== 'undefined',
                    hasGtag: typeof window.gtag !== 'undefined',
                    sVersion: window.s && window.s.version ? window.s.version : null,
                    satelliteVersion: window._satellite && window._satellite.buildInfo ? window._satellite.buildInfo.buildDate : null,
                    dataLayerLength: window.dataLayer ? window.dataLayer.length : 0
                }
            }
        """)
        
        # Phase 3 progress update
        if scan_session_id:
            scan_status_manager.update_progress(
                scan_session_id, 78, "analyzing", "JavaScript objects analyzed, compiling results..."
            )
        
        logger.debug(f"JavaScript check results: {js_check}")
        
        return js_check
    
    async def _handle_cookies(self):
        """Handle cookie consent popups"""
        logger.debug("Handling cookie consent...")
        
        cookie_selectors = [
            # Common generic buttons
            'button:has-text("Accept")',
            'button:has-text("ACCEPT")',
            'button:has-text("accept")',
            'button:has-text("Agree")',
            'button:has-text("I agree")',
            'button:has-text("Allow")',
            'button:has-text("Allow all")',
            'button:has-text("Allow All")',
            'button:has-text("Allow all cookies")',
            'button:has-text("Allow All Cookies")',
            # Attribute based
            '[id*="accept"]',
            '[id*="Accept"]',
            '[class*="accept"]',
            '[class*="Accept"]',
            '[aria-label*="accept"]',
            '[aria-label*="Accept"]',
            # Generic cookie containers
            '.cookie-accept',
            '#cookie-accept',
            '[class*="cookie"] button',
            '[id*="cookie"] button'
        ]
        
        for selector in cookie_selectors:
            try:
                button = self.page.locator(selector).first
                if await button.is_visible(timeout=1000):
                    await button.click()
                    logger.debug("Cookie consent accepted")
                    await asyncio.sleep(2)
                    return
            except Exception:
                continue
        
        logger.debug("No cookie consent popup found")
    
    def _format_duration(self, seconds: float) -> str:
        """
        Format duration in seconds to human-readable format
        
        Args:
            seconds: Duration in seconds
            
        Returns:
            Formatted duration string (e.g., "1m 23s", "45s", "2.5s")
        """
        if seconds < 60:
            return f"{seconds:.1f}s"
        elif seconds < 3600:
            minutes = int(seconds // 60)
            secs = seconds % 60
            return f"{minutes}m {secs:.1f}s"
        else:
            hours = int(seconds // 3600)
            minutes = int((seconds % 3600) // 60)
            secs = seconds % 60
            return f"{hours}h {minutes}m {secs:.1f}s"
    
    async def _cleanup(self):
        """Cleanup browser resources with detailed error handling"""
        cleanup_errors = []
        
        try:
            if self.page:
                await self.page.close()
        except Exception as e:
            cleanup_errors.append(f"Page close error: {e}")
        
        try:
            if self.context:
                await self.context.close()
        except Exception as e:
            cleanup_errors.append(f"Context close error: {e}")
        
        try:
            if self.browser:
                await self.browser.close()
        except Exception as e:
            cleanup_errors.append(f"Browser close error: {e}")
        
        try:
            if self.playwright:
                await self.playwright.stop()
        except Exception as e:
            cleanup_errors.append(f"Playwright stop error: {e}")
        
        if cleanup_errors:
            logger.warning(f"Cleanup warnings: {'; '.join(cleanup_errors)}")

