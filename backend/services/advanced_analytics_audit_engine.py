#!/usr/bin/env python3
"""
Advanced Analytics Audit Engine - Implements the 10 core analytics audit logics
Based on phase2copy analytics_audit.py with enhanced detection capabilities
"""

import asyncio
import json
import logging
import re
import time
import uuid
import random
import os
from datetime import datetime
from typing import Dict, List, Any, Optional
from urllib.parse import urlparse, parse_qs

from playwright.async_api import async_playwright, Page, BrowserContext, Response
from sqlmodel import Session

from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB
from services.audit_logger import AuditLogger
from services.comprehensive_category_validator import ComprehensiveCategoryValidator
from services.form_validation_service import FormValidationService
from utils.database_formatters import DatabaseFormatter

# Proxy configuration
def _find_proxies_file() -> Optional[str]:
    """Best-effort search for phase3/proxies.txt from various likely locations.

    This repo can be checked out under a workspace root (Quantix-V2). We try:
    - <workspace_root>/phase3/proxies.txt
    - <repo_root>/phase3/proxies.txt
    - <repo_root>/proxies.txt
    """
    try:
        service_dir = os.path.abspath(os.path.dirname(__file__))
        candidates = []

        # Walk up to workspace root (up to 6 levels), checking for phase3/proxies.txt
        current = service_dir
        for _ in range(6):
            phase3_path = os.path.join(current, "phase3", "proxies.txt")
            proxies_path = os.path.join(current, "proxies.txt")
            candidates.append(phase3_path)
            candidates.append(proxies_path)
            current = os.path.dirname(current)

        for path in candidates:
            if os.path.exists(path):
                return path
    except Exception:
        pass
    return None

def load_proxies() -> List[str]:
    """Load proxies from proxies.txt file using host:port:user:pass per line."""
    proxies: List[str] = []
    try:
        proxy_file = _find_proxies_file()
        if proxy_file and os.path.exists(proxy_file):
            with open(proxy_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line or ':' not in line:
                        continue
                    # Expect 4-part lines; skip invalid
                    parts = line.split(":")
                    if len(parts) >= 4:
                        proxies.append(line)
        if not proxies:
            logger.warning("No proxies loaded from file; proxy rotation will be disabled.")
    except Exception as e:
        logging.error(f"Error loading proxies: {e}")
        proxies = []
    return proxies

def parse_proxy_string(proxy_string):
    """Parse proxy string format: host:port:username:password"""
    try:
        parts = proxy_string.split(':')
        if len(parts) != 4:
            return None
        
        host, port, username, password = parts
        return {
            "server": f"http://{host}:{port}",
            "username": username,
            "password": password
        }
    except Exception:
        return None

def get_random_proxy():
    """Get a random proxy from the loaded proxies"""
    proxies = load_proxies()
    if not proxies:
        return None
    
    proxy_string = random.choice(proxies)
    return parse_proxy_string(proxy_string)

logger = logging.getLogger(__name__)

class AdvancedAnalyticsAuditEngine:
    """Advanced analytics audit engine implementing 10 core audit logics"""
    
    def __init__(self, db: Session):
        self.db = db
        self.logger = logging.getLogger(__name__)
        
        # Initialize comprehensive category validator
        self.category_validator = ComprehensiveCategoryValidator()
        
        # Initialize form validation service
        self.form_validator = FormValidationService()
        
        # Detection patterns for different analytics implementations
        self.detection_patterns = {
            'appmeasurement_direct': {
                'scripts': [r'AppMeasurement\.min\.js', r's_code\.min\.js'],
                'network': [r'/b/ss/', r'AppMeasurement'],
                'dom': [r's\.account', r's\.trackingServer', r's\.code']
            },
            'adobe_launch': {
                'scripts': [r'launch-.*\.min\.js', r'assets\.adobedtm\.com', r'assets\.adobe\.com'],
                'network': [r'assets\.adobedtm\.com', r'assets\.adobe\.com'],
                'dom': [r'_satellite', r'adobeDataLayer']
            },
            'legacy_dtm': {
                'scripts': [r'satelliteLib-.*\.js', r'_satellite'],
                'network': [r'satelliteLib'],
                'dom': [r'_satellite']
            },
            'spa_launch': {
                'scripts': [r'launch-.*\.min\.js'],
                'network': [r'/b/ss/', r'AppMeasurement'],
                'dom': [r'_satellite', r's\.t\(', r's\.tl\(']
            },
            'server_side_sdk': {
                'scripts': [r'alloy\.js', r'web-sdk'],
                'network': [r'edge\.adobedc\.net'],
                'dom': [r'alloy', r'adobeDataLayer']
            }
        }
    
    async def run_comprehensive_audit(self, project_id: int, url: str, audit_logger: AuditLogger, audit_depth: str = "single", enable_proxy_rotation: bool = True) -> Dict[str, Any]:
        """Run comprehensive audit using the 10 core analytics audit logics"""
        
        # Normalize URL to include protocol
        if not url.startswith(('http://', 'https://')):
            url = f'https://{url}'
            audit_logger.info(f"URL normalized to: {url}")
        
        audit_logger.info(f"Starting advanced analytics audit for URL: {url}")
        audit_logger.info(f"Audit depth selected: {audit_depth}")
        audit_logger.current_url = url
        # Initial status
        try:
            audit_logger.info("Audit initialized", {
                "progress_percentage": 1,
                "current_activity": "Initializing"
            })
        except Exception:
            pass
        
        # Calculate pages to scan based on audit depth
        pages_to_scan = self._calculate_pages_from_depth(audit_depth)
        audit_logger.info(f"Target pages to scan: {pages_to_scan}")
        
        # Initialize audit results with real-time tracking
        audit_results = {
            'audit_session_id': audit_logger.audit_session_id,
            'url': url,
            'project_id': project_id,
            'overall_status': 'RUNNING',
            'total_scenarios': 10,  # 10 core audit logics
            'passed_scenarios': 0,
            'failed_scenarios': 0,
            'warning_scenarios': 0,
            'health_score': 0,  # Initialize health score
            'evidence_summary': {
                # planned target; will be overridden with actual count later
                'total_pages_scanned': pages_to_scan,
                'scanning_time': '0s',
                'audit_depth': audit_depth,
                'actual_pages_visited': 0,
                'active_tags_pages': 0,
            },
            'recommendations': [],
            'technical_details': {},
            'scenario_results': [],
            'all_issues': [],  # Initialize all_issues field
        }
        
        # Initialize browser variable outside the async context for proper exception handling
        browser = None
        
        try:
            # Run Playwright-based analysis
            audit_logger.info("Launching Playwright browser...", {
                "progress_percentage": 3,
                "current_activity": "Launching browser"
            })
            async with async_playwright() as p:
                # Prefer proxies from workspace phase3/proxies.txt if available
                def _load_random_proxy_from_file() -> Optional[dict]:
                    try:
                        lines = load_proxies()
                        if not lines:
                            return None
                        host, port, user, pwd = random.choice(lines).split(":", 3)
                        return {"server": f"http://{host}:{port}", "username": user, "password": pwd}
                    except Exception:
                        return None

                # Only load proxy if proxy rotation is enabled
                proxy_config = None
                if enable_proxy_rotation:
                    proxy_config = _load_random_proxy_from_file() or get_random_proxy()
                    if proxy_config:
                        audit_logger.info(f"Proxy rotation enabled, using proxy: {proxy_config.get('server', 'unknown')}")
                    else:
                        audit_logger.warning("Proxy rotation enabled but no proxies available")
                else:
                    audit_logger.info("Proxy rotation disabled, running without proxy")

                # Common chromium args for SSL bypass and relaxed security (phase3 parity)
                chromium_args = [
                    "--ignore-certificate-errors",
                    "--ignore-certificate-errors-spki-list",
                    "--disable-web-security",
                    "--disable-features=IsolateOrigins,site-per-process",
                ]

                # Try to launch browser with proxy; if fails, rotate a few times, then fallback
                if proxy_config:
                    launch_errors: List[str] = []
                    for attempt in range(1, 4):
                        try:
                            redacted = proxy_config.get('server', 'http://proxy')
                            audit_logger.info(f"Attempting to use proxy: {redacted}", {
                                "progress_percentage": 6,
                                "current_activity": f"Configuring proxy (attempt {attempt})"
                            })
                            browser = await p.chromium.launch(
                                headless=True,
                                proxy=proxy_config,
                                args=chromium_args
                            )
                            audit_logger.info("Browser launched successfully with proxy", {
                                "progress_percentage": 6,
                                "current_activity": "Proxy configured"
                            })
                            break
                        except Exception as proxy_error:
                            launch_errors.append(str(proxy_error))
                            audit_logger.warning(f"Proxy launch failed: {proxy_error}", {
                                "progress_percentage": 6,
                                "current_activity": "Retrying with different proxy"
                            })
                            # Try a different proxy from file
                            proxy_config = _load_random_proxy_from_file()
                            if not proxy_config:
                                break
                    if browser is None:
                        audit_logger.warning("All proxy attempts failed; launching without proxy", {
                            "progress_percentage": 6,
                            "current_activity": "Launching without proxy"
                        })
                        browser = await p.chromium.launch(headless=True, args=chromium_args)

                if browser is None:
                    audit_logger.info("No proxy available, running without proxy", {
                        "progress_percentage": 6,
                        "current_activity": "Launching browser without proxy"
                    })
                    browser = await p.chromium.launch(headless=True, args=chromium_args)
                
                audit_logger.info("Browser launched successfully", {
                    "progress_percentage": 5,
                    "current_activity": "Creating browser context"
                })
                
                # Create context with SSL bypass and stable UA/viewport (phase3 parity)
                context = await browser.new_context(
                    ignore_https_errors=True,
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    viewport={"width": 1920, "height": 1080}
                )
                
                page = await context.new_page()
                audit_logger.info("Browser page created successfully", {
                    "progress_percentage": 7,
                    "current_activity": "Configuring listeners"
                })
                
                # Set up monitoring
                console_logs = []
                network_requests = []
                analytics_events = []
                
                # Capture console logs with error handling
                def capture_console(msg):
                    try:
                        console_logs.append({
                            'type': msg.type,
                            'text': msg.text,
                            'timestamp': asyncio.get_event_loop().time()
                        })
                    except Exception as e:
                        audit_logger.error(f"Error capturing console log: {e}")
                
                page.on("console", capture_console)

                # Try to silently accept common cookie banners (phase3 parity)
                try:
                    cookie_selectors = [
                        'button:has-text("Accept")',
                        'button:has-text("accept")',
                        'button:has-text("Agree")',
                        'button:has-text("I agree")',
                        'button:has-text("Allow")',
                        '[id*="accept"]',
                        '[class*="accept"]',
                        '.cookie-accept',
                        '#cookie-accept'
                    ]
                    for sel in cookie_selectors:
                        try:
                            locator = page.locator(sel).first
                            if await locator.is_visible(timeout=1000):
                                await locator.click()
                                await asyncio.sleep(0.5)
                                break
                        except Exception:
                            continue
                except Exception:
                    pass
                
                # Capture network requests with error handling
                def capture_request(request):
                    try:
                        network_requests.append({
                            'url': request.url,
                            'method': request.method,
                            'headers': dict(request.headers),
                            'timestamp': asyncio.get_event_loop().time(),
                            'post_data': (request.post_data or None)
                        })
                        # Also capture analytics-specific requests
                        self._capture_analytics_request(request, analytics_events)
                    except Exception as e:
                        audit_logger.error(f"Error capturing request: {e}")
                
                page.on("request", capture_request)
                
                # Capture responses with error handling
                def capture_response(response):
                    try:
                        self._capture_analytics_response(response, analytics_events)
                    except Exception as e:
                        audit_logger.error(f"Error capturing response: {e}")
                
                page.on("response", capture_response)
                
                audit_logger.info("Event listeners configured successfully", {
                    "progress_percentage": 9,
                    "current_activity": "Navigating to initial page"
                })

                # Counters for page metrics
                actual_pages_visited = 0
                active_tags_pages = 0
                
                # Preflight: verify proxy can tunnel HTTPS before hitting target (rotate if needed)
                async def _preflight_connectivity() -> None:
                    nonlocal context, page, proxy_config
                    if not proxy_config:
                        return
                    for attempt in range(1, 4):
                        try:
                            audit_logger.info("Preflight: checking proxy connectivity to https://httpbin.org/ip", {
                                "progress_percentage": 8,
                                "current_activity": f"Preflight connectivity (attempt {attempt})"
                            })
                            # Use a light request to validate HTTP CONNECT tunnel via Chromium context
                            await page.goto("https://httpbin.org/ip", wait_until="domcontentloaded", timeout=15000)
                            return
                        except Exception as pre_err:
                            audit_logger.warning(f"Preflight proxy connectivity failed: {pre_err}")
                            # rotate proxy and recreate context
                            new_proxy = _load_random_proxy_from_file() or get_random_proxy()
                            if not new_proxy:
                                break
                            try:
                                await context.close()
                                context = await browser.new_context(proxy=new_proxy, ignore_https_errors=True,
                                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                                    viewport={"width": 1920, "height": 1080}
                                )
                                page = await context.new_page()
                                # Re-attach listeners
                                page.on("console", capture_console)
                                page.on("request", capture_request)
                                page.on("response", capture_response)
                                proxy_config = new_proxy
                                audit_logger.info(f"Preflight: switched proxy to {proxy_config['server']}")
                            except Exception as rotate_err:
                                audit_logger.error(f"Preflight: failed to rotate proxy: {rotate_err}")
                                break
                    # If still failing, try without proxy once
                    try:
                        audit_logger.warning("Preflight: all proxies failed, trying without proxy")
                        await context.close()
                        context = await browser.new_context(ignore_https_errors=True,
                            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                            viewport={"width": 1920, "height": 1080}
                        )
                        page = await context.new_page()
                        # Re-attach listeners
                        page.on("console", capture_console)
                        page.on("request", capture_request)
                        page.on("response", capture_response)
                        proxy_config = None
                        await page.goto("https://httpbin.org/ip", wait_until="domcontentloaded", timeout=15000)
                    except Exception as no_proxy_err:
                        audit_logger.error(f"Preflight: connectivity failed even without proxy: {no_proxy_err}")
                        # Let main navigation retries handle error propagation

                await _preflight_connectivity()

                # Navigate to the URL with proxy retry logic
                audit_logger.info(f"Navigating to {url}", {
                    "progress_percentage": 10,
                    "current_activity": "Loading initial page"
                })
                
                navigation_success = False
                retry_count = 0
                max_retries = 3
                
                while not navigation_success and retry_count < max_retries:
                    try:
                        audit_logger.info(f"About to call page.goto with timeout=60000 (attempt {retry_count + 1})")
                        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                        audit_logger.info(f"page.goto completed successfully, page loaded", {
                            "progress_percentage": 15,
                            "current_activity": "Processing initial page"
                        })
                        
                        # Ensure page loads completely, especially with proxy
                        try:
                            await page.wait_for_load_state('networkidle', timeout=30000)
                            audit_logger.info("Page reached networkidle state", {
                                "progress_percentage": 16,
                                "current_activity": "Waiting for complete page load"
                            })
                        except Exception:
                            audit_logger.warning("Networkidle timeout, continuing with page processing")
                        
                        # Additional wait for dynamic content and scroll depth initialization
                        await page.wait_for_timeout(3000)
                        
                        # Force scroll to trigger any lazy loading
                        await page.evaluate("window.scrollTo(0, 100)")
                        await page.wait_for_timeout(1000)
                        await page.evaluate("window.scrollTo(0, 0)")
                        await page.wait_for_timeout(1000)
                        
                        # Check page height to ensure complete loading
                        page_height = await page.evaluate("Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
                        audit_logger.info(f"Page height after loading: {page_height}px", {
                            "progress_percentage": 17,
                            "current_activity": "Verifying page completeness"
                        })
                        
                        # If page height is suspiciously short (less than 2000px), try without proxy
                        if page_height < 2000 and proxy_config:
                            audit_logger.warning(f"Page height ({page_height}px) seems incomplete with proxy, retrying without proxy", {
                                "progress_percentage": 18,
                                "current_activity": "Retrying without proxy due to short page height"
                            })
                            try:
                                await context.close()
                                context = await browser.new_context()  # No proxy
                                page = await context.new_page()
                                proxy_config = None
                                # Re-setup listeners
                                page.on("console", capture_console)
                                page.on("request", capture_request)
                                page.on("response", capture_response)
                                
                                # Retry navigation without proxy
                                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                                await page.wait_for_load_state('networkidle', timeout=30000)
                                await page.wait_for_timeout(3000)
                                
                                # Force scroll to trigger any lazy loading
                                await page.evaluate("window.scrollTo(0, 100)")
                                await page.wait_for_timeout(1000)
                                await page.evaluate("window.scrollTo(0, 0)")
                                await page.wait_for_timeout(1000)
                                
                                new_page_height = await page.evaluate("Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
                                audit_logger.info(f"Page height without proxy: {new_page_height}px", {
                                    "progress_percentage": 19,
                                    "current_activity": "Verifying page completeness without proxy"
                                })
                                
                            except Exception as proxy_retry_error:
                                audit_logger.error(f"Failed to retry without proxy: {proxy_retry_error}")
                        
                        navigation_success = True
                        actual_pages_visited += 1
                        
                    except Exception as e:
                        retry_count += 1
                        audit_logger.warning(f"Navigation attempt {retry_count} failed: {e}", {
                            "progress_percentage": 12,
                            "current_activity": f"Retrying navigation (attempt {retry_count})"
                        })
                        
                        if retry_count < max_retries:
                            # Try with a different proxy, or fallback to no proxy
                            new_proxy = get_random_proxy()
                            if new_proxy and new_proxy != proxy_config:
                                try:
                                    await context.close()
                                    context = await browser.new_context(proxy=new_proxy)
                                    page = await context.new_page()
                                    proxy_config = new_proxy
                                    audit_logger.info(f"Switched to new proxy: {proxy_config['server']}", {
                                        "progress_percentage": 13,
                                        "current_activity": "Switching proxy"
                                    })
                                    # Re-setup listeners
                                    page.on("console", capture_console)
                                    page.on("request", capture_request)
                                    page.on("response", capture_response)
                                except Exception as proxy_e:
                                    audit_logger.error(f"Failed to switch proxy: {proxy_e}")
                            else:
                                # No different proxy available, try without proxy as last resort
                                if proxy_config:  # Only if we were using proxy
                                    try:
                                        audit_logger.warning("No different proxy available, trying without proxy as last resort")
                                        await context.close()
                                        context = await browser.new_context()  # No proxy
                                        page = await context.new_page()
                                        proxy_config = None
                                        # Re-setup listeners
                                        page.on("console", capture_console)
                                        page.on("request", capture_request)
                                        page.on("response", capture_response)
                                        audit_logger.info("Switched to no proxy mode", {
                                            "progress_percentage": 13,
                                            "current_activity": "Switching to no proxy"
                                        })
                                    except Exception as no_proxy_e:
                                        audit_logger.error(f"Failed to switch to no proxy: {no_proxy_e}")
                            
                            # Wait before retry
                            await asyncio.sleep(2)
                        else:
                            audit_logger.error(f"Failed to load page after {max_retries} attempts: {e}", {
                                "progress_percentage": 15,
                                "current_activity": "Page load failed"
                            })
                            raise

                # Try to auto-accept common consent banners to allow analytics to fire
                try:
                    await page.evaluate("""
                        () => {
                            const texts = ['accept','agree','allow','consent','got it','ok','got it!'];
                            const nodes = Array.from(document.querySelectorAll('button, a, input[type="button"], input[type="submit"]'));
                            for (const el of nodes) {
                              const t = (el.innerText || el.value || '').toLowerCase().trim();
                              if (t && texts.some(x => t.includes(x))) { el.click(); }
                            }
                        }
                    """)
                except Exception:
                    pass

                # Allow analytics libs to initialize and fire; trigger minor interaction
                await page.wait_for_load_state('networkidle')
                await page.wait_for_timeout(1500)
                try:
                    await page.mouse.wheel(0, 400)
                except Exception:
                    pass
                await page.wait_for_timeout(1500)
                
                # Get page content for comprehensive validation
                page_content = await self._safe_get_page_content(page, audit_logger)
                
                # Run comprehensive category validation
                audit_logger.info("Running comprehensive category validation...", {
                    "progress_percentage": 20,
                    "current_activity": "Validating categories"
                })
                validation_results = await self.category_validator.validate_all_categories(
                    page, page_content, console_logs, network_requests, analytics_events
                )
                audit_logger.info(f"Category validation completed. Total issues found: {len((validation_results or {}).get('all_issues', []))}", {
                    "progress_percentage": 30,
                    "current_activity": "Running core audit logics"
                })
                
                # Run comprehensive analytics audit logics
                audit_logger.info("Running comprehensive analytics audit logics...", {
                    "progress_percentage": 32,
                    "current_activity": "Analyzing all audit categories"
                })
                scenario_results = await self._run_core_audit_logics(page, console_logs, network_requests, analytics_events, audit_logger)
                audit_logger.info(f"Audit logics completed. Scenario results count: {len(scenario_results)}", {
                    "progress_percentage": 75,
                    "current_activity": "Crawling additional pages"
                })
                
                # Assign scenario results to audit_results
                audit_results['scenario_results'] = scenario_results

                # Determine if analytics tags detected on this page for active_tags_pages
                try:
                    any_analytics = any([
                        '/b/ss/' in (e.get('url','')) for e in analytics_events
                    ]) or any([
                        r.get('scenario_id','').startswith('default_analytics_code') and r.get('status') == 'PASS'
                        for r in scenario_results
                    ])
                    if any_analytics:
                        active_tags_pages += 1
                except Exception:
                    pass

                # --- Multi-page audit execution ---
                # Run core audit logics on all crawled pages for comprehensive analysis
                all_page_results = []  # Store results from all pages
                pages_to_audit = [url]  # Start with the main URL
                
                try:
                    if pages_to_scan > 1:
                        # Extract candidate links from the first page
                        base_hostname = urlparse(url).hostname or ''
                        links: List[str] = await page.evaluate("""
                            () => Array.from(document.querySelectorAll('a[href]'))
                                .map(a => a.getAttribute('href'))
                                .filter(href => !!href)
                        """)
                        normalized: List[str] = []
                        seen = set()
                        for href in links:
                            try:
                                # Skip anchors, mailto, javascript
                                if href.startswith('#') or href.startswith('mailto:') or href.startswith('javascript:'):
                                    continue
                                # Build absolute URL
                                abs_url = href
                                if not href.startswith(('http://','https://')):
                                    abs_url = urlparse(url)._replace(path=href if href.startswith('/') else '/' + href).geturl()
                                host = urlparse(abs_url).hostname or ''
                                if host != base_hostname:
                                    continue
                                # Deduplicate without fragments
                                abs_url = abs_url.split('#')[0]
                                if abs_url not in seen:
                                    seen.add(abs_url)
                                    normalized.append(abs_url)
                            except Exception:
                                continue
                        # Limit to remaining budget
                        budget = max(0, pages_to_scan - 1)  # -1 because we already have the main URL
                        crawl_list = normalized[:budget]
                        pages_to_audit.extend(crawl_list)
                    
                    # Run audit on each page
                    for page_idx, page_url in enumerate(pages_to_audit):
                        try:
                            # Navigate to the page if it's not the current one
                            if page_url != url:
                                start_ts = asyncio.get_event_loop().time()
                                # Estimate crawl progress between 75 and 90%
                                try:
                                    frac = (page_idx + 1) / max(1, len(pages_to_audit))
                                    crawl_progress = min(90, max(76, int(75 + frac * 15)))
                                except Exception:
                                    crawl_progress = 80
                                audit_logger.info(f"Auditing page {page_idx + 1}/{len(pages_to_audit)}: {page_url}", {
                                    "progress_percentage": crawl_progress,
                                    "current_activity": f"Auditing pages ({page_idx + 1}/{len(pages_to_audit)})"
                                })
                                
                                # Navigate with proxy retry logic
                                page_navigation_success = False
                                page_retry_count = 0
                                max_page_retries = 2
                                
                                while not page_navigation_success and page_retry_count < max_page_retries:
                                    try:
                                        await page.goto(page_url, wait_until="domcontentloaded", timeout=30000)
                                        page_navigation_success = True
                                        actual_pages_visited += 1
                                        
                                    except Exception as page_e:
                                        page_retry_count += 1
                                        audit_logger.warning(f"Page navigation attempt {page_retry_count} failed for {page_url}: {page_e}")
                                        
                                        if page_retry_count < max_page_retries:
                                            # Try with a different proxy
                                            new_proxy = get_random_proxy()
                                            if new_proxy and new_proxy != proxy_config:
                                                try:
                                                    await context.close()
                                                    context = await browser.new_context(proxy=new_proxy)
                                                    page = await context.new_page()
                                                    proxy_config = new_proxy
                                                    audit_logger.info(f"Switched to new proxy for page audit: {proxy_config['server']}")
                                                    # Re-setup listeners
                                                    page.on("console", capture_console)
                                                    page.on("request", capture_request)
                                                    page.on("response", capture_response)
                                                except Exception as proxy_e:
                                                    audit_logger.error(f"Failed to switch proxy for page audit: {proxy_e}")
                                            
                                            await asyncio.sleep(1)
                                        else:
                                            audit_logger.error(f"Failed to load page {page_url} after {max_page_retries} attempts")
                                            break
                                
                                await page.wait_for_load_state('networkidle')
                                await page.wait_for_timeout(1000)
                                
                                # Determine analytics on this page using timestamp threshold
                                any_page_analytics = any([
                                    ('/b/ss/' in (e.get('url',''))) and (e.get('timestamp', 0) >= start_ts)
                                    for e in analytics_events
                                ])
                                if any_page_analytics:
                                    active_tags_pages += 1
                            else:
                                # For the main URL, we already have analytics events
                                actual_pages_visited += 1
                                if analytics_events:
                                    active_tags_pages += 1
                            
                            # Run core audit logics on this page
                            audit_logger.info(f"Running core audit logics on: {page_url}")
                            page_results = await self._run_core_audit_logics(
                                page, console_logs, network_requests, analytics_events, audit_logger, page_url
                            )
                            
                            # Add page context to each result
                            for result in page_results:
                                result['page_url'] = page_url
                                result['page_index'] = page_idx
                            
                            all_page_results.extend(page_results)
                            
                        except Exception as ce:
                            audit_logger.warning(f"Audit failed for page {page_url}: {ce}")
                            continue
                    
                    # Use aggregated results from all pages
                    scenario_results = all_page_results
                    
                except Exception as crawl_e:
                    audit_logger.warning(f"Multi-page audit error: {crawl_e}")
                    # Fallback to single page audit
                    scenario_results = await self._run_core_audit_logics(
                        page, console_logs, network_requests, analytics_events, audit_logger, url
                    )
                
                # Calculate overall results
                audit_logger.info("Calculating overall results...", {
                    "progress_percentage": 92,
                    "current_activity": "Aggregating results"
                })
                calculated_results = self._calculate_audit_results(scenario_results, validation_results)
                audit_logger.info(f"Calculated results: status={calculated_results.get('overall_status')}, health_score={calculated_results.get('health_score')}")

                # Merge evidence_summary without losing preset values (e.g., total_pages_scanned, audit_depth)
                preserved_evidence = audit_results.get('evidence_summary', {}) or {}
                # Inject actual counts tracked during this run
                preserved_evidence['total_pages_scanned'] = actual_pages_visited
                preserved_evidence['active_tags_pages'] = active_tags_pages
                merged_evidence = {**calculated_results.get('evidence_summary', {}), **preserved_evidence}
                calculated_results['evidence_summary'] = merged_evidence
                
                # Merge calculated results into main audit_results (including health_score)
                audit_results.update(calculated_results)
                
                # Add comprehensive validation results to audit data
                calculated_results['category_validation'] = validation_results
                calculated_results['all_issues'] = (validation_results or {}).get('all_issues', [])
                calculated_results['validation_summary'] = (validation_results or {}).get('summary', {})
                
                # Update final audit results
                audit_results.update(calculated_results)
                
                # Debug logging
                logger.info(f"Final audit_results keys: {list(audit_results.keys())}")
                logger.info(f"Scenario results count in audit_results: {len(audit_results.get('scenario_results', []))}")
                logger.info(f"Total scenarios: {audit_results.get('total_scenarios', 0)}")
                logger.info(f"Health score: {audit_results.get('health_score', 0)}")
                
                # Close browser before exiting the async context
                await browser.close()
                audit_logger.info("Browser closed successfully", {
                    "progress_percentage": 98,
                    "current_activity": "Finalizing"
                })
                
        except Exception as e:
            audit_logger.error(f"Error during advanced audit: {e}")
            audit_results['overall_status'] = 'FAIL'
            audit_results['error'] = str(e)
            # Try to close browser even if there was an error
            try:
                await browser.close()
                audit_logger.info("Browser closed after error", {
                    "progress_percentage": 98,
                    "current_activity": "Finalizing after error"
                })
            except Exception as close_error:
                audit_logger.warning(f"Error closing browser after exception: {close_error}")
        
        try:
            audit_logger.info("Audit run completed", {
                "progress_percentage": 100,
                "current_activity": "Completed"
            })
        except Exception:
            pass
        
        return audit_results
    
    async def _run_core_audit_logics(self, page: Page, console_logs: List[Dict], 
                                   network_requests: List[Dict], analytics_events: List[Dict], 
                                   audit_logger: AuditLogger, page_url: str = None) -> List[Dict[str, Any]]:
        """Run all 10 core analytics audit logics with real-time progress updates"""
        
        scenario_results = []
        core_logics = [
            ("default_analytics_code", "Default Analytics Code Presence Detection", 
             lambda: self._check_default_analytics_code(page, console_logs, network_requests, audit_logger)),
            ("implementation_type", "Implementation Type Detection", 
             lambda: self._detect_implementation_type(page, console_logs, network_requests, audit_logger)),
            ("page_name_reporting", "PageName Reporting Validation", 
             lambda: self._check_page_name_reporting(page, analytics_events, audit_logger)),
            ("spa_detection", "SPA Implementation Detection", 
             lambda: self._detect_spa_implementation(page, console_logs, analytics_events, audit_logger)),
            ("server_side_detection", "Server-side Implementation Detection", 
             lambda: self._detect_server_side_implementation(page, console_logs, network_requests, audit_logger)),
            ("error_page_tagging", "Error Page Tagging", 
             lambda: self._check_error_page_tagging(page, analytics_events, audit_logger)),
            ("multiple_report_suites", "Multiple Report Suites", 
             lambda: self._check_multiple_report_suites(page, analytics_events, audit_logger)),
            ("custom_link_events", "Custom Link Events", 
             lambda: self._check_custom_link_events(page, analytics_events, audit_logger)),
            ("form_analytics", "Form Analytics", 
             lambda: self._check_form_analytics(page, analytics_events, audit_logger)),
            # Additional core logics from Logics.csv
            ("button_click_tracking", "Button Click Tracking", 
             lambda: self._check_button_click_tracking(page, analytics_events, audit_logger)),
            ("scroll_depth_tracking", "Scroll Depth Tracking", 
             lambda: self._check_scroll_depth_tracking(page, analytics_events, audit_logger)),
            ("file_downloads", "File Download Tracking", 
             lambda: self._check_file_downloads(page, analytics_events, audit_logger)),
            ("exit_link_tracking", "Exit Link Navigation", 
             lambda: self._check_exit_link_tracking(page, analytics_events, audit_logger)),
            # Critical additional detections from Logics.csv
            ("duplicate_analytics_libraries", "Duplicate Analytics Libraries Detection", 
             lambda: self._check_duplicate_analytics_libraries(page, console_logs, network_requests, audit_logger)),
            ("multiple_server_calls", "Multiple Server Calls Detection", 
             lambda: self._check_multiple_server_calls(page, analytics_events, audit_logger)),
            ("link_tracking", "Link Tracking (Internal/Custom/Download)", 
             lambda: self._check_link_tracking(page, analytics_events, audit_logger))
        ]
        
        for i, (logic_id, logic_name, logic_func) in enumerate(core_logics, 1):
            # Update real-time progress
            progress_percentage = int((i / len(core_logics)) * 100)
            audit_logger.info(f"Running Logic {i}: {logic_name}", {
                "progress_percentage": progress_percentage,
                "current_scenario": i,
                "total_scenarios": len(core_logics),
                "current_activity": f"Analyzing {logic_name.lower()}"
            })
            
            try:
                # Run the logic
                result = await logic_func()
                scenario_result = self._format_scenario_result(logic_id, logic_name, result, page_url or audit_logger.current_url)
                scenario_results.append(scenario_result)
                
                # Log scenario completion with real-time data
                audit_logger.scenario_complete(
                    scenario_id=logic_id,
                    status=result.get('status', 'UNKNOWN'),
                    evidence=result.get('evidence', [])
                )
                
                # Update real-time status
                audit_logger.info(f"Completed Logic {i}: {logic_name} - Status: {result.get('status', 'UNKNOWN')}", {
                    "scenario_id": logic_id,
                    "scenario_status": result.get('status', 'UNKNOWN'),
                    "evidence_count": len(result.get('evidence', [])),
                    "progress_percentage": progress_percentage
                })
                
            except Exception as e:
                audit_logger.error(f"Error in Logic {i}: {logic_name} - {str(e)}")
                # Add error result
                error_result = {
                    'scenario_id': logic_id,
                    'scenario_title': logic_name,
                    'status': 'ERROR',
                    'evidence': [f"Error during analysis: {str(e)}"],
                    'details': f"Error during {logic_name.lower()}",
                    'recommendation': 'Manual review required due to analysis error'
                }
                scenario_results.append(error_result)
        
        audit_logger.info("All 10 core analytics audit logics completed", {
            "total_scenarios": len(scenario_results),
            "progress_percentage": 100,
            "current_activity": "Generating final audit report"
        })
        
        return scenario_results
    
    def _capture_analytics_response(self, response: Response, analytics_events: List[Dict]):
        """
        Enhanced response capture with status code tracking.
        Updated to include 404 detection from page404.py.
        """
        url = response.url.lower()
        
        # Check for analytics endpoints
        analytics_endpoints = ['/b/ss/', 'omtrdc.net', '2o7.net', 'sc.omtrdc.net',
                             'metrics.', 'smetrics.', 'google-analytics.com', 
                             'googletagmanager.com', 'adobedtm.com', 'adobe.com', 
                             'edge.adobedc.net']
        
        if any(endpoint in url for endpoint in analytics_endpoints):
            analytics_events.append({
                'type': 'network_response',
                'url': response.url,
                'status': response.status,  # Capture status code for 404 detection
                'timestamp': asyncio.get_event_loop().time()
            })
        
        # Also track any 404 responses (not just analytics)
        if response.status == 404:
            analytics_events.append({
                'type': 'network_response',
                'url': response.url,
                'status': 404,
                'resource_type': response.request.resource_type,
                'timestamp': asyncio.get_event_loop().time()
            })

    def _capture_analytics_request(self, request, analytics_events: List[Dict]):
        """Capture analytics-related network requests, including POST payloads with enhanced form event detection."""
        try:
            url_lc = request.url.lower()
            analytics_endpoints = ['/b/ss/', 'omtrdc.net', '2o7.net', 'sc.omtrdc.net',
                                   'metrics.', 'smetrics.', 'google-analytics.com', 'googletagmanager.com',
                                   'adobedtm.com', 'adobe.com', 'edge.adobedc.net']
            if any(ep in url_lc for ep in analytics_endpoints):
                entry = {
                    'type': 'network_request',
                    'url': request.url,
                    'method': request.method,
                    'timestamp': asyncio.get_event_loop().time(),
                    'headers': dict(request.headers)
                }
                
                # Parse payload for enhanced form event detection
                payload = {}
                try:
                    body = request.post_data
                    if body:
                        entry['post_data_raw'] = body[:2000]
                        from urllib.parse import parse_qs
                        parsed = parse_qs(body)
                        payload = {k: (v[0] if isinstance(v, list) and v else v) for k, v in parsed.items()}
                        entry['post_data'] = payload
                except Exception:
                    pass
                
                # Enhanced form event detection using FormValidationService
                if payload:
                    payload_text = json.dumps(payload)
                    event_type = self.form_validator._classify_event(payload_text)
                    
                    # Check for form-related events
                    if event_type in ['formStart', 'formSubmit', 'fieldError']:
                        entry['type'] = 'form_event'
                        entry['subtype'] = event_type
                        entry['form_payload'] = payload
                    
                    # Check for form-related events in events parameter
                    events_param = payload.get('events', '')
                    if any(form_event in events_param.lower() for form_event in ['formstart', 'formsubmit', 'fielderror', 'formcomplete', 'formdrop']):
                        entry['type'] = 'form_event'
                        entry['subtype'] = self._extract_form_event_type(events_param)
                        entry['form_payload'] = payload
                    
                    # Check for form-related eVars or props
                    form_data = {}
                    for key, value in payload.items():
                        if 'form' in key.lower() and value:
                            form_data[key] = value
                    
                    if form_data:
                        entry['form_data'] = form_data
                
                analytics_events.append(entry)
        except Exception as e:
            self.logger.error(f"Error capturing analytics request: {e}")
    
    def _extract_form_event_type(self, events_param: str) -> str:
        """Extract form event type from events parameter"""
        events_lower = events_param.lower()
        if 'formstart' in events_lower or 'form_start' in events_lower:
            return 'formStart'
        elif 'formsubmit' in events_lower or 'form_submit' in events_lower:
            return 'formSubmit'
        elif 'fielderror' in events_lower or 'field_error' in events_lower:
            return 'fieldError'
        elif 'formcomplete' in events_lower or 'form_complete' in events_lower:
            return 'formComplete'
        elif 'formdrop' in events_lower or 'form_drop' in events_lower:
            return 'formDrop'
        else:
            return 'unknown'
    
    async def _safe_get_page_content(self, page: Page, audit_logger: AuditLogger) -> str:
        """Safely retrieve page content with proper wait conditions and error handling"""
        try:
            # Wait for page to be stable before retrieving content
            await page.wait_for_load_state('domcontentloaded', timeout=10000)
            await page.wait_for_timeout(2000)  # Additional wait for dynamic content
            return await page.content()
        except Exception as content_error:
            # If page is still navigating, try again with longer wait
            audit_logger.warning(f"Page content retrieval failed, retrying: {content_error}")
            await page.wait_for_timeout(5000)
            try:
                return await page.content()
            except Exception as retry_error:
                audit_logger.error(f"Failed to retrieve page content after retry: {retry_error}")
                # Fallback: return empty string
                return ""

    def _truncate_for_database(self, text: str, max_length: int = 1000) -> str:
        """
        Truncate text to fit database column limits while preserving important information.
        """
        if not text or len(text) <= max_length:
            return text
        
        # Try to truncate at a sentence boundary
        truncated = text[:max_length-50]  # Leave room for truncation indicator
        
        # Find the last sentence ending
        last_period = truncated.rfind('.')
        last_semicolon = truncated.rfind(';')
        last_newline = truncated.rfind('\n')
        
        # Use the latest sentence boundary
        boundary = max(last_period, last_semicolon, last_newline)
        
        if boundary > max_length * 0.7:  # Only use boundary if it's not too early
            truncated = truncated[:boundary + 1]
        
        return truncated + f"\n... [TRUNCATED - Original length: {len(text)} chars]"

    def _format_scenario_result(self, scenario_id: str, title: str, result: Dict[str, Any], page_url: str = None) -> Dict[str, Any]:
        """Format scenario result for database storage"""
        evidence = result.get('evidence', [])
        
        # Add page URL context to evidence if provided
        if page_url and evidence:
            evidence_with_context = []
            for item in evidence:
                if isinstance(item, str):
                    evidence_with_context.append(f"[{page_url}] {item}")
                else:
                    evidence_with_context.append(item)
            evidence = evidence_with_context
        
        # Truncate fields to fit database constraints
        details = self._truncate_for_database(result.get('details', ''), 1000)
        recommendation = self._truncate_for_database(result.get('recommendation', ''), 1000)
        
        # Truncate evidence items if they're too long
        truncated_evidence = []
        for item in evidence:
            if isinstance(item, str) and len(item) > 2000:  # JSON field limit
                truncated_evidence.append(self._truncate_for_database(item, 2000))
            else:
                truncated_evidence.append(item)
        
        formatted = {
            'scenario_id': scenario_id,
            'scenario_title': title,
            'status': result.get('status', 'UNKNOWN'),
            'evidence': truncated_evidence,
            'details': details,
            'recommendation': recommendation,
            'page_url': page_url
        }
            
        return formatted
    
    # ===== CORE AUDIT LOGIC IMPLEMENTATIONS =====
    
    async def _check_default_analytics_code(self, page: Page, console_logs: List[Dict], 
                                          network_requests: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Logic 1: Check for default analytics code presence in all pages."""
        
        results = {
            'appmeasurement_direct': {'detected': False, 'evidence': [], 'confidence': 'low'},
            'adobe_launch': {'detected': False, 'evidence': [], 'confidence': 'low'},
            'legacy_dtm': {'detected': False, 'evidence': [], 'confidence': 'low'},
            'overall_presence': False,
            'status': 'FAIL',
            'evidence': [],
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Check page source for AppMeasurement.js
            page_content = await self._safe_get_page_content(page, audit_logger)
            
            # 1. Direct AppMeasurement.js embedded
            appmeasurement_matches = re.findall(r'AppMeasurement\.min\.js', page_content, re.IGNORECASE)
            if appmeasurement_matches:
                results['appmeasurement_direct']['detected'] = True
                results['appmeasurement_direct']['confidence'] = 'high'
                results['appmeasurement_direct']['evidence'].append('AppMeasurement.min.js script reference found in page source')
                results['evidence'].append('AppMeasurement.min.js script reference found')
            
            # Check for s.account, s.trackingServer configuration
            config_matches = re.findall(r's\.(account|trackingServer)\s*=\s*["\']([^"\']+)["\']', page_content, re.IGNORECASE)
            if config_matches:
                results['appmeasurement_direct']['detected'] = True
                results['appmeasurement_direct']['confidence'] = 'high'
                results['appmeasurement_direct']['evidence'].append('AppMeasurement configuration found (s.account, s.trackingServer)')
                results['evidence'].append('AppMeasurement configuration found')
            
            # Check for b/ss/ requests
            bss_requests = [req for req in network_requests if '/b/ss/' in req.get('url', '')]
            if bss_requests:
                results['appmeasurement_direct']['detected'] = True
                results['appmeasurement_direct']['confidence'] = 'high'
                results['appmeasurement_direct']['evidence'].append(f'Found {len(bss_requests)} b/ss/ requests')
                results['evidence'].append(f'Found {len(bss_requests)} b/ss/ requests')
                
                # Enhanced: Check POST data for analytics configuration
                for req in bss_requests:
                    post_data = req.get('post_data') or {}
                    if post_data:
                        # Check for RSID/Account in POST data
                        rsid = post_data.get('rsid') or post_data.get('account') or post_data.get('s_account')
                        if rsid:
                            results['appmeasurement_direct']['detected'] = True
                            results['appmeasurement_direct']['confidence'] = 'high'
                            results['appmeasurement_direct']['evidence'].append(f'RSID/Account found in POST data: {rsid}')
                            results['evidence'].append(f'RSID/Account in POST payload: {rsid}')
                        
                        # Check for tracking server in POST data
                        tracking_server = post_data.get('trackingServer') or post_data.get('s_trackingServer') or post_data.get('server')
                        if tracking_server:
                            results['appmeasurement_direct']['detected'] = True
                            results['appmeasurement_direct']['confidence'] = 'high'
                            results['appmeasurement_direct']['evidence'].append(f'Tracking server found in POST data: {tracking_server}')
                            results['evidence'].append(f'Tracking server in POST payload: {tracking_server}')
                        
                        # Check for pageName in POST data
                        page_name = post_data.get('pageName') or post_data.get('gn') or post_data.get('pagename')
                        if page_name:
                            results['appmeasurement_direct']['detected'] = True
                            results['appmeasurement_direct']['confidence'] = 'high'
                            results['appmeasurement_direct']['evidence'].append(f'PageName found in POST data: {page_name}')
                            results['evidence'].append(f'PageName in POST payload: {page_name}')
                        
                        # Check for events parameter in POST data
                        events = post_data.get('events') or post_data.get('event')
                        if events:
                            results['appmeasurement_direct']['detected'] = True
                            results['appmeasurement_direct']['confidence'] = 'high'
                            results['appmeasurement_direct']['evidence'].append(f'Events parameter found in POST data: {events}')
                            results['evidence'].append(f'Events in POST payload: {events}')
            
            # 2. Adobe Launch container
            launch_matches = re.findall(r'launch-[^"\'>\s]*\.min\.js', page_content, re.IGNORECASE)
            if launch_matches:
                results['adobe_launch']['detected'] = True
                results['adobe_launch']['confidence'] = 'high'
                results['adobe_launch']['evidence'].append('Adobe Launch container script found')
                results['evidence'].append('Adobe Launch container script found')
            
            # Check for Launch container URLs
            launch_requests = [req for req in network_requests 
                              if 'assets.adobedtm.com' in req.get('url', '') or 'assets.adobe.com' in req.get('url', '')]
            if launch_requests:
                results['adobe_launch']['detected'] = True
                results['adobe_launch']['confidence'] = 'high'
                results['adobe_launch']['evidence'].append(f'Found {len(launch_requests)} Launch container requests')
                results['evidence'].append(f'Found {len(launch_requests)} Launch container requests')
                
                # Enhanced: Check POST data for Launch configuration
                for req in launch_requests:
                    post_data = req.get('post_data') or {}
                    if post_data:
                        # Check for Launch-specific parameters
                        launch_id = post_data.get('launchId') or post_data.get('launch_id') or post_data.get('containerId')
                        if launch_id:
                            results['adobe_launch']['detected'] = True
                            results['adobe_launch']['confidence'] = 'high'
                            results['adobe_launch']['evidence'].append(f'Launch ID found in POST data: {launch_id}')
                            results['evidence'].append(f'Launch ID in POST payload: {launch_id}')
                        
                        # Check for Adobe Data Layer references
                        adobe_data_layer = post_data.get('adobeDataLayer') or post_data.get('dataLayer')
                        if adobe_data_layer:
                            results['adobe_launch']['detected'] = True
                            results['adobe_launch']['confidence'] = 'high'
                            results['adobe_launch']['evidence'].append(f'Adobe Data Layer found in POST data: {adobe_data_layer}')
                            results['evidence'].append(f'Adobe Data Layer in POST payload: {adobe_data_layer}')
            
            # Check for _satellite object
            satellite_present = await page.evaluate("() => typeof window._satellite !== 'undefined'")
            if satellite_present:
                results['adobe_launch']['detected'] = True
                results['adobe_launch']['confidence'] = 'high'
                results['adobe_launch']['evidence'].append('_satellite object present in window')
                results['evidence'].append('_satellite object present in window')
            
            # 3. Legacy DTM
            dtm_matches = re.findall(r'satelliteLib-[^"\'>\s]*\.js', page_content, re.IGNORECASE)
            if dtm_matches:
                results['legacy_dtm']['detected'] = True
                results['legacy_dtm']['confidence'] = 'high'
                results['legacy_dtm']['evidence'].append('Legacy DTM satelliteLib script found (should migrate to Launch)')
                results['evidence'].append('Legacy DTM satelliteLib script found')
            
            # Overall presence
            results['overall_presence'] = any([
                results['appmeasurement_direct']['detected'],
                results['adobe_launch']['detected'],
                results['legacy_dtm']['detected']
            ])
            
            # Set status and recommendations
            if results['overall_presence']:
                results['status'] = 'PASS'
                results['details'] = 'Analytics tracking code is properly implemented'
                results['recommendation'] = 'Continue monitoring for consistency'
            else:
                results['status'] = 'FAIL'
                results['details'] = 'Analytics tracking code is missing or not functioning'
                results['recommendation'] = 'Implement proper analytics tracking code'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Manual review required'
        
        return results
    
    async def _detect_implementation_type(self, page: Page, console_logs: List[Dict], 
                                        network_requests: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Logic 2: Detect the specific implementation type."""
        
        implementation_type = {
            'type': 'unknown',
            'confidence': 'low',
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Check for server-side SDK (Edge Network/Web SDK)
            page_content = await self._safe_get_page_content(page, audit_logger)
            
            if re.search(r'alloy\.js', page_content, re.IGNORECASE):
                implementation_type['type'] = 'server_side_sdk'
                implementation_type['confidence'] = 'high'
                implementation_type['evidence'].append('alloy.js script found - using Adobe Experience Platform Web SDK')
                implementation_type['status'] = 'PASS'
                implementation_type['details'] = 'Adobe Experience Platform Web SDK implementation detected'
                implementation_type['recommendation'] = 'Modern implementation - continue monitoring'
            
            # Check for Edge Network calls
            edge_requests = [req for req in network_requests if 'edge.adobedc.net' in req.get('url', '')]
            if edge_requests:
                implementation_type['type'] = 'server_side_sdk'
                implementation_type['confidence'] = 'high'
                implementation_type['evidence'].append(f'Found {len(edge_requests)} Edge Network calls')
                implementation_type['status'] = 'PASS'
                implementation_type['details'] = 'Edge Network implementation detected'
                implementation_type['recommendation'] = 'Modern server-side implementation'
            
            # Check for Launch implementation
            elif await page.evaluate("() => typeof window._satellite !== 'undefined'"):
                implementation_type['type'] = 'adobe_launch'
                implementation_type['confidence'] = 'high'
                implementation_type['evidence'].append('Adobe Launch implementation detected')
                implementation_type['status'] = 'PASS'
                implementation_type['details'] = 'Adobe Launch implementation detected'
                implementation_type['recommendation'] = 'Good implementation - continue monitoring'
            
            # Check for direct AppMeasurement
            elif re.search(r'AppMeasurement\.min\.js', page_content, re.IGNORECASE):
                implementation_type['type'] = 'direct_appmeasurement'
                implementation_type['confidence'] = 'high'
                implementation_type['evidence'].append('Direct AppMeasurement.min.js implementation')
                implementation_type['status'] = 'WARN'
                implementation_type['details'] = 'Direct AppMeasurement implementation detected'
                implementation_type['recommendation'] = 'Consider migrating to Adobe Launch for better management'
            
            # Check for legacy DTM
            elif re.search(r'satelliteLib', page_content, re.IGNORECASE):
                implementation_type['type'] = 'legacy_dtm'
                implementation_type['confidence'] = 'high'
                implementation_type['evidence'].append('Legacy DTM implementation detected')
                implementation_type['status'] = 'WARN'
                implementation_type['details'] = 'Legacy DTM implementation detected'
                implementation_type['recommendation'] = 'Migrate to Adobe Launch - DTM is deprecated'
            
            if implementation_type['type'] == 'unknown':
                implementation_type['status'] = 'FAIL'
                implementation_type['details'] = 'Could not identify analytics implementation type'
                implementation_type['recommendation'] = 'Review analytics implementation and ensure proper setup'
                
        except Exception as e:
            implementation_type['status'] = 'UNKNOWN'
            implementation_type['details'] = f'Error during analysis: {str(e)}'
            implementation_type['recommendation'] = 'Manual review required'
        
        return implementation_type
    
    async def _check_page_name_reporting(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Logic 3: Check if each page reports a meaningful pageName."""
        
        results = {
            'page_name_detected': False,
            'page_name_value': None,
            'confidence': 'low',
            'evidence': [],
            'status': 'FAIL',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Check network requests for pageName parameter
            for event in analytics_events:
                if event.get('type') == 'network_response':
                    url = event.get('url', '')
                    if '/b/ss/' in url:
                        # Parse query parameters
                        parsed_url = urlparse(url)
                        query_params = parse_qs(parsed_url.query)
                        
                        # Check for pageName parameters
                        page_name_params = ['gn', 'pageName', 'pagename']
                        for param in page_name_params:
                            if param in query_params:
                                page_name = query_params[param][0] if query_params[param] else ''
                                if page_name:
                                    results['page_name_detected'] = True
                                    results['page_name_value'] = page_name
                                    results['confidence'] = 'high'
                                    results['evidence'].append(f'PageName found in {param} parameter: {page_name}')
                                    break
            
            # Check page source for pageName configuration
            page_content = await self._safe_get_page_content(page, audit_logger)
            page_name_patterns = [
                r'pageName\s*=\s*["\']([^"\']+)["\']',
                r's\.pageName\s*=\s*["\']([^"\']+)["\']',
                r'gn\s*=\s*["\']([^"\']+)["\']'
            ]
            
            for pattern in page_name_patterns:
                matches = re.findall(pattern, page_content, re.IGNORECASE)
                if matches:
                    page_name = matches[0]
                    results['page_name_detected'] = True
                    results['page_name_value'] = page_name
                    results['confidence'] = 'medium'
                    results['evidence'].append(f'PageName configuration found in page source: {page_name}')
                    break
            
            # Set status and recommendations
            if results['page_name_detected']:
                results['status'] = 'PASS'
                results['details'] = f'PageName detected: {results["page_name_value"]}'
                if results['page_name_value'] and len(results['page_name_value']) < 3:
                    results['status'] = 'WARN'
                    results['recommendation'] = 'PageName is too short - use more descriptive page names'
                else:
                    results['recommendation'] = 'PageName reporting is properly configured'
            else:
                results['status'] = 'FAIL'
                results['details'] = 'No pageName detected for analytics reporting'
                results['recommendation'] = 'Ensure pageName is set for analytics reporting'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Manual review required'
        
        return results
    
    
    async def _detect_spa_implementation(self, page: Page, console_logs: List[Dict], 
                                     analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Logic 5: Detect SPA implementation with Launch library."""
        
        results = {
            'is_spa': False,
            'virtual_pageviews_detected': False,
            'route_changes_detected': False,
            'evidence': [],
            'confidence': 'low',
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Check for SPA indicators
            page_content = await self._safe_get_page_content(page, audit_logger)
            
            # Check for common SPA frameworks
            spa_frameworks = ['react', 'vue', 'angular', 'ember', 'backbone']
            for framework in spa_frameworks:
                if framework in page_content.lower():
                    results['is_spa'] = True
                    results['evidence'].append(f'{framework.title()} framework detected')
                    results['confidence'] = 'medium'
            
            # Check for virtual pageview calls
            virtual_pageview_patterns = [r's\.t\(', r's\.tl\(', r'_satellite\.track']
            for pattern in virtual_pageview_patterns:
                if re.search(pattern, page_content, re.IGNORECASE):
                    results['virtual_pageviews_detected'] = True
                    results['evidence'].append(f'Virtual pageview calls detected: {pattern}')
                    results['confidence'] = 'high'
            
            # Check console logs for route changes
            for log in console_logs:
                log_text = log.get('text', '').lower()
                if any(keyword in log_text for keyword in ['route', 'navigation', 'pageview', 'virtual']):
                    results['route_changes_detected'] = True
                    results['evidence'].append(f'Route change detected in console: {log.get("text", "")}')
                    results['confidence'] = 'medium'
            
            # Check for multiple analytics calls (indicating SPA behavior)
            analytics_call_count = len([e for e in analytics_events if '/b/ss/' in e.get('url', '')])
            if analytics_call_count > 1:
                results['virtual_pageviews_detected'] = True
                results['evidence'].append(f'Multiple analytics calls detected ({analytics_call_count}) - likely SPA')
                results['confidence'] = 'high'
            
            # Set status and recommendations
            if results['is_spa'] and results['virtual_pageviews_detected']:
                results['status'] = 'PASS'
                results['details'] = 'SPA implementation with proper virtual pageview tracking detected'
                results['recommendation'] = 'SPA analytics implementation is properly configured'
            elif results['is_spa'] and not results['virtual_pageviews_detected']:
                results['status'] = 'WARN'
                results['details'] = 'SPA detected but virtual pageview tracking may be missing'
                results['recommendation'] = 'Implement virtual pageview tracking for SPA'
            elif not results['is_spa']:
                results['status'] = 'INFO'
                results['details'] = 'Not a SPA - virtual pageview tracking not applicable'
                results['recommendation'] = 'N/A - Not a single page application'
            else:
                results['status'] = 'UNKNOWN'
                results['details'] = 'SPA implementation status unclear'
                results['recommendation'] = 'Review SPA implementation and analytics setup'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Manual review required'
        
        return results
    
    async def _detect_server_side_implementation(self, page: Page, console_logs: List[Dict], 
                                               network_requests: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Logic 6: Detect server-side AppMeasurement (Edge Network or Web SDK)."""
        
        results = {
            'server_side_detected': False,
            'implementation_type': 'unknown',
            'evidence': [],
            'confidence': 'low',
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Check for alloy.js (Web SDK)
            page_content = await self._safe_get_page_content(page, audit_logger)
            alloy_matches = re.findall(r'alloy[^"\'>\s]*\.js', page_content, re.IGNORECASE)
            if alloy_matches:
                results['server_side_detected'] = True
                results['implementation_type'] = 'web_sdk'
                results['evidence'].append('alloy.js script found - Adobe Experience Platform Web SDK')
                results['confidence'] = 'high'
            
            # Check for Edge Network calls
            edge_requests = [req for req in network_requests if 'edge.adobedc.net' in req.get('url', '')]
            if edge_requests:
                results['server_side_detected'] = True
                results['implementation_type'] = 'edge_network'
                results['evidence'].append(f'Edge Network calls detected: {len(edge_requests)} requests')
                results['confidence'] = 'high'
            
            # Check for adobeDataLayer
            adobe_data_layer = await page.evaluate("() => typeof window.adobeDataLayer !== 'undefined'")
            if adobe_data_layer:
                results['server_side_detected'] = True
                results['implementation_type'] = 'web_sdk'
                results['evidence'].append('adobeDataLayer object present - Web SDK implementation')
                results['confidence'] = 'high'
            
            # Set status and recommendations
            if results['server_side_detected']:
                results['status'] = 'PASS'
                results['details'] = f'Server-side implementation detected: {results["implementation_type"]}'
                results['recommendation'] = 'Modern server-side implementation - continue monitoring'
            else:
                results['status'] = 'INFO'
                results['details'] = 'No server-side implementation detected'
                results['recommendation'] = 'Consider implementing server-side analytics for better performance'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Manual review required'
        
        return results
    
    async def _check_error_page_tagging(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """
        Enhanced 404/Error page tagging validation.
        Integrates sophisticated detection from page404.py.
        
        PRD Requirement: "Check for 404 / error page tagging - Must flag if missing"
        """
        results = {
            'is_404_page': False,
            'detection_method': None,
            'error_page_tagging_detected': False,
            'page_type_value': None,
            'adobe_calls_found': 0,
            'api_404_responses': [],
            'evidence': [],
            'status': 'INFO',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Step 1: Check for API 404 responses (from page404.py logic)
            api_404_count = 0
            for event in analytics_events:
                if event.get('type') == 'network_response':
                    status = event.get('status', 200)
                    if status == 404:
                        api_404_count += 1
                        results['api_404_responses'].append({
                            'url': event.get('url', ''),
                            'status': status,
                            'resource_type': event.get('resource_type', 'unknown')
                        })
            
            # CRITICAL FIX: Early return if API 404 responses found (from page404.py logic)
            if api_404_count > 0:
                results['is_404_page'] = True
                results['detection_method'] = 'api_404_response'
                results['evidence'].append(f'{api_404_count} API requests returned 404 status')
                results['status'] = 'FAIL'
                results['details'] = f'404 Landing Page Not Found - {api_404_count} API requests returned 404'
                results['recommendation'] = 'This is a 404 page - verify pageType="errorPage" is set in Adobe Analytics'
                return results
            
            # Step 2: Check page content for 404 indicators (existing logic)
            if not results['is_404_page']:
                page_content = await self._safe_get_page_content(page, audit_logger)
                page_url = page.url.lower()
                
                # Enhanced 404 detection patterns (from page404.py + additional patterns)
                error_indicators = [
                    '404', 'not found', 'page not found', 'error 404',
                    'the page you are looking for', 'page does not exist',
                    'page cannot be found', 'page no longer exists',
                    'broken link', 'dead link', 'page removed',
                    'sorry, the page', 'oops', 'something went wrong',
                    'error occurred', 'page unavailable', 'temporarily unavailable',
                    'maintenance mode', 'under construction', 'coming soon'
                ]
                
                # Check URL patterns (enhanced from page404.py)
                url_error_patterns = ['/404', '/error', '/not-found', '/page-not-found', '/error-404']
                is_404_url = any(pattern in page_url for pattern in url_error_patterns)
                
                # Check page content
                content_lower = page_content.lower()
                is_404_content = any(indicator.lower() in content_lower for indicator in error_indicators)
                
                if is_404_content or is_404_url:
                    results['is_404_page'] = True
                    results['detection_method'] = 'content_analysis' if is_404_content else 'url_pattern'
                    results['evidence'].append(f'404 page detected via {results["detection_method"]}')
            
            # Step 3: If not a 404 page, return early with INFO status
            if not results['is_404_page']:
                results['evidence'].append('Not a 404 page - error page tagging check not applicable')
                results['status'] = 'INFO'
                results['details'] = 'Not a 404/error page - validation not applicable'
                results['recommendation'] = 'N/A - Not an error page'
                return results
            
            # Step 4: Analyze Adobe Analytics tracking for pageType parameter
            adobe_analytics_found = False
            pageType_found = False
            
            for event in analytics_events:
                if event.get('type') in ['network_request', 'network_response']:
                    url = event.get('url', '')
                    if '/b/ss/' in url:
                        adobe_analytics_found = True
                        results['adobe_calls_found'] += 1
                        
                        # Method 1: Check URL query parameters
                        parsed_url = urlparse(url)
                        params = parse_qs(parsed_url.query)
                        
                        if 'pageType' in params:
                            page_type_value = params['pageType'][0]
                            results['page_type_value'] = page_type_value
                            pageType_found = True
                            
                            if page_type_value == 'errorPage':
                                results['error_page_tagging_detected'] = True
                                results['evidence'].append(f"✅ pageType='errorPage' found in query params")
                                break
                            else:
                                results['evidence'].append(f"❌ pageType='{page_type_value}' found (expected 'errorPage')")
                        
                        # Method 2: Check POST data
                        post_data = event.get('post_data', {})
                        if isinstance(post_data, dict) and 'pageType' in post_data:
                            page_type_value = post_data['pageType']
                            results['page_type_value'] = page_type_value
                            pageType_found = True
                            
                            if page_type_value == 'errorPage':
                                results['error_page_tagging_detected'] = True
                                results['evidence'].append(f"✅ pageType='errorPage' found in POST data")
                                break
                            else:
                                results['evidence'].append(f"❌ pageType='{page_type_value}' in POST data (expected 'errorPage')")
            
            # Step 5: Determine final status and recommendations
            if not adobe_analytics_found:
                results['status'] = 'FAIL'
                results['details'] = '404 page detected but no Adobe Analytics tracking found'
                results['recommendation'] = (
                    'CRITICAL: Implement Adobe Analytics on 404 pages with pageType="errorPage". '
                    'This is essential for tracking broken links and user navigation issues.'
                )
            elif results['error_page_tagging_detected']:
                results['status'] = 'PASS'
                results['details'] = f'404 page correctly tagged with pageType="errorPage" ({results["adobe_calls_found"]} Adobe calls)'
                results['recommendation'] = 'Error page tagging is properly configured'
            elif pageType_found and not results['error_page_tagging_detected']:
                results['status'] = 'FAIL'
                results['details'] = f'404 page detected but pageType="{results["page_type_value"]}" (expected "errorPage")'
                results['recommendation'] = (
                    f'INCORRECT TAG: Change pageType from "{results["page_type_value"]}" to "errorPage". '
                    f'Current tagging will not properly classify this as an error page in Adobe Analytics reports.'
                )
            else:
                results['status'] = 'FAIL'
                results['details'] = f'404 page detected but pageType parameter not found in {results["adobe_calls_found"]} Adobe call(s)'
                results['recommendation'] = (
                    'Add pageType="errorPage" to Adobe Analytics tracking on 404 pages. '
                    'This parameter is crucial for identifying error pages in reports and analyzing site health.'
                )
            
            # Add detection method to details
            if results['detection_method']:
                results['details'] += f' (detected via {results["detection_method"]})'
            
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during 404 page validation: {str(e)}'
            results['recommendation'] = 'Manual review required'
        
        return results
    
    async def _check_multiple_report_suites(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """
        Logic 8: Enhanced RSID consistency validation.
        PRD Requirement: "Validate report suite consistency - Only one RSID active per environment"
        """
        results = {
            'report_suites_detected': [],
            'unique_rsids': set(),
            'multiple_report_suites': False,
            'rsid_count': 0,
            'rsid_details': [],
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        try:
            # Track RSID occurrences
            rsid_occurrences: Dict[str, int] = {}

            # Check for /b/ss/ requests and extract RSIDs
            for event in analytics_events:
                if event.get('type') in ['network_request', 'network_response']:
                    url = event.get('url', '')
                    if '/b/ss/' in url:
                        results['evidence'].append(f"Analytics request found: {url[:100]}...")
                        # Extract RSID from URL path: /b/ss/RSID/...
                        url_parts = url.split('/b/ss/')
                        if len(url_parts) > 1:
                            rsid_part = url_parts[1].split('/')[0]
                            if ',' in rsid_part:
                                rsids = [rsid.strip() for rsid in rsid_part.split(',') if rsid.strip()]
                                if rsids:
                                    results['multiple_report_suites'] = True
                                    results['unique_rsids'].update(rsids)
                                    for r in rsids:
                                        rsid_occurrences[r] = rsid_occurrences.get(r, 0) + 1
                                    results['evidence'].append(f"Multiple RSIDs detected: {rsids}")
                                    results['rsid_details'].append({'type': 'multi_suite', 'rsids': rsids, 'url': url[:100]})
                            else:
                                rsid = rsid_part.strip()
                                if rsid:
                                    results['unique_rsids'].add(rsid)
                                    rsid_occurrences[rsid] = rsid_occurrences.get(rsid, 0) + 1
                                    results['evidence'].append(f"Single RSID detected: {rsid}")
                                    results['rsid_details'].append({'type': 'single', 'rsid': rsid, 'url': url[:100]})

            # Also look for s.account in page source
            page_content = await self._safe_get_page_content(page, audit_logger)
            account_matches = re.findall(r's\.account\s*=\s*["\']([^"\']+)["\']', page_content, re.IGNORECASE)
            for account_value in account_matches:
                if ',' in account_value:
                    rsids = [rsid.strip() for rsid in account_value.split(',') if rsid.strip()]
                    if rsids:
                        results['multiple_report_suites'] = True
                        results['unique_rsids'].update(rsids)
                        for r in rsids:
                            rsid_occurrences[r] = rsid_occurrences.get(r, 0) + 1
                        results['evidence'].append(f"Multiple RSIDs in s.account: {rsids}")
                else:
                    val = account_value.strip()
                    if val:
                        if val not in results['unique_rsids']:
                            results['unique_rsids'].add(val)
                        rsid_occurrences[val] = rsid_occurrences.get(val, 0) + 1
                        results['evidence'].append(f"RSID in s.account: {val}")

            # Convert set to list for JSON serialization
            results['report_suites_detected'] = list(results['unique_rsids'])
            results['rsid_count'] = len(results['unique_rsids'])

            # Validate RSID format and naming
            malformed_rsids: List[str] = []
            for rsid in results['unique_rsids']:
                if ' ' in rsid:
                    malformed_rsids.append(rsid)
                    results['evidence'].append(f"Malformed RSID (contains spaces): '{rsid}'")
                if len(rsid) < 3 or len(rsid) > 50:
                    malformed_rsids.append(rsid)
                    results['evidence'].append(f"Malformed RSID (unusual length): '{rsid}' ({len(rsid)} chars)")

            # Detect environment hints in RSID naming
            environment_hints = {
                'dev': ['dev', 'development', 'local'],
                'stage': ['stage', 'staging', 'qa', 'test', 'uat'],
                'prod': ['prod', 'production', 'live']
            }
            detected_environments: List[str] = []
            for rsid in results['unique_rsids']:
                rsid_lower = rsid.lower()
                for env, hints in environment_hints.items():
                    if any(hint in rsid_lower for hint in hints):
                        detected_environments.append(env)
                        results['evidence'].append(f"RSID '{rsid}' suggests {env} environment")
                        break

            # Determine status per PRD
            if results['rsid_count'] == 0:
                results['status'] = 'FAIL'
                results['details'] = 'No report suites detected'
                results['recommendation'] = 'Verify analytics implementation - no RSID found in analytics calls'
            elif results['rsid_count'] == 1:
                rsid = results['report_suites_detected'][0]
                if malformed_rsids:
                    results['status'] = 'WARN'
                    results['details'] = f'Single report suite detected but has formatting issues: {rsid}'
                    results['recommendation'] = 'Fix RSID formatting (remove spaces, check naming convention)'
                else:
                    count = rsid_occurrences.get(rsid, 1)
                    results['status'] = 'PASS'
                    results['details'] = f'Single report suite detected: {rsid} (appears {count} times)'
                    results['recommendation'] = 'RSID configuration is correct for single environment'
            elif results['rsid_count'] > 1 and not results['multiple_report_suites']:
                results['status'] = 'WARN'
                results['details'] = (
                    f"Multiple different RSIDs detected across calls ({results['rsid_count']}): {results['report_suites_detected']}"
                )
                results['recommendation'] = 'Review RSID configuration - inconsistent RSIDs may indicate environment mixing or incorrect setup'
            else:
                results['status'] = 'WARN'
                results['details'] = (
                    f"Multi-suite tagging detected ({results['rsid_count']} RSIDs): {results['report_suites_detected']}"
                )
                results['recommendation'] = 'Verify all RSIDs are correct and necessary. Multi-suite tagging should be intentional for global + specific reporting.'

            # Additional environment mixing hint
            if len(set(detected_environments)) > 1:
                results['status'] = 'WARN'
                results['details'] += f" | Multiple environments detected: {set(detected_environments)}"
                results['recommendation'] += ' Check if dev/stage/prod RSIDs are mixed.'

        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during RSID validation: {str(e)}'
            results['recommendation'] = 'Manual review required'

        return results
    
    async def _check_custom_link_events(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Logic 9: Check for custom link click events (pe='lnk_o')."""
        
        results = {
            'custom_link_events_detected': False,
            'link_events_count': 0,
            'link_labels': [],
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Check for pe='lnk_o' in analytics requests
            for event in analytics_events:
                if event.get('type') == 'network_response':
                    url = event.get('url', '')
                    if '/b/ss/' in url:
                        # Parse URL parameters to look for pe parameter
                        parsed_url = urlparse(url)
                        params = parse_qs(parsed_url.query)
                        
                        # Check for pe parameter
                        if 'pe' in params:
                            pe_value = params['pe'][0]
                            if pe_value == 'lnk_o':
                                results['custom_link_events_detected'] = True
                                results['link_events_count'] += 1
                                
                                # Extract link label if available
                                link_label = params.get('pev2', ['Unknown'])[0]
                                results['link_labels'].append(link_label)
                                
                                results['evidence'].append(f"Custom link event detected: {link_label}")
            
            # Check page source for s.tl() calls
            page_content = await self._safe_get_page_content(page, audit_logger)
            tl_matches = re.findall(r's\.tl\s*\(\s*[^,]+,\s*["\']([^"\']+)["\']', page_content, re.IGNORECASE)
            
            for link_label in tl_matches:
                if link_label not in results['link_labels']:
                    results['link_labels'].append(link_label)
                    results['link_events_count'] += 1
                    results['evidence'].append(f"s.tl() call found: {link_label}")
            
            # Set status and recommendations
            if results['link_events_count'] == 0:
                results['status'] = 'WARN'
                results['details'] = 'No custom link events detected'
                results['recommendation'] = 'Consider implementing s.tl() for non-navigation link tracking'
            else:
                results['status'] = 'PASS'
                results['details'] = f'Custom link events detected ({results["link_events_count"]}): {results["link_labels"]}'
                results['recommendation'] = 'Verify all link labels are descriptive and meaningful'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Manual review required'
        
        return results
    
    async def _check_form_analytics(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Logic 10: Comprehensive form analytics check using 20-point validation suite."""
        
        try:
            audit_logger.info("Starting comprehensive form analytics validation")
            
            # Use the enhanced form validation service
            validation_result = await self.form_validator.run_comprehensive_form_validation(page, analytics_events)
            
            # Format result for audit engine
            results = {
                'scenario_id': 'form_analytics',
                'scenario_title': 'Form Analytics Comprehensive Validation',
                'status': validation_result.get('status', 'UNKNOWN'),
                'evidence': [
                    f"Forms detected: {validation_result.get('forms_detected', 0)}",
                    f"Scenarios tested: {validation_result.get('scenarios_tested', 0)}",
                    f"Scenarios passed: {validation_result.get('scenarios_passed', 0)}",
                    f"Scenarios failed: {validation_result.get('scenarios_failed', 0)}"
                ],
                'details': validation_result.get('message', ''),
                'recommendation': DatabaseFormatter.format_recommendations(
                    self.form_validator._generate_form_recommendations(
                        validation_result.get('validation_results', [])
                    )
                ),
                'validation_results': validation_result.get('validation_results', []),
                'forms': validation_result.get('forms', []),
                'adobe_status': validation_result.get('adobe_status', {}),
                'analytics_implementation': validation_result.get('analytics_implementation', {}),
                'alternative_tracking': validation_result.get('alternative_tracking', {}),
                'tracking_requests': validation_result.get('tracking_requests', {}),
                'har_file': validation_result.get('har_file'),
                'console_logs': validation_result.get('console_logs', []),
                'network_requests': validation_result.get('network_requests', []),
                'excel_reports': validation_result.get('excel_reports', {})
            }
            
            # Add detailed evidence from validation results
            for result in validation_result.get('validation_results', []):
                if result.get('status') == 'FAIL':
                    results['evidence'].append(f"Scenario {result.get('scenario', 'Unknown')}: {result.get('details', '')}")
            
            audit_logger.info(f"Form analytics validation completed: {validation_result.get('status', 'UNKNOWN')}")
            
            return results
            
        except Exception as e:
            audit_logger.error(f"Error in form analytics validation: {e}")
            return {
                'scenario_id': 'form_analytics',
                'scenario_title': 'Form Analytics Comprehensive Validation',
                'status': 'ERROR',
                'evidence': [f"Error during validation: {str(e)}"],
                'details': f'Form analytics validation failed: {str(e)}',
                'recommendation': 'Manual review required',
                'validation_results': [],
                'forms': [],
                'adobe_status': {},
                'analytics_implementation': {},
                'alternative_tracking': {},
                'tracking_requests': {},
                'har_file': None,
                'console_logs': [],
                'network_requests': [],
                'excel_reports': {}
            }
    
    async def _detect_forms_on_page(self, page: Page) -> List[Dict]:
        """Detect all forms on the page and extract their information."""
        
        forms_info = await page.evaluate("""
            () => {
                const forms = Array.from(document.querySelectorAll('form'));
                return forms.map((form, index) => ({
                    index: index,
                    id: form.id || `form-${index}`,
                    name: form.name || '',
                    action: form.action || '',
                    method: form.method || 'get',
                    className: form.className || '',
                    visible: form.offsetParent !== null,
                    fieldCount: form.querySelectorAll('input, select, textarea').length
                }));
            }
        """)
        
        return forms_info
    
    async def _analyze_form_load_events(self, page: Page, analytics_events: List[Dict], results: Dict):
        """Analyze form load events."""
        
        form_load_events = []
        issues = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check POST data first
                post_data = event.get('post_data') or {}
                events_param = post_data.get('events', '')
                
                if 'formLoad' in events_param or 'formload' in events_param.lower():
                    form_load_events.append({
                        'url': url,
                        'events': events_param,
                        'formId': post_data.get('formId', 'Unknown'),
                        'formName': post_data.get('formName', 'Unknown')
                    })
                    results['evidence'].append(f"Form load event detected: {post_data.get('formId', 'Unknown')}")
                    continue
                
                # Check query parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                if 'events' in params:
                    events_param = params['events'][0]
                    if 'formLoad' in events_param or 'formload' in events_param.lower():
                        form_load_events.append({
                            'url': url,
                            'events': events_param,
                            'formId': params.get('formId', ['Unknown'])[0],
                            'formName': params.get('formName', ['Unknown'])[0]
                        })
                        results['evidence'].append(f"Form load event detected: {params.get('formId', ['Unknown'])[0]}")
        
        results['form_load_events']['detected'] = len(form_load_events) > 0
        results['form_load_events']['events'] = form_load_events
        
        # Check for issues
        if len(form_load_events) == 0 and len(results['forms_detected']) > 0:
            issues.append('No form load events detected despite forms being present')
        
        results['form_load_events']['issues'] = issues
    
    async def _analyze_form_interaction_events(self, page: Page, analytics_events: List[Dict], results: Dict):
        """Analyze form interaction events (form start)."""
        
        interaction_events = []
        issues = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check POST data first
                post_data = event.get('post_data') or {}
                events_param = post_data.get('events', '')
                
                if 'formStart' in events_param or 'formstart' in events_param.lower():
                    interaction_events.append({
                        'url': url,
                        'events': events_param,
                        'formId': post_data.get('formId', 'Unknown'),
                        'formName': post_data.get('formName', 'Unknown')
                    })
                    results['evidence'].append(f"Form interaction event detected: {post_data.get('formId', 'Unknown')}")
                    continue
                
                # Check query parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                if 'events' in params:
                    events_param = params['events'][0]
                    if 'formStart' in events_param or 'formstart' in events_param.lower():
                        interaction_events.append({
                            'url': url,
                            'events': events_param,
                            'formId': params.get('formId', ['Unknown'])[0],
                            'formName': params.get('formName', ['Unknown'])[0]
                        })
                        results['evidence'].append(f"Form interaction event detected: {params.get('formId', ['Unknown'])[0]}")
        
        results['form_interaction_events']['detected'] = len(interaction_events) > 0
        results['form_interaction_events']['events'] = interaction_events
        
        # Check for issues
        if len(interaction_events) == 0 and len(results['forms_detected']) > 0:
            issues.append('No form interaction events detected despite forms being present')
        
        results['form_interaction_events']['issues'] = issues
    
    async def _analyze_form_error_events(self, page: Page, analytics_events: List[Dict], results: Dict):
        """Analyze form error events."""
        
        error_events = []
        issues = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check POST data first
                post_data = event.get('post_data') or {}
                events_param = post_data.get('events', '')
                
                if 'formError' in events_param or 'formerror' in events_param.lower():
                    error_events.append({
                        'url': url,
                        'events': events_param,
                        'formId': post_data.get('formId', 'Unknown'),
                        'fieldName': post_data.get('fieldName', 'Unknown'),
                        'errorType': post_data.get('errorType', 'Unknown')
                    })
                    results['evidence'].append(f"Form error event detected: {post_data.get('formId', 'Unknown')}")
                    continue
                
                # Check query parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                if 'events' in params:
                    events_param = params['events'][0]
                    if 'formError' in events_param or 'formerror' in events_param.lower():
                        error_events.append({
                            'url': url,
                            'events': events_param,
                            'formId': params.get('formId', ['Unknown'])[0],
                            'fieldName': params.get('fieldName', ['Unknown'])[0],
                            'errorType': params.get('errorType', ['Unknown'])[0]
                        })
                        results['evidence'].append(f"Form error event detected: {params.get('formId', ['Unknown'])[0]}")
        
        results['form_error_events']['detected'] = len(error_events) > 0
        results['form_error_events']['events'] = error_events
        
        # Check for issues
        if len(error_events) == 0 and len(results['forms_detected']) > 0:
            issues.append('No form error events detected - consider implementing form validation tracking')
        
        results['form_error_events']['issues'] = issues
    
    async def _analyze_form_drop_events(self, page: Page, analytics_events: List[Dict], results: Dict):
        """Analyze form drop/abandonment events."""
        
        drop_events = []
        issues = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check POST data first
                post_data = event.get('post_data') or {}
                events_param = post_data.get('events', '')
                
                if 'formDrop' in events_param or 'formdrop' in events_param.lower() or 'formAbandon' in events_param:
                    drop_events.append({
                        'url': url,
                        'events': events_param,
                        'formId': post_data.get('formId', 'Unknown'),
                        'lastField': post_data.get('lastField', 'Unknown'),
                        'formStep': post_data.get('formStep', 'Unknown')
                    })
                    results['evidence'].append(f"Form drop event detected: {post_data.get('formId', 'Unknown')}")
                    continue
                
                # Check query parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                if 'events' in params:
                    events_param = params['events'][0]
                    if 'formDrop' in events_param or 'formdrop' in events_param.lower() or 'formAbandon' in events_param:
                        drop_events.append({
                            'url': url,
                            'events': events_param,
                            'formId': params.get('formId', ['Unknown'])[0],
                            'lastField': params.get('lastField', ['Unknown'])[0],
                            'formStep': params.get('formStep', ['Unknown'])[0]
                        })
                        results['evidence'].append(f"Form drop event detected: {params.get('formId', ['Unknown'])[0]}")
        
        results['form_drop_events']['detected'] = len(drop_events) > 0
        results['form_drop_events']['events'] = drop_events
        
        # Check for issues
        if len(drop_events) == 0 and len(results['forms_detected']) > 0:
            issues.append('No form drop events detected - consider implementing form abandonment tracking')
        
        results['form_drop_events']['issues'] = issues
    
    async def _analyze_form_complete_events(self, page: Page, analytics_events: List[Dict], results: Dict):
        """Analyze form complete events."""
        
        complete_events = []
        issues = []
        
        for event in analytics_events:
            url = event.get('url', '')
            if '/b/ss/' in url:
                # Check POST data first
                post_data = event.get('post_data') or {}
                events_param = post_data.get('events', '')
                
                if 'formComplete' in events_param or 'formcomplete' in events_param.lower() or 'formSubmit' in events_param:
                    complete_events.append({
                        'url': url,
                        'events': events_param,
                        'formId': post_data.get('formId', 'Unknown'),
                        'formStep': post_data.get('formStep', 'Unknown')
                    })
                    results['evidence'].append(f"Form complete event detected: {post_data.get('formId', 'Unknown')}")
                    continue
                
                # Check query parameters
                parsed_url = urlparse(url)
                params = parse_qs(parsed_url.query)
                
                if 'events' in params:
                    events_param = params['events'][0]
                    if 'formComplete' in events_param or 'formcomplete' in events_param.lower() or 'formSubmit' in events_param:
                        complete_events.append({
                            'url': url,
                            'events': events_param,
                            'formId': params.get('formId', ['Unknown'])[0],
                            'formStep': params.get('formStep', ['Unknown'])[0]
                        })
                        results['evidence'].append(f"Form complete event detected: {params.get('formId', ['Unknown'])[0]}")
        
        results['form_complete_events']['detected'] = len(complete_events) > 0
        results['form_complete_events']['events'] = complete_events
        
        # Check for issues
        if len(complete_events) == 0 and len(results['forms_detected']) > 0:
            issues.append('No form complete events detected - consider implementing form completion tracking')
        
        results['form_complete_events']['issues'] = issues
    
    def _generate_form_recommendations(self, results: Dict):
        """Generate recommendations based on form analytics analysis."""
        
        forms_count = len(results['forms_detected'])
        
        if forms_count == 0:
            return
        
        # Form load recommendations
        if not results['form_load_events']['detected']:
            results['recommendation'] += 'Implement form load event tracking for all forms. '
        
        # Form interaction recommendations
        if not results['form_interaction_events']['detected']:
            results['recommendation'] += 'Implement form start event tracking when users first interact with forms. '
        
        # Form error recommendations
        if not results['form_error_events']['detected']:
            results['recommendation'] += 'Implement form error event tracking for validation errors and required field validation. '
        
        # Form drop recommendations
        if not results['form_drop_events']['detected']:
            results['recommendation'] += 'Implement form abandonment tracking to capture when users leave forms without completing. '
        
        # Form complete recommendations
        if not results['form_complete_events']['detected']:
            results['recommendation'] += 'Implement form completion event tracking for successful form submissions. '
        
        # General recommendations
        if forms_count > 1:
            results['recommendation'] += f'Ensure each of the {forms_count} forms has unique formId for proper tracking. '
        
        # Check for invisible forms
        invisible_forms = [f for f in results['forms_detected'] if not f.get('visible', True)]
        if invisible_forms:
            results['recommendation'] += f'Review {len(invisible_forms)} invisible/hidden forms - ensure they do not trigger unnecessary analytics events. '
    
    def _calculate_audit_results(self, scenario_results: List[Dict[str, Any]], validation_results: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Calculate overall audit results from scenario results using PRD-based scoring logic.
        Handles multi-page results by aggregating scenarios across all pages.
        
        Scoring Framework (from PRD):
        - 90-100: Excellent (All core analytics components implemented)
        - 75-89:  Good (Minor gaps or isolated missing elements)
        - 60-74:  Fair (Key areas incomplete or partially configured)
        - 40-59:  Poor (Several components missing or misfiring)
        - Below 40: Critical (Major tracking failure; analytics unreliable)
        
        Formula: Overall Score = (Number of items implemented / Total number of items) × 100
        """
        
        # Group results by scenario_id to handle multi-page results
        scenario_groups = {}
        for result in scenario_results:
            scenario_id = result.get('scenario_id', 'unknown')
            if scenario_id not in scenario_groups:
                scenario_groups[scenario_id] = {
                    'scenario_title': result.get('scenario_title', 'Unknown'),
                    'results': [],
                    'page_urls': set()
                }
            scenario_groups[scenario_id]['results'].append(result)
            if result.get('page_url'):
                scenario_groups[scenario_id]['page_urls'].add(result.get('page_url'))
        
        # Aggregate each scenario group into a single result
        aggregated_results = []
        for scenario_id, group in scenario_groups.items():
            aggregated_result = self._aggregate_scenario_results(scenario_id, group)
            aggregated_results.append(aggregated_result)
        
        # Use aggregated results for scoring
        total_scenarios = len(aggregated_results)
        passed_scenarios = len([r for r in aggregated_results if r['status'] == 'PASS'])
        failed_scenarios = len([r for r in aggregated_results if r['status'] == 'FAIL'])
        warning_scenarios = len([r for r in aggregated_results if r['status'] == 'WARN'])
        info_scenarios = len([r for r in aggregated_results if r['status'] == 'INFO'])

        # ===== PRD BINARY SCORING =====
        # Compute 9 binary items from PRD
        prd_binary_items = self._compute_prd_binary_items(aggregated_results, validation_results or {})
        # Calculate PRD score: (implemented items / 9) × 100
        prd_items_implemented = sum(1 for value in prd_binary_items.values() if value)
        prd_score = int((prd_items_implemented / 9) * 100)
        # Map to PRD bands
        if prd_score >= 90:
            prd_band = 'Excellent'
            prd_status = 'EXCELLENT'
            prd_description = 'All core analytics components implemented successfully'
        elif prd_score >= 75:
            prd_band = 'Good'
            prd_status = 'GOOD'
            prd_description = 'Minor gaps or isolated missing elements'
        elif prd_score >= 60:
            prd_band = 'Fair'
            prd_status = 'FAIR'
            prd_description = 'Key areas incomplete or partially configured'
        elif prd_score >= 40:
            prd_band = 'Poor'
            prd_status = 'POOR'
            prd_description = 'Several components missing or misfiring'
        else:
            prd_band = 'Critical'
            prd_status = 'CRITICAL'
            prd_description = 'Major tracking failure; analytics unreliable'

        # ===== WEIGHTED HEALTH SCORING (existing logic) =====
        category_weights = {
            'Analytics Code Validation': 1.5,  # Critical - Core tracking
            'Form Tracking': 1.2,              # High importance
            'Calculator Tracking': 1.0,         # Standard
            'Internal Search': 1.0,             # Standard
            'Interaction Tracking': 1.2,        # High importance
            'Performance Metrics': 1.0,         # Standard
            'Technical Recommendation': 1.3     # High importance (404, errors, etc.)
        }
        
        # Categorize scenarios by audit category
        categorized_scores = {}
        for result in aggregated_results:
            category = self._map_scenario_to_prd_category(result)
            
            if category not in categorized_scores:
                categorized_scores[category] = {'total': 0, 'passed': 0, 'weight': category_weights.get(category, 1.0)}
            
            categorized_scores[category]['total'] += 1
            
            # Enhanced scoring logic with penalty system:
            # - PASS = 1.0 (Full credit - properly maintained)
            # - WARN = 0.6 (Partial credit - minor issues)
            # - INFO = 0 (Neutral - doesn't affect score)
            # - FAIL = 0 (No credit - major issue found)
            # 
            # Additional penalty for FAIL in critical categories
            if result['status'] == 'PASS':
                categorized_scores[category]['passed'] += 1.0
            elif result['status'] == 'WARN':
                # Reduce from 0.5 to 0.6 to be less harsh on warnings
                categorized_scores[category]['passed'] += 0.6
            elif result['status'] == 'FAIL':
                # FAIL = 0, but we'll apply additional weight-based penalties
                categorized_scores[category]['passed'] += 0
                # Track failures for additional penalty calculation
                if 'failures' not in categorized_scores[category]:
                    categorized_scores[category]['failures'] = 0
                categorized_scores[category]['failures'] += 1
        
        # Calculate weighted health score with failure penalties
        total_weighted_score = 0
        total_weight = 0
        total_critical_failures = 0
        total_failures = 0
        
        for category, scores in categorized_scores.items():
            if scores['total'] > 0:
                # Base category score
                category_score = (scores['passed'] / scores['total']) * 100
                
                # Apply additional penalties for failures in critical categories
                failures = scores.get('failures', 0)
                total_failures += failures
                
                if failures > 0:
                    # Critical categories (weight >= 1.3) get harsher penalties
                    if scores['weight'] >= 1.3:
                        total_critical_failures += failures
                        # Reduce score by 10% for each failure in critical category
                        penalty = min(failures * 10, 50)  # Cap at 50% penalty
                        category_score = max(0, category_score - penalty)
                    elif scores['weight'] >= 1.2:
                        # High importance categories (weight 1.2) get moderate penalties
                        penalty = min(failures * 7, 35)  # Cap at 35% penalty
                        category_score = max(0, category_score - penalty)
                    else:
                        # Standard categories get smaller penalties
                        penalty = min(failures * 5, 25)  # Cap at 25% penalty
                        category_score = max(0, category_score - penalty)
                
                weighted_score = category_score * scores['weight']
                total_weighted_score += weighted_score
                total_weight += scores['weight']
        
        # Calculate base health score
        if total_weight > 0:
            health_score = int(total_weighted_score / total_weight)
        else:
            health_score = 0
        
        # Apply global penalty for critical failures
        # If critical failures exist, apply additional penalty to overall score
        if total_critical_failures > 0:
            # Each critical failure reduces overall score by 3%
            global_penalty = min(total_critical_failures * 3, 15)  # Cap at 15% penalty
            health_score = max(0, health_score - global_penalty)
        
        # Ensure properly maintained websites (no failures) get high scores
        # If no failures at all, boost score slightly
        if total_failures == 0 and health_score > 0:
            # Reward well-maintained sites with a small boost (max 5 points)
            health_score = min(100, health_score + 5)
        
        # Use PRD status for overall_status and labels for consistency with PRD view
        overall_status = prd_status
        status_label = prd_band
        status_description = prd_description

        # Generate evidence summary including PRD fields
        evidence_summary = {
            'total_issues_found': failed_scenarios + warning_scenarios,
            'coverage_rate': health_score,
            'prd_score': prd_score,
            'prd_band': prd_band,
            'prd_items_implemented': prd_items_implemented,
            'prd_items_total': 9,
            'prd_binary_details': prd_binary_items
        }

        # Return the calculated results
        return {
            'overall_status': overall_status,
            'status_label': status_label,
            'status_description': status_description,
            'health_score': health_score,
            'total_scenarios': total_scenarios,
            'passed_scenarios': passed_scenarios,
            'failed_scenarios': failed_scenarios,
            'warning_scenarios': warning_scenarios,
            'evidence_summary': evidence_summary,
            'prd_score': prd_score,
            'prd_band': prd_band,
            'prd_items_implemented': prd_items_implemented,
            'prd_items_total': 9,
            'prd_binary_details': prd_binary_items,
            'scenario_results': aggregated_results,  # Include aggregated results
            'all_page_results': scenario_results  # Include all individual page results for detailed analysis
        }

    def _aggregate_scenario_results(self, scenario_id: str, group: Dict[str, Any]) -> Dict[str, Any]:
        """Aggregate results from multiple pages for a single scenario"""
        results = group['results']
        page_urls = list(group['page_urls'])
        
        # Determine overall status based on results across all pages
        statuses = [r['status'] for r in results]
        
        # Priority: FAIL > WARN > INFO > PASS
        if 'FAIL' in statuses:
            overall_status = 'FAIL'
        elif 'WARN' in statuses:
            overall_status = 'WARN'
        elif 'INFO' in statuses:
            overall_status = 'INFO'
        else:
            overall_status = 'PASS'
        
        # Combine evidence from all pages with deduplication and page context
        all_evidence = []
        evidence_seen = set()
        
        for result in results:
            evidence = result.get('evidence', [])
            page_url = result.get('page_url', 'Unknown page')
            
            for item in evidence:
                if isinstance(item, str):
                    # Create a unique key for deduplication (remove page URL prefix for comparison)
                    clean_item = item.replace(f'[{page_url}] ', '')
                    if clean_item not in evidence_seen:
                        evidence_seen.add(clean_item)
                        all_evidence.append(f'[{page_url}] {clean_item}')
                else:
                    all_evidence.append(item)
        
        # Combine details and recommendations with deduplication
        all_details = []
        all_recommendations = []
        details_seen = set()
        recommendations_seen = set()
        
        for result in results:
            details = result.get('details', '')
            recommendation = result.get('recommendation', '')
            
            if details and details not in details_seen:
                details_seen.add(details)
                all_details.append(details)
            
            if recommendation and recommendation not in recommendations_seen:
                recommendations_seen.add(recommendation)
                all_recommendations.append(recommendation)
        
        # Create aggregated result with proper page context
        aggregated = {
            'scenario_id': scenario_id,
            'scenario_title': group['scenario_title'],
            'status': overall_status,
            'evidence': all_evidence,
            'details': '; '.join(all_details) if all_details else '',
            'recommendation': '; '.join(all_recommendations) if all_recommendations else '',
            'page_urls': page_urls,
            'pages_analyzed': len(page_urls),
            'total_results': len(results)
        }
        
        return aggregated

    # ===== Scroll Depth Helper Utilities (from scrolldepth.py, adapted) =====
    def _extract_params(self, url: str) -> Dict[str, Any]:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        return {k: (v[0] if isinstance(v, list) and len(v) == 1 else v) for k, v in params.items()}

    def _deep_search_payload(self, data: Any, keyword: str) -> List[tuple]:
        found: List[tuple] = []
        if isinstance(data, dict):
            for k, v in data.items():
                if keyword in str(k).lower():
                    found.append((k, v))
                found.extend(self._deep_search_payload(v, keyword))
        elif isinstance(data, list):
            for item in data:
                found.extend(self._deep_search_payload(item, keyword))
        elif isinstance(data, str):
            if keyword in data.lower():
                found.append(("", data))
        return found

    def _detect_analytics_platform(self, url: str) -> str:
        if "/b/ss/" in url:
            return "AppMeasurement (AA)"
        elif any(p in url for p in ["/interact", "/collect", "/ee/"]):
            return "AEP Web SDK"
        elif "omtrdc.net" in url or "2o7.net" in url:
            return "Adobe Analytics"
        return "Unknown"

    def _extract_scroll_percent(self, payload: Dict[str, Any]) -> Optional[int]:
        """Enhanced scroll percent extraction for various Adobe Analytics implementations and GA4"""
        percent_re = re.compile(r"\b(25|50|75|90|100)%?\b")
        
        try:
            payload_str = json.dumps(payload)
        except Exception:
            payload_str = str(payload)
        
        # Direct percentage match in payload string
        match = percent_re.search(payload_str)
        if match:
            return int(match.group(1))
        
        # GA4 specific scroll percent detection - Check for direct parameter values
        for key, value in payload.items():
            key_lower = key.lower()
            if ('percent_scrolled' in key_lower or 'scroll_depth' in key_lower or 
                'scroll' in key_lower or 'depth' in key_lower):
                if isinstance(value, (int, float)):
                    val = int(value)
                    if val in (25, 50, 75, 90, 100):
                        return val
                elif isinstance(value, str):
                    # Extract percentage from string values
                    match = percent_re.search(str(value))
        if match:
            return int(match.group(1))
        
        # Check specific fields for scroll depth values
        common_fields = [
            'events', 'event', 'scrollDepth', 'scroll_depth', 'scrollPercent', 
            'highestPercent', 'c.scroll.depth', 'v27', 'v28', 'v29', 'v30',
            'pev2', 'pe', 'lnk_o', 'percent_scrolled', 'scroll_depth_threshold'
        ]
        
        for field in common_fields:
            results = self._deep_search_payload(payload, field)
            for _k, v in results:
                if isinstance(v, (int, float)):
                    try:
                        val = int(v)
                        if val in (25, 50, 75, 90, 100):
                            return val
                    except Exception:
                        pass
                elif isinstance(v, str):
                    # Handle Citibank-style patterns like "Scroll%20Depth" or "75%"
                    m = percent_re.search(v)
                    if m:
                        return int(m.group(1))
                    # Handle URL-encoded patterns
                    if '%20' in v and 'scroll' in v.lower():
                        # Extract percentage from URL-encoded scroll depth
                        percent_match = re.search(r'(\d+)%', v)
                        if percent_match:
                            val = int(percent_match.group(1))
                            if val in (25, 50, 75, 90, 100):
                                return val
        
        # Check for Citibank-style custom variable patterns
        for key, value in payload.items():
            if isinstance(key, str) and key.lower().startswith('v') and len(key) == 3:
                # Custom variables like v27, v28, etc.
                if isinstance(value, str) and '%' in value:
                    match = percent_re.search(value)
                    if match:
                        return int(match.group(1))
                elif isinstance(value, (int, float)):
                    val = int(value)
                    if val in (25, 50, 75, 90, 100):
                        return val
        
        # Enhanced URL parameter extraction for Citibank-style URLs
        if isinstance(payload, dict):
            for key, value in payload.items():
                if isinstance(value, str):
                    # Look for patterns like "v27=75%" in URL parameters
                    if key.lower() in ['v27', 'v28', 'v29', 'v30'] and '%' in value:
                        match = percent_re.search(value)
                        if match:
                            return int(match.group(1))
        
        return None

    def _is_scroll_beacon(self, payload: Dict[str, Any]) -> bool:
        """Enhanced scroll beacon detection using standalone analyzer logic"""
        # Standard scroll indicators
        indicators = [
            'scroll', 'scrolldepth', 'scroll_depth', 'scrollpercent', 'scroll_percent',
            'event21', 'event22', 'event23', 'event24',  # Standard Adobe events
            'pev2', 'pe=', 'lnk_o',  # Adobe link tracking
            'v27', 'v28', 'v29', 'v30',  # Custom variables
            'getpercentpageviewed', 'scrolltracking', 'scroll_tracking',
            'en=scroll',  # GA4 event name
            'percent_scrolled',  # GA4 parameter
            't=scroll'  # GA4 hit type (CRITICAL)
        ]
        
        try:
            s = json.dumps(payload).lower()
        except Exception:
            s = str(payload).lower()
        
        # Check for scroll indicators
        if any(ind in s for ind in indicators):
            return True
        
        # CRITICAL: Check for GA4 Hit Type: scroll (from standalone)
        if isinstance(payload, dict):
            hit_type = payload.get('t', '')
            if hit_type == 'scroll':
                return True
            
            # Check GA4 event name
            event_name = payload.get('en', payload.get('event_name', ''))
            if 'scroll' in str(event_name).lower():
                return True
            
            # Check for percent_scrolled parameter (GA4)
            for key in payload.keys():
                if 'percent_scrolled' in str(key).lower() or 'scroll_depth' in str(key).lower():
                    return True
        
        # Check for percentage patterns with scroll context
        percent_patterns = [r'\b25%?\b', r'\b50%?\b', r'\b75%?\b', r'\b90%?\b', r'\b100%?\b']
        for pattern in percent_patterns:
            if re.search(pattern, s):
                scroll_context = ['scroll', 'depth', 'percent', 'pageview', 'event', 'pev', 'v27', 'v28', 'v29', 'v30', 'en', 'ep']
                if any(ctx in s for ctx in scroll_context):
                    return True
        
        return False

    def _is_adobe_scroll_event(self, params: Dict[str, Any]) -> bool:
        """
        Enhanced Adobe Analytics scroll event detection
        """
        if not params:
            return False
        
        # Method 1: Check for link tracking with scroll in linkName
        link_type = params.get('pe', '')
        if link_type == 'lnk_o':  # Custom link
            link_name = params.get('pev2', '').lower()
            if 'scroll' in link_name or 'depth' in link_name:
                return True
        
        # Method 2: Check events parameter for scroll events
        events = params.get('events', params.get('e', ''))
        if events:
            # Common scroll event patterns: event7, event8, event10, etc.
            if any(f'event{i}' in events for i in range(1, 101)):
                # Check if any of these events are scroll-related
                scroll_indicators = ['scroll', 'depth', 'percent', 'view']
                if any(indicator in events.lower() for indicator in scroll_indicators):
                    return True
        
        # Method 3: Check for scroll depth plugin parameters
        scroll_params = [
            'initialPercent', 'highestPercent', 'foldsAvailable', 'foldsSeen', 
            'finalPercent', 'scrollDepth', 'scroll_depth', 'scrollPercent'
        ]
        if any(param in params for param in scroll_params):
            return True
        
        # Method 4: Check custom variables (v27, v28, v29, v30) for scroll data
        for i in range(27, 31):  # v27 to v30
            var_key = f'v{i}'
            if var_key in params:
                var_value = str(params[var_key]).lower()
                if any(indicator in var_value for indicator in ['scroll', 'depth', 'percent']):
                    return True
        
        # Method 5: Check for percentage values in payload (25%, 50%, 75%, 90%, 100%)
        percent_patterns = [r'\b25%?\b', r'\b50%?\b', r'\b75%?\b', r'\b90%?\b', r'\b100%?\b']
        payload_str = str(params).lower()
        for pattern in percent_patterns:
            if re.search(pattern, payload_str):
                # Additional validation: ensure it's likely a scroll beacon
                scroll_context = ['scroll', 'depth', 'percent', 'pageview', 'event', 'pev', 'v27', 'v28', 'v29', 'v30']
                if any(ctx in payload_str for ctx in scroll_context):
                    return True
        
        # Method 6: Check for Adobe Analytics scroll tracking patterns
        if 'pe=' in str(params) and ('lnk_o' in str(params) or 'lnk_d' in str(params)):
            # This might be a scroll tracking call
            return True
        
        return False

    async def _is_gtm_scroll_event(self, params: Dict[str, Any]) -> bool:
        """Enhanced GTM/GA4 scroll event detection - EXACT COPY from standalone"""
        if not params:
            return False
        
        # Method 0: GA4 Hit Type: scroll (CRITICAL - from standalone)
        hit_type = params.get('t', '')
        if hit_type == 'scroll':
            return True
        
        # Method 1: GA4 - Check event name parameter
        event_name = params.get('en', params.get('event_name', ''))
        if event_name:
            event_name_str = str(event_name).lower()
            if 'scroll' in event_name_str:
                return True
        
        # Method 2: GA4 - Check for percent_scrolled parameter
        for key in params.keys():
            if 'percent_scrolled' in key.lower() or 'scroll_depth' in key.lower():
                return True
        
        # Method 3: Universal Analytics - Check event category/action/label
        event_category = params.get('ec', params.get('event_category', ''))
        event_action = params.get('ea', params.get('event_action', ''))
        event_label = params.get('el', params.get('event_label', ''))
        
        scroll_indicators = ['scroll', 'depth', 'threshold', 'milestone']
        for indicator in scroll_indicators:
            if (indicator in str(event_category).lower() or 
                indicator in str(event_action).lower() or 
                indicator in str(event_label).lower()):
                return True
        
        # Method 4: Check event type
        event_type = params.get('t', '')
        if event_type == 'event':
            if any(ind in str(event_action).lower() for ind in scroll_indicators):
                return True
        
        # Method 5: GTM built-in variables
        gtm_scroll_params = [
            'gtm.scrollThreshold', 'gtm.scrollUnits', 'gtm.scrollDirection',
            'scroll_depth_threshold', 'scroll_depth_units', 'scroll_direction'
        ]
        for param in gtm_scroll_params:
            if param in params:
                return True
        
        # Method 6: Check custom dimensions/metrics
        for key, value in params.items():
            if key.startswith(('cd', 'cm', 'dimension', 'metric')):
                if self._contains_scroll_data(str(value)):
                    return True
        
        return False

    def _is_websdk_scroll_event(self, payload: Dict[str, Any]) -> bool:
        """
        EXACT COPY from scroll_depth_analyzer.py - WebSDK scroll event detection
        """
        if not payload or not isinstance(payload, dict):
            return False
        
        try:
            # Check for events array in payload
            events = payload.get('events', [])
            if not isinstance(events, list) or len(events) == 0:
                return False
            
            for event in events:
                if not isinstance(event, dict):
                    continue
                
                xdm = event.get('xdm', {})
                if not isinstance(xdm, dict):
                    continue
                
                # Method 1: Check web.webInteraction directly (PRIORITY CHECK)
                web = xdm.get('web', {})
                if isinstance(web, dict):
                    web_interaction = web.get('webInteraction', {})
                    if isinstance(web_interaction, dict) and web_interaction:
                        interaction_name = str(web_interaction.get('name', '')).lower()
                        interaction_type = str(web_interaction.get('type', '')).lower()
                        
                        # Check if name contains scroll indicators
                        scroll_indicators = ['scroll', 'depth', 'percentage', 'percent']
                        if any(ind in interaction_name for ind in scroll_indicators):
                            return True
                        
                        # Check if it's an "other" type interaction with scroll-related content
                        if interaction_type in ['other', 'o']:
                            if any(ind in interaction_name for ind in scroll_indicators):
                                return True
                
                # Method 2: Check eventType for scroll-related types
                event_type = str(xdm.get('eventType', '')).lower()
                if 'scroll' in event_type:
                    return True
                
                # If eventType is web.webinteraction.linkClicks, check webInteraction
                if 'webinteraction' in event_type:
                    web = xdm.get('web', {})
                    if isinstance(web, dict):
                        web_interaction = web.get('webInteraction', {})
                        if isinstance(web_interaction, dict) and web_interaction:
                            interaction_name = str(web_interaction.get('name', '')).lower()
                            if any(ind in interaction_name for ind in ['scroll', 'depth', 'percentage']):
                                return True
                
                # Method 3: Check _experience.analytics for scroll events
                experience = xdm.get('_experience', {})
                if isinstance(experience, dict):
                    analytics = experience.get('analytics', {})
                    if isinstance(analytics, dict):
                        # Check for custom events that might be scroll-related
                        custom_dims = analytics.get('customDimensions', {})
                        if isinstance(custom_dims, dict):
                            # Check eVars
                            for key, value in custom_dims.items():
                                if key.startswith('eVar') or key.startswith('evar'):
                                    if self._contains_scroll_data(str(value)):
                                        return True
                            
                            # Check events (might have scroll event numbers)
                            if 'events' in custom_dims:
                                events_str = str(custom_dims.get('events', ''))
                                if 'event' in events_str.lower():
                                    return True
                
                # Method 4: Deep scan for scroll-related data anywhere in XDM
                def deep_search(obj, depth=0, max_depth=5):
                    if depth > max_depth:
                        return False
                    
                    if isinstance(obj, dict):
                        for key, value in obj.items():
                            # Check key names
                            if isinstance(key, str):
                                key_lower = key.lower()
                                if 'scroll' in key_lower or 'depth' in key_lower:
                                    return True
                            
                            # Check values
                            if isinstance(value, str):
                                if self._contains_scroll_data(value):
                                    return True
                            elif isinstance(value, (dict, list)):
                                if deep_search(value, depth + 1, max_depth):
                                    return True
                    
                    elif isinstance(obj, list):
                        for item in obj:
                            if isinstance(item, (dict, list)):
                                if deep_search(item, depth + 1, max_depth):
                                    return True
                            elif isinstance(item, str):
                                if self._contains_scroll_data(item):
                                    return True
                    
                    return False
                
                # Perform deep search as last resort
                if deep_search(xdm):
                    return True
            
            return False
            
        except Exception as e:
            print(f"    [DEBUG] Error in _is_websdk_scroll_event: {str(e)}")
            return False

    def _contains_scroll_data(self, value: str) -> bool:
        """EXACT COPY from scroll_depth_analyzer.py - Check if a parameter value contains scroll depth data"""
        if not value or value == 'Not found':
            return False
        
        value_lower = str(value).lower()
        
        # Check for percentage patterns (25%, 50%, 75%, 90%, 100%)
        import re
        percentage_pattern = r'\b(25|50|75|90|100)%?\b'
        if re.search(percentage_pattern, value_lower):
            return True
        
        # Check for scroll-related keywords
        scroll_keywords = ['scroll', 'depth', 'threshold', 'milestone', 'fold', 'percent']
        if any(keyword in value_lower for keyword in scroll_keywords):
            return True
        
        # Check for range patterns (e.g., "40%-50%", "70% to 80%")
        range_pattern = r'\d+%?\s*(?:to|-|–)\s*\d+%?'
        if re.search(range_pattern, value_lower):
            return True
        
        return False

    def _get_adobe_scroll_detection_method(self, params: Dict[str, Any]) -> str:
        """Get the specific detection method used for Adobe Analytics scroll events"""
        if not params:
            return "Unknown"
        
        # Method 1: Link tracking
        if params.get('pe') == 'lnk_o' and 'scroll' in str(params.get('pev2', '')).lower():
            return "Link tracking with scroll in linkName"
        
        # Method 2: Events parameter
        events = params.get('events', params.get('e', ''))
        if events and any(f'event{i}' in str(events) for i in range(1, 101)):
            return "Events parameter with scroll events"
        
        # Method 3: Context data
        scroll_context_params = ['c.a.initialPercent', 'c45', 'c.a.highestPercent', 'c46']
        if any(params.get(param) for param in scroll_context_params):
            return "getPercentPageViewed plugin context data"
        
        # Method 4: eVars/props
        for key, value in params.items():
            if key.startswith(('eVar', 'c', 'v', 'prop')) and self._contains_scroll_data(str(value)):
                return f"eVar/prop with scroll data ({key})"
        
        return "Context data or parameter analysis"

    def _get_gtm_scroll_detection_method(self, params: Dict[str, Any]) -> str:
        """Get the specific detection method used for GTM/GA4 scroll events - Enhanced for GA4"""
        if not params:
            return "Unknown"
        
        # Method 0: Hit Type scroll (GA4 specific) - PRIORITY CHECK
        hit_type = params.get('t', '')
        if hit_type == 'scroll':
            return "GA4 Hit Type: scroll"
        
        # Method 1: Event name
        event_name = params.get('en', params.get('event_name', ''))
        if event_name and 'scroll' in str(event_name).lower():
            return "Event name contains 'scroll'"
        
        # Method 2: Percent scrolled parameter (GA4 specific)
        for key, value in params.items():
            key_lower = key.lower()
            if 'percent_scrolled' in key_lower or 'scroll_depth' in key_lower:
                return f"GA4 Percent Scrolled parameter ({key})"
        
        # Method 3: Event category/action/label
        event_category = params.get('ec', params.get('event_category', ''))
        event_action = params.get('ea', params.get('event_action', ''))
        if 'scroll' in str(event_category).lower() or 'scroll' in str(event_action).lower():
            return "Event category/action contains 'scroll'"
        
        # Method 4: GTM built-in variables
        gtm_scroll_params = ['gtm.scrollThreshold', 'gtm.scrollUnits', 'gtm.scrollDirection']
        for param in gtm_scroll_params:
            if param in params:
                return f"GTM built-in variable ({param})"
        
        return "Custom dimension/metric analysis"

        # Generate technical details with PRD category mapping
        technical_details = {
            'issues_by_category': self._categorize_issues(scenario_results),
            'tag_performance': self._calculate_tag_performance(scenario_results),
            'key_issues': self._format_key_issues(scenario_results),
            'category_breakdown': categorized_scores,
            'score_interpretation': {
                'status': overall_status,
                'label': status_label,
                'description': status_description,
                'health_score': health_score,
                'prd_score': prd_score
            }
        }
        
        # Generate PRD-based recommendations leveraging category breakdown
        recommendations = self._generate_prd_recommendations(
            categorized_scores, health_score, overall_status, scenario_results
        )
        
        return {
            'overall_status': overall_status,
            'health_score': health_score,
            'prd_score': prd_score,
            'prd_band': prd_band,
            'prd_description': prd_description,
            'prd_items_implemented': prd_items_implemented,
            'prd_binary_items': prd_binary_items,
            'total_scenarios': total_scenarios,
            'passed_scenarios': passed_scenarios,
            'failed_scenarios': failed_scenarios,
            'warning_scenarios': warning_scenarios,
            'info_scenarios': info_scenarios,
            'evidence_summary': evidence_summary,
            'recommendations': recommendations,
            'technical_details': technical_details,
            'scenario_results': scenario_results,
            'status_label': status_label,
            'status_description': status_description
        }

    def _compute_prd_binary_items(self, scenario_results: List[Dict[str, Any]], validation_results: Dict[str, Any]) -> Dict[str, bool]:
        """Compute 9 PRD binary items based on scenarios and validator categories."""
        # Helper: scenario lookup
        scenarios = {r.get('scenario_id'): r for r in scenario_results}

        def scen_pass(key: str) -> bool:
            """Check if a scenario passed"""
            r = scenarios.get(key)
            return bool(r and r.get('status') == 'PASS')

        # 1) Tag Manager Detection: basic presence signals
        tag_mgr_present = any([
            scen_pass('default_analytics_code'),
            scen_pass('implementation_type')
        ])

        # 2) RSID Consistency: single RSID scenario must PASS
        rsid_consistent = scen_pass('multiple_report_suites')

        # 3) Error Page Tagging
        error_tagging_ok = scen_pass('error_page_tagging')

        # 4) Hierarchy & Language Props (new validator ID)
        hierarchy_lang_ok = True  # Removed category

        # 5) Form Tracking Complete: all 5 events present within form_analytics
        form_scenario = scenarios.get('form_analytics')
        form_tracking_ok = False
        if form_scenario and form_scenario.get('status') == 'PASS':
            details_text = str(form_scenario.get('details', '')).lower()
            form_tracking_ok = all([
                ('load' in details_text),
                ('interaction' in details_text or 'start' in details_text),
                ('error' in details_text),
                ('drop' in details_text or 'abandon' in details_text),
                ('complete' in details_text)
            ])

        # 6) Calculator Tracking
        calculator_ok = True  # Removed category

        # 7) Internal Search
        internal_search_ok = True  # Removed category

        # 8) Interaction Tracking: all core interactions must PASS
        interaction_ok = all([
            scen_pass('button_click_tracking'),
            scen_pass('scroll_depth_tracking'),
            scen_pass('exit_link_tracking'),
            scen_pass('file_downloads'),
        ])

        # 9) Performance Metrics (new validator ID)
        performance_ok = True  # Removed category

        return {
            'tag_manager_detected': tag_mgr_present,
            'rsid_consistent_single': rsid_consistent,
            'error_page_tagging': error_tagging_ok,
            'hierarchy_language_props': hierarchy_lang_ok,
            'form_tracking_complete': form_tracking_ok,
            'internal_search_tracking': internal_search_ok,
            'interaction_tracking_all': interaction_ok,
            'performance_metrics_present': performance_ok,
        }
    
    def _map_scenario_to_prd_category(self, scenario: Dict[str, Any]) -> str:
        """
        Map scenario to Logics.csv-defined audit category based on scenario title and ID.
        
        Categories from Logics.csv:
        - Default analytics code presence in all pages
        - 404 Error Page Tagging
        - Multiple Report Suites Check
        - Multiple Report Suites
        - Multiple Server Call Check
        - Button Click Tracking
        - Scroll Depth
        - Video Play
        - Form Load
        - FormInteractions
        - Form Error
        - Form Drop / Abandonment Tracking
        - Form Complete
        - Keyword with results captured
        - Keyword without results captured
        - File Downloads
        - Exit Link navigation
        - Link Clicks
        - Custom Link Click Event Fires
        - File Download Event Fires
        - Calculator load
        - Calculator interaction
        - Calculator completion
        """
        scenario_id = scenario.get('scenario_id', '').lower()
        title = scenario.get('scenario_title', '').lower()
        
        # Default analytics code presence in all pages
        if any(keyword in title or keyword in scenario_id for keyword in [
            'default analytics code', 'appmeasurement', 'launch', 'dtm', 'tag manager',
            'implementation type', 'server-side', 'alloy', 'satellite'
        ]):
            return 'Default analytics code presence in all pages'
        
        # 404 Error Page Tagging
        if any(keyword in title or keyword in scenario_id for keyword in [
            'error page', '404', 'error tagging', 'page not found'
        ]):
            return '404 Error Page Tagging'
        
        # Multiple Report Suites Check
        if any(keyword in title or keyword in scenario_id for keyword in [
            'multiple report suites check', 'rsid', 'report suite', 'environment'
        ]):
            return 'Multiple Report Suites Check'
        
        # Multiple Report Suites
        if any(keyword in title or keyword in scenario_id for keyword in [
            'multiple report suites', 'rsid', 'report suite', 'no report suites', 'report suites'
        ]):
            return 'Multiple Report Suites'
        
        # Multiple Server Call Check
        if any(keyword in title or keyword in scenario_id for keyword in [
            'multiple server calls', 'duplicate analytics', 'server call'
        ]):
            return 'Multiple Server Call Check'
        
        # Button Click Tracking
        if any(keyword in title or keyword in scenario_id for keyword in [
            'button click', 'cta', 'click tracking'
        ]):
            return 'Button Click Tracking'
        
        # Scroll Depth
        if any(keyword in title or keyword in scenario_id for keyword in [
            'scroll depth', 'scroll tracking', 'scroll'
        ]):
            return 'Scroll Depth'
        
        # Video Play
        if any(keyword in title or keyword in scenario_id for keyword in [
            'video', 'video tracking', 'video play'
        ]):
            return 'Video Play'
        
        # Form Load
        if any(keyword in title or keyword in scenario_id for keyword in [
            'form load', 'form analytics'
        ]):
            return 'Form Load'
        
        # FormInteractions
        if any(keyword in title or keyword in scenario_id for keyword in [
            'form interaction', 'forminteraction', 'form start'
        ]):
            return 'FormInteractions'
        
        # Form Error
        if any(keyword in title or keyword in scenario_id for keyword in [
            'form error', 'form validation'
        ]):
            return 'Form Error'
        
        # Form Drop / Abandonment Tracking
        if any(keyword in title or keyword in scenario_id for keyword in [
            'form drop', 'form abandonment', 'form abandon'
        ]):
            return 'Form Drop / Abandonment Tracking'
        
        # Form Complete
        if any(keyword in title or keyword in scenario_id for keyword in [
            'form complete', 'form completion', 'form submit'
        ]):
            return 'Form Complete'
        
        # Keyword with results captured
        if any(keyword in title or keyword in scenario_id for keyword in [
            'keyword with results', 'search with results', 'search functionality'
        ]):
            return 'Keyword with results captured'
        
        # Keyword without results captured
        if any(keyword in title or keyword in scenario_id for keyword in [
            'keyword without results', 'search without results'
        ]):
            return 'Keyword without results captured'
        
        # File Downloads
        if any(keyword in title or keyword in scenario_id for keyword in [
            'file download', 'download tracking', 'file downloads'
        ]):
            return 'File Downloads'
        
        # Exit Link navigation
        if any(keyword in title or keyword in scenario_id for keyword in [
            'exit link', 'exit link navigation', 'external link'
        ]):
            return 'Exit Link navigation'
        
        # Link Clicks
        if any(keyword in title or keyword in scenario_id for keyword in [
            'link click', 'link tracking', 'internal link'
        ]):
            return 'Link Clicks'
        
        # Custom Link Click Event Fires
        if any(keyword in title or keyword in scenario_id for keyword in [
            'custom link', 'custom link event', 'link event'
        ]):
            return 'Custom Link Click Event Fires'
        
        # File Download Event Fires
        if any(keyword in title or keyword in scenario_id for keyword in [
            'file download event', 'download event'
        ]):
            return 'File Download Event Fires'
        
        # Performance Metrics (fallback category)
        if any(keyword in title or keyword in scenario_id for keyword in [
            'performance', 'hierarchy', 'language', 'page name'
        ]):
            return 'Performance Metrics'
        
        # Technical Recommendation (fallback for technical issues)
        if any(keyword in title or keyword in scenario_id for keyword in [
            'technical', 'environment', 'configuration', 'setup'
        ]):
            return 'Technical Recommendation'
        
        # Default fallback - try to categorize based on common patterns
        if 'duplicate' in title.lower() or 'duplicate' in scenario_id.lower():
            return 'Multiple Server Call Check'
        elif 'button' in title.lower() or 'click' in title.lower():
            return 'Button Click Tracking'
        elif 'form' in title.lower():
            return 'Form Load'
        elif 'scroll' in title.lower():
            return 'Scroll Depth'
        elif 'video' in title.lower():
            return 'Video Play'
        elif 'search' in title.lower() or 'keyword' in title.lower():
            return 'Keyword with results captured'
        elif 'download' in title.lower() or 'file' in title.lower():
            return 'File Downloads'
        elif 'link' in title.lower():
            return 'Link Clicks'
        else:
            return 'Default analytics code presence in all pages'
    
    def _generate_prd_recommendations(
        self, 
        categorized_scores: Dict[str, Dict], 
        health_score: int, 
        overall_status: str,
        scenario_results: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Generate PRD-based recommendations with specific guidance per category.
        """
        recommendations = []
        
        # Overall status recommendations
        if overall_status == 'CRITICAL':
            recommendations.append("⚠️ CRITICAL: Immediate action required to restore basic analytics functionality")
        elif overall_status == 'POOR':
            recommendations.append("🔴 Multiple core tracking components are missing or misconfigured")
        elif overall_status == 'FAIR':
            recommendations.append("🟡 Key analytics areas need attention to improve data quality")
        elif overall_status == 'GOOD':
            recommendations.append("🟢 Analytics implementation is solid with minor improvements needed")
        elif overall_status == 'EXCELLENT':
            recommendations.append("✅ Excellent analytics implementation - maintain current standards")
        
        # Category-specific recommendations
        for category, scores in categorized_scores.items():
            if scores['total'] == 0:
                continue
                
            category_score = int((scores['passed'] / scores['total']) * 100)
            
            if category_score < 50:
                if category == 'Default analytics code presence in all pages':
                    recommendations.append(f"❌ {category}: Core analytics tracking needs immediate attention. Verify tag manager presence and RSID configuration.")
                elif category in ['Form Load', 'FormInteractions', 'Form Error', 'Form Drop / Abandonment Tracking', 'Form Complete']:
                    recommendations.append(f"❌ {category}: Form events not properly tracked. Implement form load, interaction, error, and completion events.")
                elif category in ['Calculator load', 'Calculator interaction', 'Calculator completion']:
                    recommendations.append(f"❌ {category}: Calculator lifecycle tracking missing. Add load, interaction, and completion events.")
                elif category in ['Keyword with results captured', 'Keyword without results captured']:
                    recommendations.append(f"❌ {category}: Search functionality not tracked. Implement keyword capture for results and no-results scenarios.")
                elif category in ['Button Click Tracking', 'Scroll Depth', 'Video Play', 'Link Clicks', 'Exit Link navigation']:
                    recommendations.append(f"❌ {category}: User interactions not being captured. Add tracking for clicks, scrolls, and key user actions.")
                elif category in ['File Downloads', 'File Download Event Fires']:
                    recommendations.append(f"❌ {category}: File download tracking not implemented. Add download event tracking.")
                elif category in ['Custom Link Click Event Fires']:
                    recommendations.append(f"❌ {category}: Custom link events not properly configured. Implement custom link tracking.")
                elif category in ['Multiple Report Suites Check', 'Multiple Report Suites', 'Multiple Server Call Check']:
                    recommendations.append(f"❌ {category}: Report suite configuration issues detected. Review RSID setup and server call patterns.")
                elif category == '404 Error Page Tagging':
                    recommendations.append(f"❌ {category}: Error page tagging not implemented. Add proper error page identification.")
                elif category == 'Performance Metrics':
                    recommendations.append(f"❌ {category}: Performance tracking not implemented. Add getPageLoadTime plugin to track page performance.")
            elif category_score < 80:
                recommendations.append(f"🟡 {category}: Partially implemented ({category_score}%). Review and complete missing scenarios.")
        
        # Specific scenario recommendations
        failed_scenarios = [s for s in scenario_results if s['status'] == 'FAIL']
        if len(failed_scenarios) > 0:
            for scenario in failed_scenarios[:3]:  # Top 3 failures
                if scenario.get('recommendation'):
                    recommendations.append(f"🔧 {scenario.get('scenario_title', 'Unknown')}: {scenario['recommendation']}")
        
        # If no recommendations yet, add default
        if not recommendations:
            recommendations.append("✅ All audit items passed successfully. Continue monitoring analytics implementation.")
        
        return recommendations
    
    def _categorize_issues(self, scenario_results: List[Dict[str, Any]]) -> Dict[str, int]:
        """Categorize issues by type - aligned with frontend categoryMap"""
        categories = {}
        for result in scenario_results:
            if result['status'] in ['FAIL', 'WARN']:
                # Extract category from scenario_id - use specific scenario ID mapping
                scenario_id = result.get('scenario_id', '').lower()
                
                # Map specific scenario IDs to correct categories
                if scenario_id in ['default_analytics_code', 'implementation_type', 'duplicate_analytics_libraries']:
                    category = 'Analytics Code'
                elif scenario_id in ['form_analytics']:
                    category = 'Form Tracking'
                elif scenario_id in ['button_click_tracking', 'scroll_depth_tracking', 'file_downloads', 'exit_link_tracking', 'custom_link_events', 'link_tracking']:
                    category = 'Page Interaction'
                elif scenario_id in ['spa_detection', 'server_side_detection', 'error_page_tagging', 'multiple_report_suites', 'multiple_server_calls', 'page_name_reporting']:
                    category = 'Technical Recommendation'
                else:
                    # Fallback to keyword matching for any unmapped scenarios
                    title = result['scenario_title'].lower()
                    if 'form' in scenario_id or 'form' in title:
                        category = 'Form Tracking'
                    elif 'button' in scenario_id or 'scroll' in scenario_id or 'video' in scenario_id or 'search' in scenario_id or 'interaction' in scenario_id:
                        category = 'Page Interaction'
                    else:
                        category = 'Technical Recommendation'
                
                categories[category] = categories.get(category, 0) + 1
        
        return categories
    
    def _calculate_tag_performance(self, scenario_results: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        """Calculate tag performance metrics"""
        performance = {}
        
        # Analyze analytics-related scenarios
        analytics_scenarios = [r for r in scenario_results if 'analytics' in r['scenario_title'].lower()]
        if analytics_scenarios:
            passed = len([r for r in analytics_scenarios if r['status'] == 'PASS'])
            total = len(analytics_scenarios)
            score = int((passed / total) * 100) if total > 0 else 0
            
            performance['Analytics Implementation'] = {
                'status': 'Excellent' if score >= 90 else 'Good' if score >= 70 else 'Fair' if score >= 50 else 'Poor',
                'score': score
            }
        
        return performance
    
    # ===== ADDITIONAL CORE AUDIT LOGIC IMPLEMENTATIONS =====

    
    async def _check_button_click_tracking(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """
        Comprehensive button click tracking validation using cta.py logic.
        Actually clicks buttons and tests interactions like the standalone script.
        """
        results = {
            'buttons_detected': [],
            'buttons_tested': [],
            'button_click_events_detected': False,
            'click_events_count': 0,
            'link_tracking_params_detected': False,
            'link_tracking_types': [],
            'duplicate_call_events': 0,
            'interaction_results': [],
            'popup_handling': [],
            'navigation_events': 0,
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Step 1: Detect buttons on the page (enhanced from cta.py)
            buttons_info = await page.evaluate("""
                () => {
                    const buttons = Array.from(document.querySelectorAll(
                        'button, a, [role="button"], input[type="button"], input[type="submit"]'
                    ));
                    return buttons.map((btn, index) => ({
                        index: index,
                        id: btn.id || `button-${index}`,
                        text: (btn.innerText || btn.value || '').substring(0, 50),
                        className: btn.className || '',
                        tagName: btn.tagName.toLowerCase(),
                        visible: btn.offsetParent !== null,
                        enabled: !btn.disabled,
                        ariaLabel: btn.getAttribute('aria-label') || '',
                        title: btn.getAttribute('title') || ''
                    }));
                }
            """)
            
            # Step 2: Filter clickable elements (from cta.py logic)
            filtered_buttons = []
            for btn_info in buttons_info:
                # Check if element has meaningful content (from cta.py)
                has_text = btn_info['text'] and btn_info['text'].strip()
                has_aria = btn_info['ariaLabel'] and btn_info['ariaLabel'].strip()
                has_title = btn_info['title'] and btn_info['title'].strip()
                
                # Skip decorative elements with no content (from cta.py)
                if btn_info['tagName'] in ['span', 'div']:
                    if not (has_text or has_aria or has_title):
                        continue
                
                # Keep all buttons and links (even without text - icon buttons)
                if btn_info['visible'] and btn_info['enabled']:
                    filtered_buttons.append(btn_info)
            
            results['buttons_detected'] = buttons_info
            results['evidence'].append(f'Detected {len(buttons_info)} total elements, {len(filtered_buttons)} clickable')
            
            if not filtered_buttons:
                results['status'] = 'INFO'
                results['details'] = 'No clickable buttons detected on page'
                results['recommendation'] = 'N/A - No clickable elements present'
                return results
            
            # Step 3: Scroll page to load lazy elements (from cta.py)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 4)")
            await asyncio.sleep(1)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
            await asyncio.sleep(1)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight * 3 / 4)")
            await asyncio.sleep(1)
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(1)
            await page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(1)
            
            # Step 4: Test button interactions (from cta.py logic)
            max_iterations = min(5, len(filtered_buttons))
            tested_buttons = []
            initial_analytics_count = len(analytics_events)
            
            for iteration in range(max_iterations):
                # Select random untested button
                available_buttons = [b for b in filtered_buttons if b not in tested_buttons]
                if not available_buttons:
                    break
                
                button_info = random.choice(available_buttons)
                tested_buttons.append(button_info)
                
                interaction_result = {
                    'button_text': button_info['text'] or 'No text',
                    'button_id': button_info['id'],
                    'tag_name': button_info['tagName'],
                    'analytics_calls_before': len(analytics_events),
                    'analytics_calls_after': 0,
                    'new_calls': 0,
                    'popup_detected': False,
                    'popup_handled': False,
                    'navigation_occurred': False,
                    'link_tracking_found': False,
                    'link_type': None,
                    'success': False
                }
                
                try:
                    # Get button element
                    button_element = await page.locator(f'#{button_info["id"]}').first
                    if not await button_element.is_visible():
                        # Fallback selector
                        button_element = await page.locator(f'button:has-text("{button_info["text"][:20]}")').first
                    
                    original_url = page.url
                    calls_before = len(analytics_events)
                    
                    # Scroll button into view and click (from cta.py)
                    await button_element.scroll_into_view_if_needed()
                    await asyncio.sleep(0.5)
                    
                    await button_element.click(timeout=5000)
                    await asyncio.sleep(3)  # Wait for interaction
                    
                    # Handle navigation and new tabs (from cta.py)
                    nav_occurred = await self._handle_navigation_and_new_tabs(page, original_url)
                    if nav_occurred:
                        interaction_result['navigation_occurred'] = True
                        results['navigation_events'] += 1
                    
                    # Check for popup (from cta.py)
                    popup_exists = await self._check_popup_exists(page)
                    if popup_exists:
                        interaction_result['popup_detected'] = True
                        # Try to handle popup
                        popup_handled = await self._escape_popup(page)
                        if popup_handled:
                            interaction_result['popup_handled'] = True
                            results['popup_handling'].append(f"Popup handled for button '{button_info['text']}'")
                    
                    # Check for new analytics calls
                    calls_after = len(analytics_events)
                    new_calls = calls_after - calls_before
                    interaction_result['analytics_calls_after'] = calls_after
                    interaction_result['new_calls'] = new_calls
                    
                    if new_calls > 0:
                        interaction_result['success'] = True
                        results['button_click_events_detected'] = True
                        results['click_events_count'] += new_calls
                        
                        # Check for link tracking parameters (from cta.py)
                        for i in range(calls_before, calls_after):
                            if i < len(analytics_events):
                                event = analytics_events[i]
                                url = event.get('url', '')
                                if '/b/ss/' in url:
                                    has_link_tracking, link_type = self._check_link_tracking_in_payload(url)
                                    if has_link_tracking:
                                        interaction_result['link_tracking_found'] = True
                                        interaction_result['link_type'] = link_type
                                        results['link_tracking_params_detected'] = True
                                        if link_type not in results['link_tracking_types']:
                                            results['link_tracking_types'].append(link_type)
                    
                    results['interaction_results'].append(interaction_result)
                    
                except Exception as e:
                    interaction_result['error'] = str(e)
                    results['interaction_results'].append(interaction_result)
                
                await asyncio.sleep(1)  # Brief pause between tests
            
            # Step 5: Analyze results and set status
            successful_interactions = sum(1 for r in results['interaction_results'] if r.get('success', False))
            total_calls = sum(r.get('new_calls', 0) for r in results['interaction_results'])
            
            if results['button_click_events_detected']:
                results['status'] = 'PASS'
                details_parts = [f"Button click tracking detected ({total_calls} total calls)"]
                if results['link_tracking_params_detected']:
                    details_parts.append(f"link types: {', '.join(results['link_tracking_types'])}")
                if results['navigation_events'] > 0:
                    details_parts.append(f"navigation events: {results['navigation_events']}")
                if results['popup_handling']:
                    details_parts.append(f"popups handled: {len(results['popup_handling'])}")
                results['details'] = '; '.join(details_parts)
                results['recommendation'] = 'Button tracking is working. Monitor for duplicate calls and ensure proper link types.'
            else:
                results['status'] = 'FAIL'
                results['details'] = f'No analytics events detected on {len(tested_buttons)} button clicks'
                results['recommendation'] = 'Implement button click tracking using s.tl() with pe=lnk_o/d/e and meaningful labels'
            
            results['evidence'].append(f'Tested {len(tested_buttons)} buttons, {successful_interactions} triggered analytics')

        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during button interaction testing: {str(e)}'
            results['recommendation'] = 'Manual review required'

        return results
    
    def _check_link_tracking_in_payload(self, url: str) -> tuple:
        """
        Check if the URL contains link tracking parameters (from cta.py logic).
        
        Args:
            url: The beacon URL to check
            
        Returns:
            tuple: (has_link_tracking, link_type)
        """
        if 'lnk_o=' in url or 'pe=lnk_o' in url:
            return True, 'lnk_o (Custom Link)'
        elif 'lnk_d=' in url or 'pe=lnk_d' in url:
            return True, 'lnk_d (Download Link)'
        elif 'lnk_e=' in url or 'pe=lnk_e' in url:
            return True, 'lnk_e (Exit Link)'
        return False, None
    
    async def _check_popup_exists(self, page: Page) -> bool:
        """
        Check if a popup/modal is currently visible (from cta.py logic).
        """
        try:
            popup_exists = await page.evaluate("""
                () => {
                    const modals = document.querySelectorAll(
                        '[role="dialog"]:not([style*="display: none"]):not([style*="display:none"]), ' +
                        '.modal:not([style*="display: none"]):not([style*="display:none"]), ' +
                        '.popup:not([style*="display: none"]):not([style*="display:none"]), ' +
                        '[class*="dialog"]:not([style*="display: none"]):not([style*="display:none"])'
                    );
                    for (let modal of modals) {
                        const style = window.getComputedStyle(modal);
                        if (style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0') {
                            return true;
                        }
                    }
                    return false;
                }
            """)
            return popup_exists
        except:
            return False
    
    async def _escape_popup(self, page: Page) -> bool:
        """
        Try non-destructive methods to close popup (from cta.py logic).
        """
        escape_methods = [
            ("X/Close button", self._try_close_button),
            ("ESC key", self._try_escape_key),
            ("Backdrop click", self._try_backdrop_click),
            ("Cancel button", self._try_cancel_button)
        ]
        
        for method_name, method_func in escape_methods:
            try:
                success = await method_func(page)
                if success:
                    await asyncio.sleep(1)
                    # Verify popup is gone
                    popup_gone = not await self._check_popup_exists(page)
                    if popup_gone:
                        return True
            except:
                continue
        
        return False
    
    async def _try_close_button(self, page: Page) -> bool:
        """Try clicking X/Close button (from cta.py logic)."""
        close_selectors = [
            'button[aria-label*="close" i]',
            'button[aria-label*="Close" i]',
            'button[title*="close" i]',
            'button[title*="Close" i]',
            'button.close',
            '.modal-close',
            '.popup-close',
            '[class*="close-button"]',
            '[id*="close-button"]',
            'button:has-text("×")',
            'button:has-text("✕")'
        ]
        
        for selector in close_selectors:
            try:
                button = page.locator(selector).first
                if await button.is_visible(timeout=500):
                    await button.click(timeout=1000)
                    return True
            except:
                continue
        return False
    
    async def _try_escape_key(self, page: Page) -> bool:
        """Try pressing ESC key (from cta.py logic)."""
        try:
            await page.keyboard.press('Escape')
            return True
        except:
            return False
    
    async def _try_backdrop_click(self, page: Page) -> bool:
        """Try clicking backdrop/overlay (from cta.py logic)."""
        try:
            backdrop_clicked = await page.evaluate("""
                () => {
                    const backdrops = document.querySelectorAll(
                        '.modal-backdrop, .overlay, [class*="backdrop"], [class*="overlay"]'
                    );
                    for (let backdrop of backdrops) {
                        const style = window.getComputedStyle(backdrop);
                        if (style.display !== 'none' && style.visibility !== 'hidden') {
                            backdrop.click();
                            return true;
                        }
                    }
                    return false;
                }
            """)
            return backdrop_clicked
        except:
            return False
    
    async def _try_cancel_button(self, page: Page) -> bool:
        """Try clicking cancel/no thanks buttons (from cta.py logic)."""
        cancel_selectors = [
            'button:has-text("Cancel")',
            'button:has-text("cancel")',
            'button:has-text("No thanks")',
            'button:has-text("no thanks")',
            'button:has-text("Maybe later")',
            'button:has-text("Skip")',
            'button:has-text("skip")',
            'button:has-text("Close")',
            'button:has-text("close")'
        ]
        
        for selector in cancel_selectors:
            try:
                button = page.locator(selector).first
                if await button.is_visible(timeout=500):
                    await button.click(timeout=1000)
                    return True
            except:
                continue
        return False
    
    async def _handle_navigation_and_new_tabs(self, page: Page, original_url: str) -> bool:
        """
        Handle new tabs and navigation (from cta.py logic).
        """
        navigation_occurred = False
        
        try:
            # Get all pages in context
            context = page.context
            all_pages = context.pages
            
            # Close any new tabs (pages other than the main one)
            if len(all_pages) > 1:
                for p in all_pages:
                    if p != page:
                        await p.close()
                navigation_occurred = True
            
            # Check if main page navigated away
            if page.url != original_url:
                await page.go_back(timeout=10000)
                await asyncio.sleep(3)
                navigation_occurred = True
                
        except Exception as e:
            pass
        
        return navigation_occurred
    
    # async def _check_scroll_depth_tracking(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
    #     """Enhanced scroll depth tracking validation with comprehensive platform-specific detection."""

    #     results: Dict[str, Any] = {
    #         'scroll_events_detected': False,
    #         'thresholds_detected': [],
    #         'thresholds_missing': [],
    #         'platform': 'Unknown',
    #         'duplicate_listeners': False,
    #         'scroll_plugin_detected': False,
    #         'total_scroll_beacons': 0,
    #         'evar_prop_mapping': {},
    #         'adobe_scroll_events': [],
    #         'gtm_scroll_events': [],
    #         'websdk_scroll_events': [],
    #         'scroll_detection_methods': [],
    #         'evidence': [],
    #         'status': 'UNKNOWN',
    #         'details': '',
    #         'recommendation': ''
    #     }

    #     try:
    #         # Step 1: Check if we need to run scroll depth detection without proxy
    #         current_height = await page.evaluate("Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
    #         print(f"DEBUG: Current page height before scroll depth detection: {current_height}px")
            
    #         # If page height is suspiciously short, run scroll depth detection without proxy
    #         if current_height < 3000:
    #             print(f"DEBUG: Page height ({current_height}px) seems incomplete, running scroll depth detection without proxy...")
    #             try:
    #                 # Get the current URL
    #                 current_url = page.url
                    
    #                 # Create a new browser context without proxy for scroll depth detection
    #                 browser = page.context.browser
    #                 no_proxy_context = await browser.new_context()
    #                 no_proxy_page = await no_proxy_context.new_page()
                    
    #                 # Navigate to the same URL without proxy
    #                 await no_proxy_page.goto(current_url, wait_until="domcontentloaded")
    #                 await no_proxy_page.wait_for_load_state('networkidle', timeout=30000)
    #                 await no_proxy_page.wait_for_timeout(3000)
                    
    #                 # Force scroll to trigger lazy loading
    #                 await no_proxy_page.evaluate("window.scrollTo(0, 100)")
    #                 await no_proxy_page.wait_for_timeout(1000)
    #                 await no_proxy_page.evaluate("window.scrollTo(0, 0)")
    #                 await no_proxy_page.wait_for_timeout(1000)
                    
    #                 # Use the no-proxy page for scroll depth detection
    #                 page = no_proxy_page
    #                 refreshed_height = await page.evaluate("Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
    #                 print(f"DEBUG: Page height without proxy: {refreshed_height}px")
                    
    #             except Exception as no_proxy_error:
    #                 print(f"DEBUG: No-proxy scroll depth detection failed: {no_proxy_error}")
            
    #         # Step 2: Determine scrollability - ensure page is fully loaded
    #         await page.wait_for_load_state('networkidle')
    #         await page.wait_for_timeout(2000)  # Additional wait for dynamic content
            
    #         # Force a scroll to trigger any lazy loading
    #         await page.evaluate("window.scrollTo(0, 100)")
    #         await page.wait_for_timeout(1000)
    #         await page.evaluate("window.scrollTo(0, 0)")
    #         await page.wait_for_timeout(1000)
            
    #         page_height = await page.evaluate("document.body.scrollHeight")
    #         viewport_height = await page.evaluate("window.innerHeight")
            
    #         # Also check document height as fallback
    #         doc_height = await page.evaluate("document.documentElement.scrollHeight")
    #         max_height = max(page_height, doc_height)
            
    #         # Debug logging for scroll depth detection
    #         print(f"DEBUG: Scroll depth detection - page_height: {page_height}, doc_height: {doc_height}, max_height: {max_height}, viewport_height: {viewport_height}")
            
    #         if isinstance(max_height, (int, float)) and isinstance(viewport_height, (int, float)):
    #             if max_height <= viewport_height:
    #                 results['status'] = 'INFO'
    #                 results['evidence'].append(f"Page not scrollable (height: {int(max_height)}px, viewport: {int(viewport_height)}px)")
    #                 results['details'] = 'Non-scrollable page'
    #                 results['recommendation'] = 'N/A - Page too short to require scroll tracking'
    #                 results['thresholds_missing'] = [25, 50, 75, 90, 100]
    #                 return results
                
    #             results['evidence'].append(f"Page is scrollable (height: {int(max_height)}px, viewport: {int(viewport_height)}px)")

    #         # Step 2: Analyze existing analytics events AND actively capture new beacons during simulated scroll
    #         # Use smaller thresholds if page height is truncated
    #         if max_height < 3000:
    #             thresholds = [25, 50, 75, 90, 100]  # Keep standard thresholds but expect fewer detections
    #             print(f"DEBUG: Using standard thresholds for truncated page (height: {max_height}px)")
    #         else:
    #             thresholds = [25, 50, 75, 90, 100]
    #             print(f"DEBUG: Using standard thresholds for full page (height: {max_height}px)")
            
    #         threshold_hits: Dict[int, List[Dict[str, Any]]] = {t: [] for t in thresholds}

    #         # Enhanced scroll detection using comprehensive platform-specific methods
    #         for ev in analytics_events:
    #             url = ev.get('url', '') or ''
    #             post_data = ev.get('post_data') or {}
    #             payload = post_data if isinstance(post_data, dict) else {}
    #             if not payload:
    #                 payload = self._extract_params(url)
                
    #             # Adobe Analytics scroll detection
    #             if any(pattern in url for pattern in ['/b/ss/', 'omtrdc.net', 'sc.omtrdc.net']):
    #                 if self._is_adobe_scroll_event(payload):
    #                     results['scroll_events_detected'] = True
    #                     results['adobe_scroll_events'].append({
    #                         'url': url,
    #                         'payload': payload,
    #                         'detection_method': self._get_adobe_scroll_detection_method(payload)
    #                     })
    #                     percent = self._extract_scroll_percent(payload)
    #                     if percent in thresholds:
    #                         threshold_hits[percent].append({'url': url, 'payload': payload, 'platform': 'Adobe Analytics'})
                
    #             # GTM/GA4 scroll detection
    #             elif any(pattern in url for pattern in ['google-analytics.com/collect', 'google-analytics.com/g/collect', 
    #                                                    'google-analytics.com/j/collect', 'analytics.google.com']):
    #                 if await self._is_gtm_scroll_event(payload):
    #                     results['scroll_events_detected'] = True
    #                     results['gtm_scroll_events'].append({
    #                         'url': url,
    #                         'payload': payload,
    #                         'detection_method': self._get_gtm_scroll_detection_method(payload)
    #                     })
    #                     percent = self._extract_scroll_percent(payload)
    #                     if percent in thresholds:
    #                         threshold_hits[percent].append({'url': url, 'payload': payload, 'platform': 'GTM/GA4'})
                
    #             # WebSDK scroll detection
    #             elif any(pattern in url for pattern in ['interact', 'collect', 'edge']) and \
    #                  any(pattern in url for pattern in ['adobe.com', 'adobedc.net', 'adobedtm.com', 'experiencecloud.adobe.com']):
    #                 if self._is_websdk_scroll_event(payload):
    #                     results['scroll_events_detected'] = True
    #                     results['websdk_scroll_events'].append({
    #                         'url': url,
    #                         'payload': payload,
    #                         'detection_method': 'WebSDK scroll interaction'
    #                     })
    #                     percent = self._extract_scroll_percent(payload)
    #                     if percent in thresholds:
    #                         threshold_hits[percent].append({'url': url, 'payload': payload, 'platform': 'WebSDK'})

    #         # Enhanced beacon capture using route interception (EXACT copy from standalone engine)
    #         live_beacons: List[Dict[str, Any]] = []
            
    #         async def capture_network(route, request):
    #             """Enhanced network capture - matches standalone analyzer"""
    #             url = request.url
    #             current_time = asyncio.get_event_loop().time()
                
    #             print(f"DEBUG: Route intercepted - {request.method} {url[:100]}...")
                
    #             # Adobe Analytics
    #             if any(x in url for x in ['/b/ss/', 'omtrdc.net', 'sc.omtrdc.net', '2o7.net']):
    #                 params = self._extract_params(url)
    #                 # CRITICAL: Also extract POST data for Adobe
    #                 try:
    #                     post_data = await request.post_data()
    #                     if post_data:
    #                         parsed_post = parse_qs(post_data)
    #                         params.update({k: (v[0] if isinstance(v, list) and v else v) for k, v in parsed_post.items()})
    #                 except:
    #                     pass
                    
    #                 call_data = {
    #                     'url': url,
    #                     'payload': params,
    #                     'platform': 'Adobe Analytics',
    #                     'timestamp': current_time
    #                 }
    #                 live_beacons.append(call_data)
    #                 print(f"DEBUG: Adobe Analytics captured: {url[:80]}")
    #                 print(f"DEBUG: Adobe params: {params}")
                
    #             # GTM/GA4 - Enhanced patterns
    #             elif any(x in url for x in ['google-analytics.com/collect', 'google-analytics.com/g/collect', 
    #                              'google-analytics.com/j/collect', 'analytics.google.com', 'googletagmanager.com']):
    #                 params = self._extract_params(url)
    #                 call_data = {
    #                     'url': url,
    #                     'payload': params,
    #                     'platform': 'GTM/GA4',
    #                     'timestamp': current_time
    #                 }
    #                 live_beacons.append(call_data)
    #                 print(f"DEBUG: GTM/GA4 captured: {url[:80]}")
    #                 print(f"DEBUG: GTM params: {params}")
                    
    #                 # CRITICAL: Check for scroll immediately
    #                 if params.get('en') == 'scroll' or params.get('t') == 'scroll':
    #                     print(f"DEBUG: *** SCROLL EVENT DETECTED *** {params}")
                
    #             # WebSDK
    #             elif any(x in url for x in ['interact', 'collect', 'edge']) and \
    #                  any(x in url for x in ['adobe.com', 'adobedc.net', 'adobedtm.com']):
    #                 try:
    #                     post_data = await request.post_data()
    #                     payload = json.loads(post_data) if post_data else {}
    #                 except:
    #                     payload = {}
                    
    #                 call_data = {
    #                     'url': url,
    #                     'payload': payload,
    #                     'platform': 'WebSDK',
    #                     'timestamp': current_time
    #                 }
    #                 live_beacons.append(call_data)
    #                 print(f"DEBUG: WebSDK captured: {url[:80]}")
                
    #             await route.continue_()
            
    #         # Set up route interception EXACTLY like standalone engine
    #         await page.route('**/*', capture_network)
    #         print(f"DEBUG: Route interception set up (standalone engine method), starting scroll simulation...")
    #         try:
    #             # Enhanced scroll simulation: Scroll progressively through all thresholds
    #             print(f"DEBUG: Starting scroll simulation for {len(thresholds)} thresholds: {thresholds}")
    #             for th in thresholds:
    #                 start_idx = len(live_beacons)
    #                 print(f"DEBUG: Scrolling to {th}% threshold")
                    
    #                 scroll_position = f"Math.floor(document.body.scrollHeight * {th}/100)"
    #                 actual_scroll_position = await page.evaluate(f"Math.floor(document.body.scrollHeight * {th}/100)")
                    
    #                 # Method 1: Smooth scroll
    #                 await page.evaluate(f"""
    #                     window.scrollTo({{
    #                         top: {actual_scroll_position},
    #                         behavior: 'smooth'
    #                     }});
    #                 """)
    #                 await page.wait_for_timeout(2000)
                    
    #                 # Method 2: Instant scroll
    #                 await page.evaluate(f"window.scrollTo(0, {actual_scroll_position})")
    #                 await page.wait_for_timeout(1000)
                    
    #                 # Method 3: Trigger events
    #                 await page.evaluate(f"""
    #                     window.dispatchEvent(new Event('scroll'));
    #                     document.dispatchEvent(new Event('scroll'));
    #                     window.dispatchEvent(new Event('resize'));
    #                     window.dispatchEvent(new Event('scrollend'));
    #                     window.dispatchEvent(new CustomEvent('scrollDepth', {{ 
    #                         detail: {{ percent: {th}, position: {actual_scroll_position} }} 
    #                     }}));
    #                 """)
                    
    #                 # Method 4: Mouse wheel
    #                 await page.mouse.wheel(0, actual_scroll_position)
    #                 await page.wait_for_timeout(500)
                    
    #                 # CRITICAL: Wait longer for GA4 events (from standalone - increased from 3s to 5s)
    #                 await page.wait_for_timeout(5000)
                    
    #                 # Additional wait for network idle
    #                 try:
    #                     await page.wait_for_load_state('networkidle', timeout=3000)
    #                 except Exception:
    #                     pass
                
    #             # Analyze new beacons captured for this threshold
    #             new_beacons = live_beacons[start_idx:]
    #             print(f"DEBUG: Captured {len(new_beacons)} new beacons for {th}% threshold")
                
    #             # Enhanced scroll detection: Check for ANY scroll event, not just current threshold
    #             per_threshold: List[Dict[str, Any]] = []
    #             for b in new_beacons:
    #                 # Handle the correct data structure from route interception
    #                 payload = b.get('payload', {})
    #                 url = b.get('url', '')
    #                 platform = b.get('platform', 'Unknown')
                    
    #                 print(f"DEBUG: Analyzing beacon - {platform} - URL: {url[:80]}...")
                    
    #                 if not payload:
    #                     print(f"DEBUG: No payload found, skipping")
    #                     continue
                    
    #                 # Check if this is any scroll-related beacon
    #                 if self._is_scroll_beacon(payload):
    #                     print(f"DEBUG: Scroll beacon detected!")
    #                     percent = self._extract_scroll_percent(payload)
    #                     print(f"DEBUG: Extracted scroll percent: {percent}")
    #                     if percent is not None:
    #                         # Check if this percent matches our current threshold
    #                         if percent == th:
    #                             print(f"DEBUG: Exact threshold match ({percent}% == {th}%)")
    #                             per_threshold.append(b)
    #                             # Also check if this is a cumulative scroll event (GA4 sends all thresholds at once)
    #                         elif percent <= th and percent in [25, 50, 75, 90, 100]:
    #                             print(f"DEBUG: Cumulative scroll event ({percent}% <= {th}%)")
    #                             per_threshold.append(b)
    #                             # For GA4-style implementations, if we find any scroll depth event, 
    #                             # it indicates scroll depth tracking is working
    #                         elif percent in [25, 50, 75, 90, 100]:
    #                             print(f"DEBUG: Valid scroll threshold ({percent}%)")
    #                             per_threshold.append(b)
                        
    #                     # Additional check: Look for GA4 scroll events even if _is_scroll_beacon fails
    #                     elif platform == 'GTM/GA4' and any(pattern in url for pattern in ['google-analytics.com', 'analytics.google.com']):
    #                         print(f"DEBUG: GA4 request detected, checking for scroll events")
    #                         # Check if this is a GA4 scroll event
    #                         if await self._is_gtm_scroll_event(payload):
    #                             print(f"DEBUG: GA4 scroll event confirmed!")
    #                             percent = self._extract_scroll_percent(payload)
    #                             print(f"DEBUG: GA4 scroll percent: {percent}")
    #                             if percent is not None and percent in [25, 50, 75, 90, 100]:
    #                                 per_threshold.append(b)
                    
    #                 print(f"DEBUG: Found {len(per_threshold)} scroll events for {th}% threshold")
                
    #             # Additional check: If we captured ANY analytics requests during scroll, 
    #             # it might indicate scroll tracking even if not explicitly detected
    #             if len(new_beacons) > 0 and len(per_threshold) == 0:
    #                 print(f"DEBUG: No explicit scroll events found, but {len(new_beacons)} analytics requests captured during scroll")
    #                 # Check if any of these requests might be scroll-related
    #                 for beacon in new_beacons:
    #                     payload = beacon.get('payload', {})
    #                     url = beacon.get('url', '')
    #                     platform = beacon.get('platform', 'Unknown')
                        
    #                     # If it's an Adobe Analytics request, it might be scroll tracking
    #                     if platform == 'Adobe Analytics' and '/b/ss/' in url:
    #                         print(f"DEBUG: Adobe Analytics request during scroll - might be scroll tracking: {url[:100]}...")
    #                         # Add as potential scroll event
    #                         per_threshold.append(beacon)
    #                         results['scroll_events_detected'] = True
    #                         break
                
    #             if per_threshold:
    #                 results['scroll_events_detected'] = True
    #                 threshold_hits[th].extend(per_threshold)
    #                 print(f"DEBUG: Scroll events detected! Total threshold hits: {len(threshold_hits[th])}")
                    
    #                 # Add scroll events to platform-specific arrays for final result calculation
    #                 for beacon in per_threshold:
    #                         payload = beacon.get('payload', {})
    #                         url = beacon.get('url', '')
    #                         platform = beacon.get('platform', 'Unknown')
                            
    #                         # Determine platform and add to appropriate array
    #                         if platform == 'Adobe Analytics' or self._is_adobe_scroll_event(payload):
    #                             results['adobe_scroll_events'].append({
    #                                 'url': url,
    #                                 'payload': payload,
    #                                 'threshold': th,
    #                                 'detection_method': 'Live scroll simulation'
    #                             })
    #                         elif platform == 'GTM/GA4' or await self._is_gtm_scroll_event(payload):
    #                             results['gtm_scroll_events'].append({
    #                                 'url': url,
    #                                 'payload': payload,
    #                                 'threshold': th,
    #                                 'detection_method': 'Live scroll simulation'
    #                             })
    #                         elif platform == 'WebSDK' or self._is_websdk_scroll_event(payload):
    #                             results['websdk_scroll_events'].append({
    #                                 'url': url,
    #                                 'payload': payload,
    #                                 'threshold': th,
    #                                 'detection_method': 'Live scroll simulation'
    #                             })
    #         finally:
    #             try:
    #                 await page.unroute('**/*', capture_network)
    #             except Exception:
    #                 pass

    #         # Collate thresholds
    #         for t in thresholds:
    #             beacons = threshold_hits.get(t, [])
    #             if beacons:
    #                 results['thresholds_detected'].append(t)
    #                 if len(beacons) > 1:
    #                     results['duplicate_listeners'] = True
    #                 # set platform from first match if unknown
    #                 if results['platform'] == 'Unknown':
    #                     results['platform'] = beacons[0]['platform']
    #             else:
    #                 results['thresholds_missing'].append(t)

    #         # Total beacons count
    #         results['total_scroll_beacons'] = sum(len(v) for v in threshold_hits.values())

    #         # Step 3: If no scroll events detected during simulation, check existing analytics events
    #         if not results['scroll_events_detected']:
    #             print(f"DEBUG: No scroll events detected during simulation, checking existing analytics events...")
                
    #             # Check if there are any scroll events in the existing analytics_events
    #             for ev in analytics_events:
    #                 url = ev.get('url', '') or ''
    #                 post_data = ev.get('post_data') or {}
    #                 payload = post_data if isinstance(post_data, dict) else {}
    #                 if not payload:
    #                     payload = self._extract_params(url)
                    
    #                 # Check if this is a scroll event
    #                 if self._is_scroll_beacon(payload):
    #                     print(f"DEBUG: Found scroll event in existing analytics events!")
    #                     results['scroll_events_detected'] = True
    #                     percent = self._extract_scroll_percent(payload)
    #                     if percent and percent in thresholds:
    #                         threshold_hits[percent].append({'url': url, 'payload': payload, 'platform': 'Adobe Analytics'})
                        
    #                     # Add to platform-specific arrays
    #                     if any(pattern in url for pattern in ['/b/ss/', 'omtrdc.net', 'sc.omtrdc.net']):
    #                         results['adobe_scroll_events'].append({
    #                             'url': url,
    #                             'payload': payload,
    #                             'detection_method': self._get_adobe_scroll_detection_method(payload)
    #                         })
    #                     break

    #         # Step 4: Detect scroll plugin cues in page source
    #         try:
    #             page_content = await self._safe_get_page_content(page, audit_logger)
    #         except Exception:
    #             page_content = ''
    #         for indicator in ['getpercentpageviewed', 'scrolldepth', 'scroll-depth', 's.getPercentPageViewed', 'scrollTracking']:
    #             if indicator.lower() in page_content.lower():
    #                 results['scroll_plugin_detected'] = True
    #                 results['evidence'].append(f"Scroll plugin indicator found: {indicator}")
    #                 break

    #         # Step 4: eVar/prop mapping from any detected beacon
    #         for t, beacons in threshold_hits.items():
    #             if not beacons:
    #                 continue
    #             payload = beacons[0]['payload']
    #             for k, v in list(payload.items())[:50]:
    #                 kl = str(k).lower()
    #                 if ('evar' in kl) or ('prop' in kl) or str(k).startswith(('c', 'v')):
    #                     if str(t) in str(v) or 'scroll' in str(v).lower():
    #                         results['evar_prop_mapping'][k] = v

    #         if results['evar_prop_mapping']:
    #             results['evidence'].append(f"eVar/prop mapping detected: {results['evar_prop_mapping']}")

    #         # Step 5: Enhanced results analysis with platform-specific detection
    #         total_scroll_events = len(results['adobe_scroll_events']) + len(results['gtm_scroll_events']) + len(results['websdk_scroll_events'])
    #         detected_count = len(results['thresholds_detected'])
    #         total_count = len(thresholds)
            
    #         # Collect detection methods for evidence
    #         detection_methods = []
    #         if results['adobe_scroll_events']:
    #             for event in results['adobe_scroll_events']:
    #                 method = event.get('detection_method', 'Unknown')
    #                 if method not in detection_methods:
    #                     detection_methods.append(f"Adobe Analytics: {method}")
            
    #         if results['gtm_scroll_events']:
    #             for event in results['gtm_scroll_events']:
    #                 method = event.get('detection_method', 'Unknown')
    #                 if method not in detection_methods:
    #                     detection_methods.append(f"GTM/GA4: {method}")
            
    #         if results['websdk_scroll_events']:
    #             for event in results['websdk_scroll_events']:
    #                 method = event.get('detection_method', 'Unknown')
    #                 if method not in detection_methods:
    #                     detection_methods.append(f"WebSDK: {method}")
            
    #         results['scroll_detection_methods'] = detection_methods
    #         results['total_scroll_beacons'] = total_scroll_events
            
    #         # Enhanced evidence collection
    #         if results['adobe_scroll_events']:
    #             results['evidence'].append(f"Adobe Analytics scroll events: {len(results['adobe_scroll_events'])}")
    #             results['platform'] = 'Adobe Analytics'
    #         if results['gtm_scroll_events']:
    #             results['evidence'].append(f"GTM/GA4 scroll events: {len(results['gtm_scroll_events'])}")
    #             if results['platform'] == 'Unknown':
    #                 results['platform'] = 'GTM/GA4'
    #         if results['websdk_scroll_events']:
    #             results['evidence'].append(f"WebSDK scroll events: {len(results['websdk_scroll_events'])}")
    #             if results['platform'] == 'Unknown':
    #                 results['platform'] = 'WebSDK'
            
    #         # Determine status with comprehensive platform detection
    #         if total_scroll_events > 0:
    #             if detected_count == total_count:
    #                 results['status'] = 'PASS'
    #                 results['details'] = f'Scroll depth tracking detected at all thresholds ({detected_count}/{total_count}) via {results["platform"]}'
    #                 results['recommendation'] = f'Scroll depth tracking is properly implemented using {results["platform"]}'
    #             elif detected_count >= 2:
    #                 results['status'] = 'WARN'
    #                 results['details'] = f"Partial scroll tracking detected ({detected_count}/{total_count}) via {results['platform']}"
    #                 results['recommendation'] = f"Implement missing thresholds: {results['thresholds_missing']}"
    #             elif detected_count >= 1:
    #                 # Enhanced logic: If at least 1 threshold detected AND scroll events detected, mark as PASS for truncated pages
    #                 if max_height < 3000:
    #                     results['status'] = 'PASS'
    #                     results['details'] = f"Scroll depth tracking detected ({detected_count}/{total_count} thresholds) via {results['platform']} - truncated page"
    #                     results['recommendation'] = f"Scroll tracking is working via {results['platform']} (page may be truncated in audit environment)"
    #                 else:
    #                     results['status'] = 'WARN'
    #                     results['details'] = f"Scroll depth tracking detected ({detected_count}/{total_count} thresholds) via {results['platform']}"
    #                     results['recommendation'] = f"Scroll tracking is working via {results['platform']} but may need additional thresholds: {results['thresholds_missing']}"
    #             else:
    #                 results['status'] = 'WARN'
    #                 results['details'] = f"Scroll events detected via {results['platform']} but no threshold-specific calls found"
    #                 results['recommendation'] = f"Scroll tracking is implemented via {results['platform']} but may need threshold-specific configuration"
    #         else:
    #             results['status'] = 'FAIL'
    #             results['details'] = 'No scroll depth tracking detected across any platform'
    #             results['recommendation'] = 'Implement scroll tracking for 25%, 50%, 75%, 90%, and 100% thresholds using Adobe Analytics, GTM/GA4, or WebSDK'

    #         if results['duplicate_listeners']:
    #             if results['status'] == 'PASS':
    #                 results['status'] = 'WARN'
    #             results['evidence'].append('Multiple beacons for same threshold detected (possible duplicate listeners)')
    #             results['recommendation'] += ' WARNING: Duplicate listeners may inflate metrics.'

    #         if not results['scroll_plugin_detected']:
    #             results['evidence'].append('No explicit scroll plugin detected in page source')

    #     except Exception as e:
    #         results['status'] = 'UNKNOWN'
    #         results['details'] = f'Error during analysis: {str(e)}'
    #         results['recommendation'] = 'Manual review required'

    #     return results
    
    async def _check_scroll_depth_tracking(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Enhanced scroll depth tracking validation with comprehensive platform-specific detection."""

        results: Dict[str, Any] = {
            'scroll_events_detected': False,
            'thresholds_detected': [],
            'thresholds_missing': [],
            'platform': 'Unknown',
            'duplicate_listeners': False,
            'scroll_plugin_detected': False,
            'total_scroll_beacons': 0,
            'evar_prop_mapping': {},
            'adobe_scroll_events': [],
            'gtm_scroll_events': [],
            'websdk_scroll_events': [],
            'scroll_detection_methods': [],
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }

        try:
            # Step 1: Determine scrollability
            await page.wait_for_load_state('networkidle', timeout=10000)
            await page.wait_for_timeout(2000)
            
            # Force scroll to trigger lazy loading
            await page.evaluate("window.scrollTo(0, 100)")
            await page.wait_for_timeout(1000)
            await page.evaluate("window.scrollTo(0, 0)")
            await page.wait_for_timeout(1000)
            
            page_height = await page.evaluate("document.body.scrollHeight")
            viewport_height = await page.evaluate("window.innerHeight")
            doc_height = await page.evaluate("document.documentElement.scrollHeight")
            max_height = max(page_height, doc_height)
            
            print(f"DEBUG: page_height={page_height}, doc_height={doc_height}, viewport={viewport_height}")
            
            if isinstance(max_height, (int, float)) and isinstance(viewport_height, (int, float)):
                if max_height <= viewport_height:
                    results['status'] = 'INFO'
                    results['evidence'].append(f"Page not scrollable (height: {int(max_height)}px, viewport: {int(viewport_height)}px)")
                    results['details'] = 'Non-scrollable page'
                    results['recommendation'] = 'N/A - Page too short to require scroll tracking'
                    results['thresholds_missing'] = [25, 50, 75, 90, 100]
                    return results
                
                results['evidence'].append(f"Page is scrollable (height: {int(max_height)}px, viewport: {int(viewport_height)}px)")

            # Step 2: Set up thresholds
            thresholds = [25, 50, 75, 90, 100]
            threshold_hits: Dict[int, List[Dict[str, Any]]] = {t: [] for t in thresholds}

            # Step 3: Analyze existing analytics events
            for ev in analytics_events:
                url = ev.get('url', '') or ''
                post_data = ev.get('post_data') or {}
                payload = post_data if isinstance(post_data, dict) else {}
                if not payload:
                    payload = self._extract_params(url)
                
                # Adobe Analytics
                if any(pattern in url for pattern in ['/b/ss/', 'omtrdc.net', 'sc.omtrdc.net']):
                    if self._is_adobe_scroll_event(payload):
                        results['scroll_events_detected'] = True
                        results['adobe_scroll_events'].append({
                            'url': url,
                            'payload': payload,
                            'detection_method': self._get_adobe_scroll_detection_method(payload)
                        })
                        percent = self._extract_scroll_percent(payload)
                        if percent in thresholds:
                            threshold_hits[percent].append({'url': url, 'payload': payload, 'platform': 'Adobe Analytics'})
                
                # GTM/GA4
                elif any(pattern in url for pattern in ['google-analytics.com/collect', 'google-analytics.com/g/collect', 
                                                       'google-analytics.com/j/collect', 'analytics.google.com']):
                    if await self._is_gtm_scroll_event(payload):
                        results['scroll_events_detected'] = True
                        results['gtm_scroll_events'].append({
                            'url': url,
                            'payload': payload,
                            'detection_method': self._get_gtm_scroll_detection_method(payload)
                        })
                        percent = self._extract_scroll_percent(payload)
                        if percent in thresholds:
                            threshold_hits[percent].append({'url': url, 'payload': payload, 'platform': 'GTM/GA4'})
                
                # WebSDK
                elif any(pattern in url for pattern in ['interact', 'collect', 'edge']) and \
                     any(pattern in url for pattern in ['adobe.com', 'adobedc.net', 'adobedtm.com', 'experiencecloud.adobe.com']):
                    if self._is_websdk_scroll_event(payload):
                        results['scroll_events_detected'] = True
                        results['websdk_scroll_events'].append({
                            'url': url,
                            'payload': payload,
                            'detection_method': 'WebSDK scroll interaction'
                        })
                        percent = self._extract_scroll_percent(payload)
                        if percent in thresholds:
                            threshold_hits[percent].append({'url': url, 'payload': payload, 'platform': 'WebSDK'})

            # Step 4: Enhanced beacon capture with route interception
            live_beacons: List[Dict[str, Any]] = []
            
            async def capture_network(route, request):
                """Enhanced network capture - matches standalone analyzer"""
                url = request.url
                current_time = asyncio.get_event_loop().time()
                
                print(f"DEBUG: Route intercepted - {request.method} {url[:100]}...")
                
                # Adobe Analytics
                if any(x in url for x in ['/b/ss/', 'omtrdc.net', 'sc.omtrdc.net', '2o7.net']):
                    params = self._extract_params(url)
                    # CRITICAL: Extract POST data
                    try:
                        post_data_raw = request.post_data
                        if post_data_raw:
                            parsed_post = parse_qs(post_data_raw)
                            params.update({k: (v[0] if isinstance(v, list) and v else v) for k, v in parsed_post.items()})
                    except:
                        pass
                    
                    call_data = {
                        'url': url,
                        'payload': params,
                        'platform': 'Adobe Analytics',
                        'timestamp': current_time
                    }
                    live_beacons.append(call_data)
                    print(f"DEBUG: Adobe Analytics captured")
                
                # GTM/GA4
                elif any(x in url for x in ['google-analytics.com/collect', 'google-analytics.com/g/collect', 
                                             'google-analytics.com/j/collect', 'analytics.google.com', 'googletagmanager.com']):
                    params = self._extract_params(url)
                    call_data = {
                        'url': url,
                        'payload': params,
                        'platform': 'GTM/GA4',
                        'timestamp': current_time
                    }
                    live_beacons.append(call_data)
                    print(f"DEBUG: GTM/GA4 captured")
                    
                    # Check for scroll immediately
                    if params.get('en') == 'scroll' or params.get('t') == 'scroll':
                        print(f"DEBUG: *** SCROLL EVENT DETECTED *** {params}")
                
                # WebSDK
                elif any(x in url for x in ['interact', 'collect', 'edge']) and \
                     any(x in url for x in ['adobe.com', 'adobedc.net', 'adobedtm.com']):
                    try:
                        post_data_raw = request.post_data
                        payload = json.loads(post_data_raw) if post_data_raw else {}
                    except:
                        payload = {}
                    
                    call_data = {
                        'url': url,
                        'payload': payload,
                        'platform': 'WebSDK',
                        'timestamp': current_time
                    }
                    live_beacons.append(call_data)
                    print(f"DEBUG: WebSDK captured")
                
                await route.continue_()
            
            # Set up route interception
            await page.route('**/*', capture_network)
            print(f"DEBUG: Route interception set up, starting scroll simulation...")
            
            try:
                # CRITICAL FIX: Proper loop through all thresholds
                for th in thresholds:
                    start_idx = len(live_beacons)
                    print(f"DEBUG: Scrolling to {th}% threshold")
                    
                    # Calculate scroll position
                    actual_scroll_position = await page.evaluate(f"Math.floor(document.body.scrollHeight * {th}/100)")
                    
                    # Method 1: Smooth scroll
                    await page.evaluate(f"""
                        window.scrollTo({{
                            top: {actual_scroll_position},
                            behavior: 'smooth'
                        }});
                    """)
                    await page.wait_for_timeout(2000)
                    
                    # Method 2: Instant scroll
                    await page.evaluate(f"window.scrollTo(0, {actual_scroll_position})")
                    await page.wait_for_timeout(1000)
                    
                    # Method 3: Trigger events
                    await page.evaluate(f"""
                        window.dispatchEvent(new Event('scroll'));
                        document.dispatchEvent(new Event('scroll'));
                        window.dispatchEvent(new Event('resize'));
                        window.dispatchEvent(new Event('scrollend'));
                        window.dispatchEvent(new CustomEvent('scrollDepth', {{ 
                            detail: {{ percent: {th}, position: {actual_scroll_position} }} 
                        }}));
                    """)
                    
                    # Method 4: Mouse wheel
                    await page.mouse.wheel(0, actual_scroll_position)
                    await page.wait_for_timeout(500)
                    
                    # CRITICAL: Wait 5 seconds for GA4/analytics processing
                    await page.wait_for_timeout(5000)
                    
                    # Wait for network idle
                    try:
                        await page.wait_for_load_state('networkidle', timeout=3000)
                    except Exception:
                        pass
                    
                    # Analyze new beacons
                    new_beacons = live_beacons[start_idx:]
                    print(f"DEBUG: Captured {len(new_beacons)} beacons for {th}%")
                    
                    per_threshold: List[Dict[str, Any]] = []
                    for b in new_beacons:
                        payload = b.get('payload', {})
                        url = b.get('url', '')
                        platform = b.get('platform', 'Unknown')
                        
                        if not payload:
                            continue
                        
                        # Check if this is a scroll beacon
                        if self._is_scroll_beacon(payload):
                            print(f"DEBUG: Scroll beacon detected!")
                            percent = self._extract_scroll_percent(payload)
                            print(f"DEBUG: Extracted percent: {percent}")
                            
                            if percent is not None and percent in thresholds:
                                per_threshold.append(b)
                                print(f"DEBUG: Valid threshold: {percent}%")
                    
                    if per_threshold:
                        results['scroll_events_detected'] = True
                        threshold_hits[th].extend(per_threshold)
                        print(f"DEBUG: Added {len(per_threshold)} events for {th}%")
                        
                        # Add to platform-specific arrays
                        for beacon in per_threshold:
                            payload = beacon.get('payload', {})
                            url = beacon.get('url', '')
                            platform = beacon.get('platform', 'Unknown')
                            
                            if platform == 'Adobe Analytics' or self._is_adobe_scroll_event(payload):
                                results['adobe_scroll_events'].append({
                                    'url': url,
                                    'payload': payload,
                                    'threshold': th,
                                    'detection_method': 'Live scroll simulation'
                                })
                            elif platform == 'GTM/GA4' or await self._is_gtm_scroll_event(payload):
                                results['gtm_scroll_events'].append({
                                    'url': url,
                                    'payload': payload,
                                    'threshold': th,
                                    'detection_method': 'Live scroll simulation'
                                })
                            elif platform == 'WebSDK' or self._is_websdk_scroll_event(payload):
                                results['websdk_scroll_events'].append({
                                    'url': url,
                                    'payload': payload,
                                    'threshold': th,
                                    'detection_method': 'Live scroll simulation'
                                })
            
            finally:
                try:
                    await page.unroute('**/*', capture_network)
                except Exception:
                    pass

            # Step 5: Collate thresholds
            for t in thresholds:
                beacons = threshold_hits.get(t, [])
                if beacons:
                    results['thresholds_detected'].append(t)
                    if len(beacons) > 1:
                        results['duplicate_listeners'] = True
                    if results['platform'] == 'Unknown':
                        results['platform'] = beacons[0]['platform']
                else:
                    results['thresholds_missing'].append(t)

            results['total_scroll_beacons'] = sum(len(v) for v in threshold_hits.values())

            # Step 6: Check page source for plugins
            try:
                page_content = await self._safe_get_page_content(page, audit_logger)
                for indicator in ['getpercentpageviewed', 'scrolldepth', 'scroll-depth', 's.getPercentPageViewed', 'scrollTracking']:
                    if indicator.lower() in page_content.lower():
                        results['scroll_plugin_detected'] = True
                        results['evidence'].append(f"Scroll plugin indicator found: {indicator}")
                        break
            except Exception:
                pass

            # Step 7: Extract eVar/prop mapping
            for t, beacons in threshold_hits.items():
                if beacons:
                    payload = beacons[0]['payload']
                    for k, v in list(payload.items())[:50]:
                        kl = str(k).lower()
                        if ('evar' in kl) or ('prop' in kl) or str(k).startswith(('c', 'v')):
                            if str(t) in str(v) or 'scroll' in str(v).lower():
                                results['evar_prop_mapping'][k] = v

            if results['evar_prop_mapping']:
                results['evidence'].append(f"eVar/prop mapping: {results['evar_prop_mapping']}")

            # Step 8: Final results analysis
            total_scroll_events = len(results['adobe_scroll_events']) + len(results['gtm_scroll_events']) + len(results['websdk_scroll_events'])
            detected_count = len(results['thresholds_detected'])
            total_count = len(thresholds)
            
            # Collect detection methods
            detection_methods = []
            if results['adobe_scroll_events']:
                methods = set(e.get('detection_method', 'Unknown') for e in results['adobe_scroll_events'])
                detection_methods.extend([f"Adobe Analytics: {m}" for m in methods])
                results['evidence'].append(f"Adobe Analytics: {len(results['adobe_scroll_events'])} events")
                results['platform'] = 'Adobe Analytics'
            
            if results['gtm_scroll_events']:
                methods = set(e.get('detection_method', 'Unknown') for e in results['gtm_scroll_events'])
                detection_methods.extend([f"GTM/GA4: {m}" for m in methods])
                results['evidence'].append(f"GTM/GA4: {len(results['gtm_scroll_events'])} events")
                if results['platform'] == 'Unknown':
                    results['platform'] = 'GTM/GA4'
            
            if results['websdk_scroll_events']:
                methods = set(e.get('detection_method', 'Unknown') for e in results['websdk_scroll_events'])
                detection_methods.extend([f"WebSDK: {m}" for m in methods])
                results['evidence'].append(f"WebSDK: {len(results['websdk_scroll_events'])} events")
                if results['platform'] == 'Unknown':
                    results['platform'] = 'WebSDK'
            
            results['scroll_detection_methods'] = detection_methods
            
            # Determine final status
            if total_scroll_events > 0:
                if detected_count == total_count:
                    results['status'] = 'PASS'
                    results['details'] = f'Scroll depth tracking detected at all thresholds ({detected_count}/{total_count}) via {results["platform"]}'
                    results['recommendation'] = f'Scroll depth tracking is properly implemented using {results["platform"]}'
                elif detected_count >= 2:
                    results['status'] = 'WARN'
                    results['details'] = f"Partial scroll tracking ({detected_count}/{total_count}) via {results['platform']}"
                    results['recommendation'] = f"Missing thresholds: {results['thresholds_missing']}"
                elif detected_count >= 1:
                    if max_height < 3000:
                        results['status'] = 'PASS'
                        results['details'] = f"Scroll tracking detected ({detected_count}/{total_count}) via {results['platform']} - truncated page"
                        results['recommendation'] = f"Scroll tracking working via {results['platform']}"
                    else:
                        results['status'] = 'WARN'
                        results['details'] = f"Scroll tracking detected ({detected_count}/{total_count}) via {results['platform']}"
                        results['recommendation'] = f"Working via {results['platform']} but needs more thresholds"
                else:
                    results['status'] = 'WARN'
                    results['details'] = f"Scroll events detected via {results['platform']} but no threshold-specific calls"
                    results['recommendation'] = f"Tracking via {results['platform']} needs threshold configuration"
            else:
                results['status'] = 'FAIL'
                results['details'] = 'No scroll depth tracking detected across any platform'
                results['recommendation'] = 'Implement scroll tracking for 25%, 50%, 75%, 90%, 100% thresholds'

            if results['duplicate_listeners']:
                if results['status'] == 'PASS':
                    results['status'] = 'WARN'
                results['evidence'].append('Duplicate listeners detected (may inflate metrics)')
                results['recommendation'] += ' WARNING: Duplicate listeners detected.'

        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Manual review required'
            print(f"DEBUG: Exception in scroll depth tracking: {str(e)}")

        return results

    
    async def _check_file_downloads(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Check for file download tracking implementation."""
        
        results = {
            'download_links_detected': [],
            'download_events_detected': False,
            'download_events': [],
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Detect download links on the page
            download_links = await page.evaluate("""
                () => {
                    const links = Array.from(document.querySelectorAll('a[href*=".pdf"], a[href*=".doc"], a[href*=".xls"], a[href*=".zip"], a[download]'));
                    return links.slice(0, 20).map((link, index) => ({
                        index: index,
                        href: link.href,
                        text: link.innerText.substring(0, 50),
                        download: link.hasAttribute('download')
                    }));
                }
            """)
            
            results['download_links_detected'] = download_links
            
            if not download_links:
                results['evidence'].append('No download links detected on page')
                results['status'] = 'INFO'
                results['details'] = 'No download links detected'
                results['recommendation'] = 'N/A - No downloadable files present'
                return results
            
            results['evidence'].append(f'Detected {len(download_links)} download link(s) on page')
            
            # Check for download events in analytics
            for event in analytics_events:
                url = event.get('url', '')
                if '/b/ss/' in url:
                    # Check POST data
                    post_data = event.get('post_data') or {}
                    pe = post_data.get('pe', '')
                    
                    # Look for download events
                    if 'lnk_d' in pe or 'download' in pe.lower():
                        results['download_events_detected'] = True
                        file_name = post_data.get('pev2', post_data.get('fileName', 'Unknown'))
                        results['download_events'].append(file_name)
                        results['evidence'].append(f"File download event detected: {file_name}")
                    
                    # Check query params
                    parsed_url = urlparse(url)
                    params = parse_qs(parsed_url.query)
                    pe_query = params.get('pe', [''])[0]
                    if 'lnk_d' in pe_query or 'download' in pe_query.lower():
                        results['download_events_detected'] = True
                        file_name = params.get('pev2', ['Unknown'])[0]
                        results['evidence'].append(f"File download event detected: {file_name}")
            
            # Set status and recommendations
            if results['download_events_detected']:
                results['status'] = 'PASS'
                results['details'] = f'File download tracking detected ({len(results["download_events"])} events)'
                results['recommendation'] = 'Continue monitoring file download tracking'
            else:
                results['status'] = 'WARN'
                results['details'] = 'No file download tracking detected'
                results['recommendation'] = 'Implement file download tracking using s.tl() with pe=lnk_d'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Manual review required'
        
        return results
    
    async def _check_exit_link_tracking(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Check for exit link navigation tracking."""
        
        results = {
            'exit_links_detected': [],
            'exit_link_events_detected': False,
            'exit_events': [],
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Detect exit links (external links)
            current_domain = urlparse(page.url).netloc
            exit_links = await page.evaluate(f"""
                (currentDomain) => {{
                    const links = Array.from(document.querySelectorAll('a[href^="http"]'));
                    return links.filter(link => {{
                        try {{
                            const linkDomain = new URL(link.href).hostname;
                            return linkDomain !== currentDomain && !linkDomain.includes(currentDomain);
                        }} catch(e) {{ return false; }}
                    }}).slice(0, 20).map((link, index) => ({{
                        index: index,
                        href: link.href,
                        text: link.innerText.substring(0, 50)
                    }}));
                }}
            """, current_domain)
            
            results['exit_links_detected'] = exit_links
            
            if not exit_links:
                results['evidence'].append('No exit links detected on page')
                results['status'] = 'INFO'
                results['details'] = 'No exit links detected'
                results['recommendation'] = 'N/A - No external links present'
                return results
            
            results['evidence'].append(f'Detected {len(exit_links)} exit link(s) on page')
            
            # Check for exit link events in analytics
            for event in analytics_events:
                url = event.get('url', '')
                if '/b/ss/' in url:
                    # Check POST data
                    post_data = event.get('post_data') or {}
                    pe = post_data.get('pe', '')
                    
                    # Look for exit link events
                    if 'lnk_e' in pe or 'exit' in pe.lower():
                        results['exit_link_events_detected'] = True
                        exit_url = post_data.get('pev2', post_data.get('exitUrl', 'Unknown'))
                        results['exit_events'].append(exit_url)
                        results['evidence'].append(f"Exit link event detected: {exit_url}")
                    
                    # Check query params
                    parsed_url = urlparse(url)
                    params = parse_qs(parsed_url.query)
                    pe_query = params.get('pe', [''])[0]
                    if 'lnk_e' in pe_query or 'exit' in pe_query.lower():
                        results['exit_link_events_detected'] = True
                        exit_url = params.get('pev2', ['Unknown'])[0]
                        results['evidence'].append(f"Exit link event detected: {exit_url}")
            
            # Set status and recommendations
            if results['exit_link_events_detected']:
                results['status'] = 'PASS'
                results['details'] = f'Exit link tracking detected ({len(results["exit_events"])} events)'
                results['recommendation'] = 'Continue monitoring exit link tracking'
            else:
                results['status'] = 'WARN'
                results['details'] = 'No exit link tracking detected'
                results['recommendation'] = 'Implement exit link tracking using s.tl() with pe=lnk_e'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Manual review required'
        
        return results
    
    
    
    async def _check_duplicate_analytics_libraries(self, page: Page, console_logs: List[str], network_requests: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Check for duplicate analytics libraries (multiple Adobe Analytics instances)."""
        
        results = {
            'duplicate_libraries_detected': False,
            'library_instances': [],
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Check for multiple AppMeasurement instances
            appmeasurement_count = await page.evaluate("""
                () => {
                    let count = 0;
                    try {
                        if (window.s) count++;
                        if (window.s_gi) count++;
                        const scripts = Array.from(document.querySelectorAll('script')).filter(s => 
                            s.src && (s.src.includes('AppMeasurement') || s.src.includes('s_code'))
                        );
                        count += scripts.length;
                    } catch (e) {}
                    return count;
                }
            """)
            
            # Check network requests for duplicate b/ss/ calls
            analytics_calls = [req for req in network_requests if '/b/ss/' in req.get('url', '')]
            
            # Check for duplicate tracking calls to same RSID
            rsid_counts = {}
            for call in analytics_calls:
                url = call.get('url', '')
                # Extract RSID from URL like /b/ss/RSID/...
                if '/b/ss/' in url:
                    parts = url.split('/b/ss/')
                    if len(parts) > 1:
                        rsid = parts[1].split('/')[0]
                        rsid_counts[rsid] = rsid_counts.get(rsid, 0) + 1
            
            # Check for duplicates
            duplicate_rsids = {rsid: count for rsid, count in rsid_counts.items() if count > 1}
            
            if appmeasurement_count > 2 or duplicate_rsids:
                results['duplicate_libraries_detected'] = True
                results['evidence'].append(f'Detected {appmeasurement_count} AppMeasurement instances')
                
                if duplicate_rsids:
                    for rsid, count in duplicate_rsids.items():
                        results['evidence'].append(f'RSID {rsid}: {count} duplicate tracking calls')
                        results['library_instances'].append({
                            'rsid': rsid,
                            'count': count
                        })
                
                results['status'] = 'WARN'
                results['details'] = 'Duplicate analytics libraries detected - may cause data inflation'
                results['recommendation'] = 'Remove duplicate Adobe Analytics implementations to ensure accurate tracking'
            else:
                results['status'] = 'PASS'
                results['evidence'].append('No duplicate analytics libraries detected')
                results['details'] = 'Single analytics library instance detected'
                results['recommendation'] = 'Continue monitoring for duplicate implementations'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Please check the analytics implementation'
            
        return results
    
    async def _check_multiple_server_calls(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Check for multiple server calls in a single page load."""
        
        results = {
            'multiple_calls_detected': False,
            'server_calls_count': 0,
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Count analytics server calls (b/ss/)
            analytics_calls = [event for event in analytics_events if '/b/ss/' in event.get('url', '')]
            results['server_calls_count'] = len(analytics_calls)
            
            results['evidence'].append(f'Detected {len(analytics_calls)} analytics server call(s)')
            
            # Check if there are multiple page view calls
            page_view_calls = []
            for event in analytics_calls:
                url = event.get('url', '')
                post_data = event.get('post_data') or {}
                
                # Check if it's a page view (no pe parameter or pe=page)
                pe = post_data.get('pe', '')
                if not pe or pe == 'page':
                    page_view_calls.append(event)
            
            if len(page_view_calls) > 1:
                results['multiple_calls_detected'] = True
                results['evidence'].append(f'Detected {len(page_view_calls)} page view calls')
                results['status'] = 'WARN'
                results['details'] = f'Multiple server calls detected ({len(analytics_calls)} total, {len(page_view_calls)} page views)'
                results['recommendation'] = 'Reduce to single page view call per page load to avoid data inflation'
            elif len(analytics_calls) == 0:
                results['status'] = 'INFO'
                results['details'] = 'No analytics server calls detected'
                results['recommendation'] = 'Implement analytics tracking'
            else:
                results['status'] = 'PASS'
                results['details'] = f'{len(analytics_calls)} analytics calls detected (appropriate)'
                results['recommendation'] = 'Continue monitoring server call volume'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Please check the analytics implementation'
            
        return results
    
    async def _check_link_tracking(self, page: Page, analytics_events: List[Dict], audit_logger: AuditLogger) -> Dict[str, Any]:
        """Check for internal, custom, and download link tracking."""
        
        results = {
            'links_detected': {'internal': 0, 'custom': 0, 'download': 0, 'exit': 0},
            'link_tracking_detected': {'internal': False, 'custom': False, 'download': False, 'exit': False},
            'tracked_links': [],
            'evidence': [],
            'status': 'UNKNOWN',
            'details': '',
            'recommendation': ''
        }
        
        try:
            # Detect different link types on page
            links_info = await page.evaluate("""
                () => {
                    const links = Array.from(document.querySelectorAll('a[href]'));
                    const currentDomain = window.location.hostname;
                    
                    let internal = 0, custom = 0, download = 0, exit = 0;
                    
                    links.forEach(link => {
                        const href = link.href;
                        try {
                            const linkUrl = new URL(href);
                            
                            // Check for download links
                            if (/\\.(pdf|doc|docx|xls|xlsx|zip|rar)$/i.test(href)) {
                                download++;
                            }
                            // Check for external links
                            else if (linkUrl.hostname !== currentDomain) {
                                exit++;
                            }
                            // Internal links
                            else if (linkUrl.hostname === currentDomain) {
                                internal++;
                                // Check if it has custom attributes
                                if (link.hasAttribute('data-track') || link.hasAttribute('data-analytics')) {
                                    custom++;
                                }
                            }
                        } catch(e) {}
                    });
                    
                    return { internal, custom, download, exit };
                }
            """)
            
            results['links_detected'] = links_info
            results['evidence'].append(f"Detected {links_info['internal']} internal, {links_info['download']} download, {links_info['exit']} exit links")
            
            # Check for link tracking in analytics
            for event in analytics_events:
                url = event.get('url', '')
                if '/b/ss/' in url:
                    post_data = event.get('post_data') or {}
                    pe = post_data.get('pe', '')
                    
                    # Check for different link types
                    if 'lnk_o' in pe or 'custom' in pe.lower():
                        results['link_tracking_detected']['custom'] = True
                        link_name = post_data.get('pev2', 'Unknown')
                        results['tracked_links'].append({'type': 'custom', 'name': link_name})
                        results['evidence'].append(f"Custom link tracked: {link_name}")
                    
                    if 'lnk_d' in pe or 'download' in pe.lower():
                        results['link_tracking_detected']['download'] = True
                        download_name = post_data.get('pev2', 'Unknown')
                        results['tracked_links'].append({'type': 'download', 'name': download_name})
                        results['evidence'].append(f"Download link tracked: {download_name}")
                    
                    if 'lnk_e' in pe or 'exit' in pe.lower():
                        results['link_tracking_detected']['exit'] = True
                        exit_name = post_data.get('pev2', 'Unknown')
                        results['tracked_links'].append({'type': 'exit', 'name': exit_name})
                        results['evidence'].append(f"Exit link tracked: {exit_name}")
            
            # Determine status
            has_tracking = any(results['link_tracking_detected'].values())
            has_links = sum(links_info.values()) > 0
            
            if has_tracking:
                results['status'] = 'PASS'
                tracked_types = [k for k, v in results['link_tracking_detected'].items() if v]
                results['details'] = f'Link tracking detected for: {", ".join(tracked_types)}'
                results['recommendation'] = 'Continue monitoring link tracking coverage'
            elif has_links:
                results['status'] = 'WARN'
                results['details'] = 'Links detected but no link tracking found'
                results['recommendation'] = 'Implement s.tl() tracking for internal, custom, download, and exit links'
            else:
                results['status'] = 'INFO'
                results['details'] = 'No trackable links detected on page'
                results['recommendation'] = 'N/A - No links present'
                
        except Exception as e:
            results['status'] = 'UNKNOWN'
            results['details'] = f'Error during analysis: {str(e)}'
            results['recommendation'] = 'Please check the link tracking implementation'
            
        return results
    
    def _calculate_pages_from_depth(self, audit_depth: str) -> int:
        """Calculate number of pages to scan based on audit depth selection"""
        # Parse the depth string to get actual page counts
        if audit_depth == "single":
            return 1  # Single page audit
        elif audit_depth == "0-10":
            return 10  # Maximum 10 pages for quick audit
        elif audit_depth == "10-50":
            return 50  # Maximum 50 pages for standard audit
        elif audit_depth == "50+":
            return 100  # Maximum 100 pages for deep audit
        elif audit_depth == "all":
            return 200  # Maximum 200 pages for full audit
        else:
            return 1  # Default fallback to single page
    
    def _format_key_issues(self, scenario_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Format key issues for frontend display"""
        key_issues = []
        
        # Prioritize: FAIL first, then WARN, then limit to top 5
        failed_scenarios = [r for r in scenario_results if r['status'] == 'FAIL']
        warning_scenarios = [r for r in scenario_results if r['status'] == 'WARN']
        
        # Take up to 3 failed and 2 warnings
        issues_list = failed_scenarios[:3] + warning_scenarios[:2]
        
        for result in issues_list:
            # Get more descriptive details
            details = result.get('details', '')
            if not details and result.get('evidence'):
                # If details are empty, use first evidence item
                evidence_list = result.get('evidence', [])
                if evidence_list and len(evidence_list) > 0:
                    details = str(evidence_list[0])[:100]  # Limit length
            
            # If still no details, provide a generic message
            if not details:
                details = f"Issue detected in {result['scenario_title']}"
            
            key_issues.append({
                'issue': result['scenario_title'],
                'count': len(result.get('evidence', [])) or 1,
                'description': details,
                'type': 'error' if result['status'] == 'FAIL' else 'warning'
            })
        
        return key_issues
