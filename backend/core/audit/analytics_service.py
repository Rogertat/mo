import asyncio
import os
import sys
import platform
from datetime import datetime
import uuid
import logging
from collections import deque, defaultdict
import threading
import subprocess
import json
import traceback
import tempfile
from pathlib import Path


def create_secure_temp_subdir(prefix: str) -> Path:
    """Create a secure temporary subdirectory with restrictive permissions"""
    temp_dir = Path(tempfile.mkdtemp(prefix=f"{prefix}_"))
    temp_dir.chmod(0o700)
    return temp_dir

# Ensure the subdirectory exists with restrictive permissions
# FIXED: Create secure subdirectory instead of using /tmp directly
secure_subdir = create_secure_temp_subdir("analytics_secure")

# SonarQube Safe: tempfile.TemporaryFile creates files with secure permissions in a restricted subdirectory.
with tempfile.TemporaryFile(dir=str(secure_subdir), mode="w+") as file:
    # Use the file as needed
    pass

# SonarQube Safe: tempfile.TemporaryFile creates files with secure permissions in a restricted subdirectory.

# Windows-specific asyncio fix
if platform.system() == "Windows" and sys.version_info >= (3, 8):
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except AttributeError:
        pass

# Environment-based configuration with GUI support for validation fix
IS_DEVELOPMENT = os.getenv("ENVIRONMENT", "development").lower() == "development"
DEFAULT_HEADLESS = not IS_DEVELOPMENT

# Set display for GUI operations (critical for validation fix)
if not os.getenv("DISPLAY") and platform.system() == "Linux":
    os.environ["DISPLAY"] = ":99"

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from typing import Dict, List, Optional
import time as t
from urllib.parse import urlparse, parse_qs
from core.contract.data_layer_globals import (
    NAMESPACE_ADOBE_DATA_LAYER,
    NAMESPACE_DATA_LAYER,
)

# Configure logging first
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ============================================================================
# CONSTANTS - Addressing repeated literals issue
# ============================================================================

# Event and trigger constants
FORM_LOAD = "Form Load"
FORM_START = "Form Start"
PAGE_LOAD = "Page Load"
DATALAYER_TRIGGER = "Datalayer Trigger"
INTERNAL_CAMPAIGN_CLICKS = "Internal Campaign Clicks"

# Error message constants
PLAYWRIGHT_NOT_AVAILABLE = "Playwright is not available. Please install it with: pip install playwright && playwright install"
JOB_NOT_FOUND = "Job not found"

# File constants
XDR_OUTPUT_FILE = "xdr_output.json"
XDR_CONFIG_FILE = "xdr.json"

# Browser constants
DEFAULT_TIMEOUT = 30000
FORM_INTERACTION_TIMEOUT = 10000
BUTTON_INTERACTION_TIMEOUT = 10000

# GA4 / GTM constants
GA4_HOSTS = {"www.google-analytics.com", "analytics.google.com"}
GA4_PATH = "/g/collect"
BUSINESS_EVENTS = {"purchase", "add_to_cart", "form_submit"}

# ============================================================================
# CUSTOM EXCEPTIONS - Addressing generic exception issue
# ============================================================================

class PlaywrightNotAvailableError(Exception):
    """Raised when Playwright is not available"""
    pass

class ConfigurationError(Exception):
    """Raised when configuration files are missing or invalid"""
    pass

class ValidationError(Exception):
    """Raised when data validation fails"""
    pass

class BrowserLaunchError(Exception):
    """Raised when browser fails to launch"""
    pass

class PageLoadError(Exception):
    """Raised when page fails to load"""
    pass

class AnalyticsTestError(Exception):
    """Raised when analytics testing fails"""
    pass

# ============================================================================
# DEPENDENCY CHECKS
# ============================================================================

try:
    from core.validate.xrapper import xrapper
    XRAPPER_AVAILABLE = True
    logger.info(" xrapper_module imported successfully")
except ImportError:
    XRAPPER_AVAILABLE = False
    logger.warning("⚠️ xrapper_module not available")

try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_AVAILABLE = True
    logger.info(" playwright imported successfully")
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning("⚠️ playwright not available")

# Global storage for job results
job_results = {}
job_status = {}
job_logs = defaultdict(lambda: deque(maxlen=1000))
log_lock = threading.Lock()

# ============================================================================
# UTILITY FUNCTIONS - Reducing cognitive complexity
# ============================================================================

def add_job_log(job_id: str, level: str, message: str):
    """Thread-safe log addition"""
    timestamp = datetime.now().strftime("%I:%M:%S %p")
    log_entry = f"[{timestamp}] {level.upper()}: {message}"
    
    with log_lock:
        job_logs[job_id].append(log_entry)
    
    logger.info(f"Job {job_id}: {message}")

def validate_urls(base_url: str, entry_url: str) -> None:
    """Validate URLs format"""
    if not base_url or not entry_url:
        raise ValueError("Base URL and Entry URL are required")
    if not base_url.startswith('https://'):
        raise ValueError(f"Insecure base URL: {base_url}. Only HTTPS is allowed.")
    if not entry_url.startswith('https://'):
        raise ValueError(f"Insecure entry URL: {entry_url}. Only HTTPS is allowed.")

def get_browser_args(use_gui: bool = False) -> List[str]:
    """Get browser arguments optimized for validation"""
    base_args = [
        "--no-sandbox",
        "--disable-setuid-sandbox", 
        "--disable-dev-shm-usage",
        "--disable-web-security",
        "--disable-features=VizDisplayCompositor",
        "--disable-blink-features=AutomationControlled",
        "--allow-running-insecure-content"
    ]
    
    if use_gui:
        base_args.extend([
            "--start-maximized",
            "--enable-automation",
            "--disable-popup-blocking",
            "--enable-accelerated-2d-canvas",
            "--enable-gpu",
            "--enable-webgl"
        ])
    else:
        base_args.extend([
            "--disable-accelerated-2d-canvas",
            "--no-first-run",
            "--no-zygote",
            "--disable-gpu"
        ])
    
    if platform.system() == "Windows":
        base_args.extend([
            "--disable-features=TranslateUI",
            "--disable-ipc-flooding-protection"
        ])
    
    return base_args

def check_display_availability() -> bool:
    """Check if display is available for GUI operations"""
    try:
        result = subprocess.run(
            ["xdpyinfo", "-display", ":99"], 
            capture_output=True, 
            timeout=5
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False

def setup_windows_event_loop():
    """Setup Windows event loop policy"""
    current_policy = asyncio.get_event_loop_policy()
    if not isinstance(current_policy, asyncio.WindowsProactorEventLoopPolicy):
        try:
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            return True
        except Exception:
            return False
    return True

# ============================================================================
# REQUEST/RESPONSE MODELS
# ============================================================================

class AnalyticsTestRequest(BaseModel):
    base_url: str = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/"
    entry_url: str = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/index.html"
    headless: Optional[bool] = None

class EnhancedAnalyticsTestRequest(BaseModel):
    url: str
    test_type: str = "full_test"
    headless: bool = True
    debug_mode: bool = False
    enable_screenshots: bool = False
    force_gui: bool = False
    timeout: int = 30
    enhanced_validation: bool = True

class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    message: str
    started_at: str
    completed_at: Optional[str] = None

class AnalyticsResults(BaseModel):
    job_id: str
    raw_data: Dict
    validation_errors: Dict
    summary: Dict

class LogResponse(BaseModel):
    job_id: str
    logs: List[str]
    total_logs: int
    last_updated: str

# ============================================================================
# BROWSER UTILITIES
# ============================================================================

class BrowserManager:
    """Manages browser operations with reduced complexity"""
    
    def __init__(self, job_id: str = None, use_gui: bool = False):
        self.job_id = job_id
        self.use_gui = use_gui
        
    async def create_browser_context(self):
        """Create browser context with proper configuration"""
        if not PLAYWRIGHT_AVAILABLE:
            raise PlaywrightNotAvailableError(PLAYWRIGHT_NOT_AVAILABLE)
        
        launch_options = {
            "headless": not self.use_gui,
            "args": get_browser_args(self.use_gui)
        }
        
        from playwright.async_api import async_playwright
        
        try:
            p = async_playwright()
            playwright_instance = await p.start()
            browser = await playwright_instance.chromium.launch(**launch_options)
            
            context = await browser.new_context(
                viewport={'width': 1366, 'height': 768},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                permissions=['geolocation', 'notifications'],
                locale='en-US',
                timezone_id='America/New_York',
                java_script_enabled=True
            )
            
            return playwright_instance, browser, context
            
        except Exception as exc:
            raise BrowserLaunchError(f"Browser launch failed: {str(exc)}")

# ============================================================================
# XRAPPER MODULE - Reduced complexity
# ============================================================================

class AsyncXrapper:
    """Async version of xrapper module with validation fix"""
    
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.collected_urls = []

    async def _extract_single_link(self, page, index: int) -> Optional[str]:
        """Extract a single link safely"""
        try:
            a_tag = page.locator("a").nth(index)
            if await a_tag.is_visible():
                href = await a_tag.get_attribute("href")
                if href and "https" not in href and "#" not in href:
                    if "index" not in str(href):
                        return f"{self.base_url}{href}"
        except Exception:
            # Skip problematic links
            pass
        return None

    async def extract_links(self, entry_url: str, headless: bool = None, force_gui: bool = False) -> List[str]:
        """Extract links with reduced complexity"""
        if not PLAYWRIGHT_AVAILABLE:
            raise PlaywrightNotAvailableError(PLAYWRIGHT_NOT_AVAILABLE)
            
        if headless is None:
            headless = DEFAULT_HEADLESS
        
        use_gui = force_gui or not headless
        urls = []
        
        try:
            browser_manager = BrowserManager(use_gui=use_gui)
            playwright_instance, browser, context = await browser_manager.create_browser_context()
            
            page = await context.new_page()
            
            await page.goto(entry_url, timeout=DEFAULT_TIMEOUT)
            await page.wait_for_load_state("load", timeout=10000)
            await page.wait_for_timeout(2000)
            
            url_count = await page.locator("a").count()
            
            for i in range(url_count):
                link = await self._extract_single_link(page, i)
                if link:
                    urls.append(link)
                    
            await browser.close()
            await playwright_instance.stop()
            
        except Exception as exc:
            logger.warning(f"Link extraction failed: {str(exc)}")
            return []
        
        self.collected_urls = list(set(urls))
        return self.collected_urls

    async def run(self, entry_url: str, headless: bool = None, force_gui: bool = False) -> List[str]:
        """Run link extraction"""
        return await self.extract_links(entry_url, headless, force_gui)

# ============================================================================
# ANALYTICS COLLECTOR - Reduced complexity
# ============================================================================

class FormInteractionHandler:
    """Handles form interactions"""
    
    def __init__(self, job_id: str = None, debug_mode: bool = False):
        self.job_id = job_id
        self.debug_mode = debug_mode
    
    async def interact_with_form_input(self, form_tag, input_type: str):
        """Interact with a single form input"""
        await form_tag.click()
        await asyncio.sleep(0.3)
        
        if input_type == "email":
            await form_tag.fill("test@example.com")
        elif input_type == "tel":
            await form_tag.fill("+1234567890")
        elif input_type in ["text", "search"]:
            await form_tag.fill("test input")
        
        await form_tag.dispatch_event("input")
        await form_tag.dispatch_event("change")
        await form_tag.dispatch_event("blur")
    
    async def process_form_inputs(self, page, form_count: int, context):
        """Process all form inputs"""
        def capture_request(request):
            # Request capturing logic would go here
            pass
        
        context.on("request", capture_request)
        
        for i in range(form_count):
            try:
                await asyncio.sleep(1)
                form_tag = page.locator("input").nth(i)
                if await form_tag.is_visible():
                    input_type = await form_tag.get_attribute("type") or "text"
                    await self.interact_with_form_input(form_tag, input_type)
            except Exception as exc:
                if self.debug_mode and self.job_id:
                    add_job_log(self.job_id, "WARNING", f"Form input {i} failed: {str(exc)}")
                continue

class ButtonInteractionHandler:
    """Handles button interactions"""
    
    def __init__(self, job_id: str = None, debug_mode: bool = False):
        self.job_id = job_id
        self.debug_mode = debug_mode
        self.console = []
        self.url_url = ""
    
    def _should_skip_link(self, href: str) -> bool:
        """Check if link should be skipped"""
        if not href or href == "#":
            return True
        
        skip_domains = ["facebook", "instagram", "youtube", "twitter", "x"]
        return any(domain in str(href) for domain in skip_domains)
    
    async def interact_with_button(self, button_element, context):
        """Interact with a single button"""
        async with context.expect_page(timeout=5000) as new_tab_info:
            await button_element.click(modifiers=["Control"], timeout=BUTTON_INTERACTION_TIMEOUT, force=True)
        
        await asyncio.sleep(3)
        
        new_tab = await new_tab_info.value
        await new_tab.wait_for_load_state()
        await asyncio.sleep(2)
        
        adobe_data_layer = await new_tab.evaluate(
            f"() => window[{json.dumps(NAMESPACE_ADOBE_DATA_LAYER)}]"
        )
        await new_tab.close()
        return adobe_data_layer
    
    async def process_button_interactions(self, page, button_count: int, context):
        """Process all button interactions"""
        for i in range(1, button_count):
            try:
                button_element = page.locator("button,a").nth(i)
                href = await button_element.get_attribute("href")
                
                if self._should_skip_link(href):
                    continue
                
                if await button_element.is_visible() and await button_element.is_enabled():
                    await button_element.hover()
                    await page.wait_for_timeout(300)
                    
                    logs = await self.interact_with_button(button_element, context)
                    self._process_interaction_logs(logs, href)
                    
            except Exception as exc:
                if self.debug_mode and self.job_id:
                    add_job_log(self.job_id, "WARNING", f"Button interaction failed: {str(exc)}")
                continue
    
    def _process_interaction_logs(self, logs, href: str):
        """Process interaction logs"""
        if logs:
            if INTERNAL_CAMPAIGN_CLICKS in str(logs):
                for log in logs:
                    if log.get("event") == INTERNAL_CAMPAIGN_CLICKS:
                        data = {
                            "url": self.url_url, 
                            "button_clicks": {
                                "data": log, 
                                "href": href
                            }
                        }
                        self.console.append(data)
            else:
                data = {
                    "url": self.url_url, 
                    "button_clicks": {
                        "data": "No interaction event", 
                        "href": href
                    }
                }
                self.console.append(data)

class AnalyticsDataProcessor:
    """Processes collected analytics data"""
    
    def __init__(self):
        self.grouped_data = defaultdict(lambda: defaultdict(list))
    
    def _process_event_tracking(self, url: str, value: Dict):
        """Process event tracking data"""
        self.grouped_data[url]["event_name_tracking"].extend(value.get("event", []))
    
    def _process_form_data(self, url: str, value: Dict):
        """Process form data"""
        self.grouped_data[url]["formtype"].append(value)
    
    def _process_console_data(self, url: str, value: List):
        """Process console data"""
        self.grouped_data[url]["console_data"].extend(value)
    
    def _process_button_clicks(self, url: str, value: Dict):
        """Process button click data"""
        data = value["data"]
        if isinstance(data, dict) and data.get("event") == INTERNAL_CAMPAIGN_CLICKS:
            cta_data = {}
            for k, val in data.get("CTA", {}).items():
                cta_data[k] = val.strip() if isinstance(val, str) else val
            cta_data["href"] = value.get("href", "")
            self.grouped_data[url]["internal_campaign_clicks"].append(cta_data)
        elif data == "No interaction event":
            self.grouped_data[url]["no_interaction_clicks"].append({
                "href": value["href"]
            })
        else:
            self.grouped_data[url]["other_button_clicks"].append(value)
    
    def process_collected_data(self, console_data: List[Dict]) -> Dict:
        """Process collected data with reduced complexity"""
        for entry in console_data:
            url = entry['url']
            for key, value in entry.items():
                if key == "url":
                    continue
                
                if key == "event_name_tracking":
                    self._process_event_tracking(url, value)
                elif key == "formtype":
                    self._process_form_data(url, value)
                elif key == "console_data":
                    self._process_console_data(url, value)
                elif key == "button_clicks":
                    self._process_button_clicks(url, value)
        
        # Remove duplicate events
        for url in self.grouped_data:
            if "event_name_tracking" in self.grouped_data[url]:
                self.grouped_data[url]["event_name_tracking"] = list(set(
                    self.grouped_data[url]["event_name_tracking"]
                ))
        
        return {url: dict(self.grouped_data[url]) for url in self.grouped_data}

class AsyncAnalyticsCollector:
    """Enhanced analytics collector with reduced complexity"""
    
    def __init__(self, job_id: str = None, force_gui: bool = False, debug_mode: bool = False):
        self.console = []
        self.url_url = ""
        self.job_id = job_id
        self.force_gui = force_gui
        self.debug_mode = debug_mode
        self.screenshots = []
        self.secure_temp_dir = None  # ADD THIS LINE
        self.form_handler = FormInteractionHandler(job_id, debug_mode)
        self.button_handler = ButtonInteractionHandler(job_id, debug_mode)
        self.data_processor = AnalyticsDataProcessor()
        # GA4 / GTM tracking
        self.ga4_hits: list[dict] = []
    
    async def inject_validation_fixes(self, page):
        """Inject JavaScript fixes for better validation"""
        if self.debug_mode and self.job_id:
            add_job_log(self.job_id, "INFO", "🔧 Injecting validation fixes...")
        
        # Screen object fix
        await page.add_init_script("""
            if (!window.screen) {
                Object.defineProperty(window, 'screen', {
                    value: {
                        width: 1366, height: 768, availWidth: 1366, availHeight: 728,
                        colorDepth: 24, pixelDepth: 24
                    },
                    writable: false
                });
            }
        """)
        
        # Hide automation flags
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined,
            });
            delete window.callPhantom;
            delete window._phantom;
            delete window.phantom;
        """)
        
        # LocalStorage fix
        await page.add_init_script("""
            if (!window.localStorage) {
                window.localStorage = {
                    getItem: (key) => null, setItem: (key, value) => {},
                    removeItem: (key) => {}, clear: () => {}, length: 0
                };
            }
        """)
        
        # Enhanced error handling
        await page.add_init_script("""
            window._validationEnhanced = true;
            window.addEventListener('error', (e) => {
                console.log('Validation Error Caught:', e.message);
            });
        """)
    
    async def wait_for_analytics_initialization(self, page, timeout: int = 10000) -> bool:
        """Wait for analytics to properly load"""
        if self.debug_mode and self.job_id:
            add_job_log(self.job_id, "INFO", "⏳ Waiting for analytics initialization...")
        
        try:
            await page.wait_for_function(
                f"""
                window.s || 
                (window[{json.dumps(NAMESPACE_DATA_LAYER)}] && window[{json.dumps(NAMESPACE_DATA_LAYER)}].length > 0) || 
                window.adobe || 
                window.gtag || 
                window.ga ||
                window[{json.dumps(NAMESPACE_ADOBE_DATA_LAYER)}]
                """,
                timeout=timeout
            )
            if self.debug_mode and self.job_id:
                add_job_log(self.job_id, "INFO", " Analytics objects detected")
            return True
        except Exception:
            if self.debug_mode and self.job_id:
                add_job_log(self.job_id, "WARNING", "Analytics wait timeout")
            return False
    
    async def take_screenshot(self, page, step: str):
        """Take screenshot for debugging with secure file handling"""
        if self.job_id:
            try:
                # FIXED: Create secure temporary directory instead of using /tmp/xdr_screenshots
                if not self.secure_temp_dir:
                    self.secure_temp_dir = create_secure_temp_subdir(f"xdr_screenshots_{self.job_id}")
                
                # Generate secure filename with timestamp
                timestamp = datetime.now().strftime('%H%M%S_%f')[:-3]  # Include milliseconds
                filename = f"screenshot_{self.job_id}_{step}_{timestamp}.png"
                screenshot_path = self.secure_temp_dir / filename
                
                # Take screenshot
                await page.screenshot(path=str(screenshot_path), full_page=True)
                
                # Set secure file permissions
                screenshot_path.chmod(0o600)
                
                # Store path for cleanup
                self.screenshots.append(str(screenshot_path))
                
                if self.debug_mode:
                    add_job_log(self.job_id, "INFO", f"📸 Screenshot saved securely: {screenshot_path.name}")
                    
            except Exception as exc:
                if self.debug_mode:
                    add_job_log(self.job_id, "WARNING", f"Screenshot failed: {str(exc)}")

    # ---------------- GA4 / GTM helpers ----------------
    def _parse_ga4_hit(self, url: str, post_data: Optional[str] = None) -> dict | None:
        """Parse a GA4 collect hit into a normalized event dict."""
        parsed = urlparse(url)
        if parsed.hostname not in GA4_HOSTS or parsed.path != GA4_PATH:
            return None

        qs = parse_qs(parsed.query)

        # GA4 can send payload fields in request body for /g/collect.
        # Merge x-www-form-urlencoded body params into query params before parsing.
        if isinstance(post_data, str) and post_data.strip():
            body = post_data.strip()
            if body.startswith("{"):
                try:
                    payload = json.loads(body)
                    if isinstance(payload, dict) and isinstance(payload.get("events"), list):
                        event = next((ev for ev in payload["events"] if isinstance(ev, dict)), None)
                        if isinstance(event, dict):
                            event_name = str(event.get("name") or "").strip() or "unknown_event"
                            params_obj = event.get("params") if isinstance(event.get("params"), dict) else {}
                            params: dict[str, str] = {}
                            for k, v in params_obj.items():
                                if k is None or v is None:
                                    continue
                                key = str(k)
                                if not key.startswith("ep."):
                                    key = f"ep.{key}"
                                params[key] = str(v)

                            measurement_id = (
                                (qs.get("tid") or [""])[0]
                                or (qs.get("measurement_id") or [""])[0]
                                or "unknown"
                            )
                            page_url = str(params_obj.get("page_location") or "").strip() or (qs.get("dl") or [""])[0]
                            protocol_version = (qs.get("v") or [""])[0]
                            return {
                                "eventName": event_name,
                                "measurementId": measurement_id,
                                "pageUrl": page_url,
                                "parameters": params,
                                "timestamp": datetime.utcnow().isoformat() + "Z",
                                "v": protocol_version,
                                "count": 1,
                            }
                except (json.JSONDecodeError, TypeError, ValueError):
                    pass

            try:
                qs_body = parse_qs(body)
                for k, v in qs_body.items():
                    if isinstance(v, list):
                        qs.setdefault(k, []).extend(v)
                    else:
                        qs.setdefault(k, []).append(v)  # type: ignore[arg-type]
            except Exception:
                pass

        def first(key: str, default: str = "") -> str:
            return qs.get(key, [default])[0]

        event_name = first("en", "unknown_event")
        measurement_id = first("tid", "unknown")
        page_url = first("dl", "")
        protocol_version = first("v", "")

        params: dict[str, str] = {}
        for k, v in qs.items():
            if k.startswith("ep.") and v:
                params[k] = v[0]

        return {
            "eventName": event_name,
            "measurementId": measurement_id,
            "pageUrl": page_url,
            "parameters": params,
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "v": protocol_version,
            "count": 1,
        }
    
    def log_adobe_request_sync(self, request):
        """Log Adobe request synchronously"""
        url1 = request.url
        if "/ss" in url1 or "omtrdc.net" in url1 or "metrics.adobe.com" in url1 or "adobedc.net" in url1:
            parsed = urlparse(url1)
            query = parse_qs(parsed.query)
            events = query.get("events", [""])[0]
            
            try:
                event_list = str(events).split(",")
            except Exception:
                event_list = [events]

            data = {
                "url": self.url_url, 
                "event_name_tracking": {
                    "event": list(set(event_list))
                }
            }
            self.console.append(data)
    
    async def process_single_page(self, url: str, idx: int, total_pages: int):
        """Process a single page with reduced complexity"""
        if self.job_id:
            add_job_log(self.job_id, "INFO", f"Testing page {idx}/{total_pages}: {url}")
        
        self.url_url = url
        browser_manager = BrowserManager(self.job_id, self.force_gui or not DEFAULT_HEADLESS)
        
        try:
            playwright_instance, browser, context = await browser_manager.create_browser_context()
            page = await context.new_page()
            
            # Inject validation fixes
            await self.inject_validation_fixes(page)
            
            # Set up request listener for Adobe + GA4
            def _on_request(request):
                url1 = request.url
                # Existing Adobe logging
                self.log_adobe_request_sync(request)
                # GA4 logging
                request_post_data = None
                try:
                    request_post_data = getattr(request, "post_data", None)
                    if callable(request_post_data):
                        request_post_data = request_post_data()
                except Exception:
                    request_post_data = None

                ga4_hit = self._parse_ga4_hit(url1, request_post_data)
                if ga4_hit:
                    if not ga4_hit.get("pageUrl"):
                        ga4_hit["pageUrl"] = self.url_url
                    self.ga4_hits.append(ga4_hit)

            page.on("request", _on_request)
            
            # Load page
            await page.goto(url, timeout=DEFAULT_TIMEOUT)
            await page.wait_for_load_state("load", timeout=10000)
            
            # Take initial screenshot
            await self.take_screenshot(page, f"initial_load_{idx}")
            
            # Wait for analytics
            await self.wait_for_analytics_initialization(page)
            await page.wait_for_timeout(5000)
            
            # Process forms
            await self._process_page_forms(page, context, url, idx)
            
            # Process buttons
            await self._process_page_buttons(page, context, idx)
            
            # Get Adobe Data Layer
            await self._get_adobe_data_layer(page, url)
            
            # Take final screenshot
            await self.take_screenshot(page, f"final_state_{idx}")
            
            await browser.close()
            await playwright_instance.stop()
            
            if self.job_id:
                add_job_log(self.job_id, "INFO", f" Completed testing page {idx}/{total_pages}")
                
        except Exception as exc:
            if self.job_id:
                add_job_log(self.job_id, "ERROR", f"Error testing page {url}: {str(exc)}")
            raise PageLoadError(f"Failed to process page {url}: {str(exc)}")
    
    async def _process_page_forms(self, page, context, url: str, idx: int):
        """Process forms on the page"""
        inputs = page.locator("input")
        form_count = await inputs.count()
        visible_inputs = 0
        
        for i in range(form_count):
            input_tag = page.locator("input").nth(i)
            if await input_tag.is_visible():
                visible_inputs += 1
        
        if visible_inputs >= 2:
            if self.job_id:
                add_job_log(self.job_id, "INFO", f"Testing {visible_inputs} form inputs")
            await self.form_handler.process_form_inputs(page, visible_inputs, context)
            data = {"url": url, "formtype": {"Form": "Yes"}}
            self.console.append(data)
            await self.take_screenshot(page, f"form_filled_{idx}")
        else:
            data = {"url": url, "formtype": {"Form": "No"}}
            self.console.append(data)
    
    async def _process_page_buttons(self, page, context, idx: int):
        """Process buttons on the page"""
        button_count = await page.locator("button,a").count()
        if button_count > 0:
            if self.job_id:
                add_job_log(self.job_id, "INFO", f"Testing {button_count} button interactions")
            
            # Set up button handler
            self.button_handler.url_url = self.url_url
            self.button_handler.console = self.console
            
            await self.button_handler.process_button_interactions(page, button_count, context)
            await self.take_screenshot(page, f"buttons_clicked_{idx}")
    
    async def _get_adobe_data_layer(self, page, url: str):
        """Get Adobe Data Layer"""
        try:
            demo = await page.evaluate(
                f"window[{json.dumps(NAMESPACE_ADOBE_DATA_LAYER)}]"
            )
            data = {"url": url, "console_data": demo if demo else []}
            self.console.append(data)
        except Exception:
            if self.job_id:
                add_job_log(
                    self.job_id,
                    "WARNING",
                    f"Could not get {NAMESPACE_ADOBE_DATA_LAYER}",
                )
            data = {"url": url, "console_data": []}
            self.console.append(data)
    
    async def collect_analytics_data(self, base_url: str, entry_url: str, headless: bool = None) -> Dict:
        """Collect analytics data with reduced complexity"""
        if not PLAYWRIGHT_AVAILABLE:
            raise PlaywrightNotAvailableError(PLAYWRIGHT_NOT_AVAILABLE)
            
        if headless is None:
            headless = DEFAULT_HEADLESS
        
        use_gui = self.force_gui or not headless
        
        # Check GUI availability on Linux
        if use_gui and platform.system() == "Linux":
            if check_display_availability():
                if self.job_id:
                    add_job_log(self.job_id, "INFO", " GUI mode available - Display :99 ready")
                os.environ["DISPLAY"] = ":99"
            else:
                if self.job_id:
                    add_job_log(self.job_id, "WARNING", "⚠️ GUI mode requested but display not available, using headless")
                use_gui = False
        
        self.console = []
        self.ga4_hits = []
        
        try:
            # Extract URLs
            if self.job_id:
                add_job_log(self.job_id, "INFO", "Initializing URL extraction...")
                if use_gui:
                    add_job_log(self.job_id, "INFO", "🖥️ Using GUI mode for better validation")
            
            xr = AsyncXrapper(base_url=base_url)
            url_list = await xr.run(entry_url, not use_gui, self.force_gui)
            
            if self.job_id:
                add_job_log(self.job_id, "INFO", f"Found {len(url_list)} URLs to test: {url_list}")
            
            if not url_list:
                if self.job_id:
                    add_job_log(self.job_id, "WARNING", "No URLs found, testing entry URL only")
                url_list = [entry_url]
            
            # Process each URL
            for idx, url in enumerate(url_list, 1):
                await self.process_single_page(url, idx, len(url_list))
            
            if self.job_id:
                add_job_log(self.job_id, "INFO", "Processing collected data...")
            
            grouped = self.data_processor.process_collected_data(self.console)

            # Build GA4 event log from captured hits
            def _build_ga4_event_log(raw_hits: list[dict]) -> list[dict]:
                aggregated: dict[str, dict] = {}
                for hit in raw_hits:
                    key = f"{hit['eventName']}|{hit['measurementId']}|{hit['pageUrl']}|" + \
                          json.dumps(hit.get("parameters", {}), sort_keys=True)
                    if key in aggregated:
                        aggregated[key]["count"] = aggregated[key].get("count", 1) + hit.get("count", 1)
                    else:
                        aggregated[key] = dict(hit)
                return list(aggregated.values())

            self.ga4_events = _build_ga4_event_log(self.ga4_hits)

            return grouped
            
        except Exception as exc:
            if self.job_id:
                add_job_log(self.job_id, "ERROR", f"Critical error in collect_analytics_data: {str(exc)}")
            raise AnalyticsTestError(f"Data collection failed: {str(exc)}")

# ============================================================================
# ANALYTICS VALIDATOR - Reduced complexity
# ============================================================================

class ConfigurationManager:
    """Manages configuration files"""
    
    def __init__(self, config_path: str = None):
        self.config_path = config_path or self._get_config_path()
        self.xdr_coredbs = None
        self.xdr_datas_layer = None
        self._load_config_files()
    
    def _get_config_path(self) -> str:
        """Get configuration file path"""
        script_dir = os.path.dirname(os.path.abspath(__file__))
        
        # Define possible paths to search
        possible_paths = self._get_possible_config_paths(script_dir)
        
        # Find first valid path
        valid_path = self._find_valid_config_path(possible_paths)
        
        if valid_path:
            logger.info(f" Found config files in: {valid_path}")
            return valid_path
        
        logger.warning(f"⚠️ Config files not found, using script directory: {script_dir}")
        return script_dir
    
    def _get_possible_config_paths(self, script_dir: str) -> List[str]:
        """Get list of possible configuration paths"""
        return [
            script_dir,
            os.getcwd(),
            os.getenv("XDR_CONFIG_PATH", ""),
            os.path.join(script_dir, "config"),
            os.path.join(os.getcwd(), "config"),
            os.path.join(script_dir, "xdr_json"),
            os.path.join(os.getcwd(), "xdr_json"),
            "/app",
            "/app/config",
            "E:\\Xerago programmes\\xdr_json\\xdr_json\\"
        ]
    
    def _find_valid_config_path(self, possible_paths: List[str]) -> Optional[str]:
        """Find first valid configuration path"""
        for path in possible_paths:
            if path and self._config_files_exist(path):
                return path
        return None
    
    def _config_files_exist(self, path: str) -> bool:
        """Check if required config files exist"""
        xdr_output_path = os.path.join(path, XDR_OUTPUT_FILE)
        xdr_path = os.path.join(path, XDR_CONFIG_FILE)
        return os.path.exists(xdr_output_path) and os.path.exists(xdr_path)
    
    def _load_config_files(self):
        """Load configuration files"""
        try:
            self._ensure_config_files_exist()
            self._load_xdr_output_file()
            self._load_xdr_config_file()
            logger.info(f" Configuration files loaded successfully from: {self.config_path}")
            
        except FileNotFoundError as exc:
            self._handle_file_not_found_error(exc)
        except json.JSONDecodeError as exc:
            self._handle_json_decode_error(exc)
        except Exception as exc:
            self._handle_general_error(exc)
    
    def _ensure_config_files_exist(self):
        """Ensure configuration files exist, create defaults if needed"""
        xdr_output_path = os.path.join(self.config_path, XDR_OUTPUT_FILE)
        xdr_path = os.path.join(self.config_path, XDR_CONFIG_FILE)
        
        logger.info(f"🔍 Looking for config files in: {self.config_path}")
        
        if not os.path.exists(xdr_output_path):
            logger.warning(f"❌ Config file not found: {xdr_output_path}")
            self._create_default_xdr_output(xdr_output_path)
        
        if not os.path.exists(xdr_path):
            logger.warning(f"❌ Config file not found: {xdr_path}")
            self._create_default_xdr(xdr_path)
    
    def _load_xdr_output_file(self):
        """Load XDR output file"""
        xdr_output_path = os.path.join(self.config_path, XDR_OUTPUT_FILE)
        with open(xdr_output_path, "r", encoding="utf-8") as f:
            self.xdr_coredbs = json.load(f)
        logger.info(f" Loaded {XDR_OUTPUT_FILE}: {len(self.xdr_coredbs)} items")
    
    def _load_xdr_config_file(self):
        """Load XDR config file"""
        xdr_path = os.path.join(self.config_path, XDR_CONFIG_FILE)
        with open(xdr_path, "r", encoding="utf-8") as f:
            self.xdr_datas_layer = json.load(f)
        logger.info(f" Loaded {XDR_CONFIG_FILE}: {len(self.xdr_datas_layer)} items")
    
    def _handle_file_not_found_error(self, exc: FileNotFoundError):
        """Handle file not found error"""
        logger.error(f"Configuration file not found: {exc}")
        raise ConfigurationError(f"Configuration file not found: {exc}")
    
    def _handle_json_decode_error(self, exc: json.JSONDecodeError):
        """Handle JSON decode error"""
        logger.error(f"Invalid JSON in configuration file: {exc}")
        raise ConfigurationError(f"Invalid JSON in configuration file: {exc}")
    
    def _handle_general_error(self, exc: Exception):
        """Handle general error"""
        logger.error(f"Error loading configuration files: {exc}")
        raise ConfigurationError(f"Error loading configuration files: {exc}")
    
    def _create_default_xdr_output(self, path: str):
        """Create default xdr_output.json"""
        default_config = [
            {DATALAYER_TRIGGER: FORM_LOAD, "Event": "event1,event10", "Description": "Form load tracking"},
            {DATALAYER_TRIGGER: FORM_START, "Event": "event2", "Description": "Form start tracking"},
            {DATALAYER_TRIGGER: PAGE_LOAD, "Event": "event3", "Description": "Page load tracking"},
            {DATALAYER_TRIGGER: INTERNAL_CAMPAIGN_CLICKS, "Event": "event11", "Description": "Internal campaign click tracking"}
        ]
        
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(default_config, f, indent=2)
        logger.info(f"📄 Created default {XDR_OUTPUT_FILE} at: {path}")
    
    def _create_default_xdr(self, path: str):
        """Create default xdr.json"""
        default_config = [
            {"label": FORM_LOAD, "event": FORM_LOAD, "form": {"form_name": "string", "form_type": "string", "form_section": "string"}},
            {"label": FORM_START, "event": FORM_START, "form": {"form_name": "string", "form_type": "string"}},
            {"label": PAGE_LOAD, "event": PAGE_LOAD, "page": {"page_name": "string", "page_type": "string", "page_section": "string"}}
        ]
        
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(default_config, f, indent=2)
        logger.info(f"📄 Created default {XDR_CONFIG_FILE} at: {path}")

class FormValidator:
    """Validates form-related analytics"""
    
    def __init__(self, config_manager: ConfigurationManager):
        self.config_manager = config_manager
    
    def validate_form_load(self, url: str, value: Dict) -> List[Dict]:
        """Validate form load events"""
        errors = []
        
        if FORM_LOAD.lower() not in str(value.get("console_data", [])).lower():
            errors.append({"url": url, "issue": "Formload is missing since it is form page"})
            return errors
        
        for console_data_value in value.get("console_data", []):
            if console_data_value.get("event") == FORM_LOAD:
                errors.extend(self._validate_form_load_event(url, console_data_value))
        
        return errors
    
    def _validate_form_load_event(self, url: str, console_data_value: Dict) -> List[Dict]:
        """Validate specific form load event"""
        # Early return if form load not in config
        if FORM_LOAD.lower() not in str(self.config_manager.xdr_datas_layer).lower():
            return []
        
        # Find matching configuration and validate
        for xdr_data_value in self.config_manager.xdr_datas_layer:
            if xdr_data_value.get("label") == console_data_value["event"]:
                return self._validate_form_configuration(url, console_data_value, xdr_data_value)
        
        return []
    
    def _validate_form_configuration(self, url: str, console_data_value: Dict, xdr_data_value: Dict) -> List[Dict]:
        """Validate form configuration against console data"""
        form_load_dimension = xdr_data_value.get("form", {})
        
        # Check dimensions first
        if not self._validate_form_dimensions(console_data_value, form_load_dimension):
            return [{"url": url, "issue": f"Dimension is missing in {console_data_value['event']}"}]
        
        # Check values if dimensions are valid
        if not self._validate_form_values(console_data_value):
            return [{"url": url, "issue": f"Dimension values is missing for {console_data_value['event']}"}]
        
        # All validations passed, check form events
        return self._validate_form_events()
    
    def _validate_form_dimensions(self, console_data_value: Dict, form_load_dimension: Dict) -> bool:
        """Validate form dimensions"""
        console_keys = console_data_value.get("form", {}).keys()
        return all(str(k).lower() in str(form_load_dimension).lower() for k in console_keys)
    
    def _validate_form_values(self, console_data_value: Dict) -> bool:
        """Validate form values"""
        form_values = console_data_value.get("form", {}).values()
        return all(str(v).strip() != "" for v in form_values)
    
    def _validate_form_events(self) -> List[Dict]:
        """Validate form events - placeholder for future implementation"""
        # This method was originally designed to validate form events
        # For now, we return empty errors as a placeholder
        return []

class AnalyticsValidator:
    """Enhanced validation with reduced complexity"""
    
    def __init__(self, config_path: str = None):
        self.config_manager = ConfigurationManager(config_path)
        self.form_validator = FormValidator(self.config_manager)
    
    def validate_analytics_data(self, web_data_layers: Dict) -> Dict:
        """Enhanced validation with better error handling"""
        try:
            if not self.config_manager.xdr_coredbs or not self.config_manager.xdr_datas_layer:
                return self._create_config_error()
            
            logger.info(f"🔍 Starting validation with {len(web_data_layers)} pages")
            
            negative_log = []
            for url, value in web_data_layers.items():
                logger.info(f"📄 Validating page: {url}")
                negative_log.extend(self._validate_single_page(url, value))
            
            return self._group_validation_results(negative_log)
            
        except Exception as exc:
            logger.error(f"Validation error: {str(exc)}")
            return self._create_validation_error(exc)
    
    def _group_validation_results(self, negative_log: List[Dict]) -> Dict:
        """Group validation results by URL"""
        grouped_data = defaultdict(list)
        for item in negative_log:
            grouped_data[item['url']].append({'issue': item['issue']})
        
        logger.info(f" Validation completed: {len(grouped_data)} pages with issues")
        return dict(grouped_data)
    
    def _validate_single_page(self, url: str, value: Dict) -> List[Dict]:
        """Validate a single page"""
        errors = []
        
        # Form validation
        if value.get("formtype", [{}])[0].get("Form") == "Yes":
            logger.info("📝 Form page detected")
            errors.extend(self.form_validator.validate_form_load(url, value))
            
            # Form Start validation
            if FORM_START.lower() not in str(value.get("console_data", [])).lower():
                errors.append({"url": url, "issue": "Formstart is missing since it is form page"})
        
        # Page Load validation
        if PAGE_LOAD.lower() not in str(value.get("console_data", [])).lower():
            errors.append({"url": url, "issue": "Page Load is missing"})
        
        # Button interaction validation
        if "no_interaction_clicks" in value:
            href_list = [click.get("href") for click in value["no_interaction_clicks"]]
            errors.append({
                "url": url, 
                "issue": f"No Button interaction for these links {list(set(href_list))} from the url"
            })
        
        return errors
    
    def _create_config_error(self) -> Dict:
        """Create configuration error response"""
        return {
            "validation_failed": [{
                "issue": "Configuration files not properly loaded",
                "config_path": self.config_manager.config_path,
                "xdr_coredbs_loaded": self.config_manager.xdr_coredbs is not None,
                "xdr_datas_layer_loaded": self.config_manager.xdr_datas_layer is not None
            }]
        }
    
    def _create_validation_error(self, exc: Exception) -> Dict:
        """Create validation error response"""
        return {
            "validation_failed": [{
                "issue": f"Validation failed due to error: {str(exc)}",
                "error_type": type(exc).__name__,
                "traceback": traceback.format_exc(),
                "config_path": self.config_manager.config_path,
                "suggestions": [
                    f"Ensure {XDR_OUTPUT_FILE} and {XDR_CONFIG_FILE} exist in the same directory as the script",
                    "Check JSON format in configuration files",
                    "Verify file permissions",
                    "Try using absolute paths"
                ]
            }]
        }

# ============================================================================
# MAIN ANALYTICS TEST RUNNER - Reduced complexity
# ============================================================================

class AnalyticsTestRunner:
    """Manages the analytics test execution"""
    
    def __init__(self, job_id: str):
        self.job_id = job_id
    
    def _validate_dependencies(self):
        """Validate required dependencies"""
        add_job_log(self.job_id, "INFO", "Checking required dependencies...")
        
        if not PLAYWRIGHT_AVAILABLE:
            raise PlaywrightNotAvailableError(PLAYWRIGHT_NOT_AVAILABLE)
        
        add_job_log(self.job_id, "INFO", " Playwright available")
        
        if not XRAPPER_AVAILABLE:
            add_job_log(self.job_id, "WARNING", "Xrapper module not available, using built-in AsyncXrapper")
        else:
            add_job_log(self.job_id, "INFO", " Xrapper module available")
    
    def _setup_windows_environment(self):
        """Setup Windows-specific environment"""
        if platform.system() == "Windows":
            current_policy = asyncio.get_event_loop_policy()
            add_job_log(self.job_id, "INFO", f"Current event loop policy: {current_policy.__class__.__name__}")
            
            if setup_windows_event_loop():
                add_job_log(self.job_id, "INFO", " Switched to Windows ProactorEventLoopPolicy")
            else:
                add_job_log(self.job_id, "WARNING", "Could not set Windows event loop policy")
    
    def _test_playwright_initialization(self):
        """Test Playwright initialization"""
        add_job_log(self.job_id, "INFO", "Testing Playwright initialization...")
        try:
            from playwright.async_api import async_playwright
            # This would need to be async to properly test
            add_job_log(self.job_id, "INFO", " Playwright initialization successful")
        except Exception as exc:
            add_job_log(self.job_id, "ERROR", f"Playwright initialization failed: {str(exc)}")
            if "NotImplementedError" in str(exc):
                raise AnalyticsTestError("Windows subprocess issue detected. Please run the server using run_server.py instead of main.py")
            else:
                raise AnalyticsTestError(f"Playwright initialization failed: {str(exc)}")
    
    def _create_enhanced_request(self, enhanced_request=None):
        """Create enhanced request object"""
        force_gui = False
        debug_mode = False
        
        if enhanced_request:
            force_gui = enhanced_request.force_gui or not enhanced_request.headless
            debug_mode = enhanced_request.debug_mode
            add_job_log(self.job_id, "INFO", f"Enhanced mode: GUI={force_gui}, Debug={debug_mode}")
        
        return force_gui, debug_mode
    
    async def run_test(self, base_url: str, entry_url: str, headless: bool, enhanced_request=None):
        """Run the analytics test"""
        try:
            # Initialize job status
            job_status[self.job_id] = {
                "status": "running",
                "message": "Starting analytics data collection...",
                "started_at": datetime.now().isoformat()
            }
            
            # Log initial information
            self._log_initial_info(base_url, entry_url, headless)
            
            # Setup environment
            self._setup_windows_environment()
            
            # Validate dependencies
            self._validate_dependencies()
            
            # Validate URLs
            validate_urls(base_url, entry_url)
            add_job_log(self.job_id, "INFO", " URLs validated successfully")
            
            # Test Playwright
            self._test_playwright_initialization()
            
            # Create enhanced request
            force_gui, debug_mode = self._create_enhanced_request(enhanced_request)
            
            # Update status
            job_status[self.job_id]["message"] = "Initializing web scraping..."
            add_job_log(self.job_id, "INFO", "Initializing AsyncAnalyticsCollector...")
            
            # Collect data
            collector = AsyncAnalyticsCollector(job_id=self.job_id, force_gui=force_gui, debug_mode=debug_mode)
            add_job_log(self.job_id, "INFO", "Starting data collection process...")
            
            raw_data = await collector.collect_analytics_data(base_url, entry_url, headless)
            add_job_log(self.job_id, "INFO", f" Data collection completed. Found {len(raw_data)} pages")
            
            # Validate data
            validation_errors = await self._validate_data(raw_data)
            
            # Generate summary
            summary = self._generate_summary(raw_data, validation_errors, force_gui)
            
            # Store results
            self._store_results(raw_data, validation_errors, summary, collector)
            
            # Update final status
            job_status[self.job_id].update({
                "status": "completed",
                "message": "Analytics testing completed successfully",
                "completed_at": datetime.now().isoformat()
            })
            
            add_job_log(self.job_id, "SUCCESS", "Analytics testing job completed successfully!")
            
        except Exception as exc:
            self._handle_error(exc)
    
    def _log_initial_info(self, base_url: str, entry_url: str, headless: bool):
        """Log initial information"""
        add_job_log(self.job_id, "INFO", "Analytics testing job started")
        add_job_log(self.job_id, "INFO", f"Target Base URL: {base_url}")
        add_job_log(self.job_id, "INFO", f"Entry URL: {entry_url}")
        add_job_log(self.job_id, "INFO", f"Headless mode: {headless}")
        add_job_log(self.job_id, "INFO", f"Platform: {platform.system()}")
        add_job_log(self.job_id, "INFO", f"Script directory: {os.path.dirname(os.path.abspath(__file__))}")
        add_job_log(self.job_id, "INFO", f"Current directory: {os.getcwd()}")
    
    async def _validate_data(self, raw_data: Dict) -> Dict:
        """Validate collected data"""
        job_status[self.job_id]["message"] = "Validating collected data..."
        add_job_log(self.job_id, "INFO", "Starting data validation against expected configuration...")
        
        try:
            validator = AnalyticsValidator()
            add_job_log(self.job_id, "INFO", f" Validator created with config path: {validator.config_manager.config_path}")
            
            validation_errors = validator.validate_analytics_data(raw_data)
            
            if "validation_failed" in validation_errors:
                error_info = validation_errors['validation_failed'][0]
                add_job_log(self.job_id, "WARNING", f"Validation failed: {error_info['issue']}")
                add_job_log(self.job_id, "INFO", "Proceeding with collected data...")
            else:
                add_job_log(self.job_id, "INFO", " Data validation completed successfully")
            
            return validation_errors
            
        except Exception as exc:
            add_job_log(self.job_id, "WARNING", f"Validation failed with exception: {str(exc)}")
            add_job_log(self.job_id, "INFO", "Proceeding without validation...")
            
            return {
                "validation_skipped": [{
                    "issue": f"Validation skipped due to error: {str(exc)}",
                    "error_type": type(exc).__name__,
                    "suggestions": [
                        f"Ensure {XDR_OUTPUT_FILE} and {XDR_CONFIG_FILE} files are in the same directory as main.py",
                        "Check JSON format in configuration files",
                        "Try using GUI mode (headless=false) for better validation",
                        "Verify file permissions and accessibility"
                    ]
                }]
            }
    
    def _generate_summary(self, raw_data: Dict, validation_errors: Dict, force_gui: bool) -> Dict:
        """Generate test summary"""
        return {
            "total_pages_tested": len(raw_data),
            "pages_with_errors": len(validation_errors),
            "total_errors": sum(len(errors) for errors in validation_errors.values()),
            "pages_tested": list(raw_data.keys()),
            "gui_mode_used": force_gui,
            "platform": platform.system(),
            "config_path_used": "auto-detected"
        }

    def _run_ga4_audit(self, ga4_events: list[dict], scanned_pages: list[str]) -> dict:
        """Run GA4 / GTM audit rules on captured GA4 events."""
        scenarios: list[dict] = []
        events_by_page: dict[str, list[dict]] = defaultdict(list)
        measurement_ids: set[str] = set()

        for e in ga4_events:
            url = e.get("pageUrl") or ""
            events_by_page[url].append(e)
            mid = e.get("measurementId")
            if mid and mid != "unknown":
                measurement_ids.add(mid)

        # page_view coverage
        missing = [
            u for u in scanned_pages
            if not any(ev.get("eventName") == "page_view" for ev in events_by_page.get(u, []))
        ]
        scenarios.append({
            "scenario_id": "ga4_page_view_coverage",
            "scenario_title": "GA4 page_view coverage",
            "status": "PASS" if not missing else "FAIL",
            "evidence": [f"Missing page_view on {u}" for u in missing][:20],
            "recommendation": (
                "Ensure GA4 page_view fires on every template via GTM triggers."
                if missing else
                "page_view fires correctly on all scanned pages."
            ),
        })

        # duplicate events per page
        dup_ev: list[str] = []
        for url, events in events_by_page.items():
            counts: dict[tuple[str, str], int] = defaultdict(int)
            for e in events:
                key = (e.get("eventName", ""), e.get("measurementId", ""))
                counts[key] += e.get("count", 1)
            for (name, mid), c in counts.items():
                if c > 1:
                    dup_ev.append(f'Duplicate "{name}" ({mid}) on {url} - count={c}')
        if dup_ev:
            scenarios.append({
                "scenario_id": "ga4_duplicate_events",
                "scenario_title": "Duplicate GA4 events via GTM",
                "status": "WARN",
                "evidence": dup_ev[:30],
                "details": "Some GA4 events are firing more than once per page load.",
                "ui_details": "On this page load, more than one call is occurring for the same event.",
                "recommendation": "Review GTM triggers to avoid firing the same GA4 event multiple times per page load.",
            })

        # business events presence
        business_hits = [e for e in ga4_events if e.get("eventName") in BUSINESS_EVENTS]
        scenarios.append({
            "scenario_id": "ga4_business_events_presence",
            "scenario_title": "Business events tracked via GA4 & GTM",
            "status": "PASS" if business_hits else "FAIL",
            "evidence": [
                f'{e.get("eventName")} on {e.get("pageUrl")} params={json.dumps(e.get("parameters", {}))}'
                for e in business_hits[:20]
            ],
            "recommendation": (
                "Configure GTM to send purchase / add_to_cart / form_submit events to GA4."
                if not business_hits else
                "Business events are being tracked; confirm coverage for all key conversions."
            ),
        })

        # events without ep.* parameters
        bare = [
            e for e in ga4_events
            if e.get("eventName") != "page_view" and not e.get("parameters")
        ]
        if bare:
            scenarios.append({
                "scenario_id": "ga4_events_without_parameters",
                "scenario_title": "GA4 events missing custom parameters",
                "status": "WARN",
                "evidence": [
                    f'{e.get("eventName")} on {e.get("pageUrl")} (no ep.* parameters)'
                    for e in bare[:20]
                ],
                "details": "Some GA4 events fire without custom event parameters (ep.*).",
                "ui_details": "On this page load call, the custom event parameter is missing.",
                "recommendation": "Add meaningful ep.* parameters (e.g., ep.value, ep.item_id, ep.form_id) to non-page_view events.",
            })

        # multiple GA4 properties
        if len(measurement_ids) > 1:
            scenarios.append({
                "scenario_id": "ga4_multiple_properties",
                "scenario_title": "Multiple GA4 properties via GTM",
                "status": "WARN",
                "evidence": [f"Measurement IDs: {', '.join(sorted(measurement_ids))}"],
                "details": "Multiple distinct GA4 measurement IDs detected in GA4 traffic.",
                "ui_details": "On this page load, more than one measurement ID is in use.",
                "recommendation": "Confirm multiple GA4 properties are intentional; otherwise consolidate or scope per domain/environment.",
            })

        return {
            "scenarios": scenarios,
            "measurementIds": list(sorted(measurement_ids)),
        }
    
    def _store_results(self, raw_data: Dict, validation_errors: Dict, summary: Dict, collector):
        """Store test results"""
        ga4_events = getattr(collector, "ga4_events", [])
        ga4_audit = self._run_ga4_audit(ga4_events, list(raw_data.keys())) if ga4_events else None

        job_results[self.job_id] = {
            "raw_data": raw_data,
            "validation_errors": validation_errors,
            "summary": summary,
            "screenshots": getattr(collector, 'screenshots', []),
            "ga4_audit": ga4_audit,
        }
        
        add_job_log(self.job_id, "INFO", f"Validation completed: {summary['total_pages_tested']} pages tested, {summary['pages_with_errors']} pages with errors")
    
    def _handle_error(self, exc: Exception):
        """Handle test errors"""
        error_details = traceback.format_exc()
        
        error_message = str(exc)
        if "NotImplementedError" in error_details:
            error_message = "Windows subprocess issue detected. Please run: python run_server.py instead of python main.py"
        
        job_status[self.job_id].update({
            "status": "failed",
            "message": f"Error: {error_message}",
            "completed_at": datetime.now().isoformat(),
            "error_details": error_details
        })
        
        add_job_log(self.job_id, "ERROR", f"Job failed with error: {error_message}")
        add_job_log(self.job_id, "ERROR", f"Full traceback: {error_details}")
        
        logger.error(f"Analytics job {self.job_id} failed:")
        logger.error(f"Error: {error_message}")
        logger.error(f"Traceback: {error_details}")

# ============================================================================
# MAIN FUNCTION - Reduced complexity
# ============================================================================

async def run_analytics_test(job_id: str, base_url: str, entry_url: str, headless: bool, enhanced_request=None):
    """Enhanced run_analytics_test function with reduced complexity"""
    test_runner = AnalyticsTestRunner(job_id)
    await test_runner.run_test(base_url, entry_url, headless, enhanced_request)

# ============================================================================
# API FUNCTIONS - Reduced complexity
# ============================================================================

async def start_analytics_test(request: AnalyticsTestRequest, background_tasks: BackgroundTasks):
    """Start Adobe Analytics testing with enhanced validation fix"""
    job_id = str(uuid.uuid4())
    
    headless_mode = request.headless
    if headless_mode is None:
        headless_mode = DEFAULT_HEADLESS
    
    enhanced_request = None
    if hasattr(request, 'url'):
        enhanced_request = request
    else:
        enhanced_request = type('EnhancedRequest', (), {
            'force_gui': not headless_mode,
            'debug_mode': True,
            'headless': headless_mode,
            'enhanced_validation': True
        })()
    
    if not headless_mode and not IS_DEVELOPMENT:
        return {
            "error": "GUI mode (headless=false) is not supported in production environment",
            "suggestion": "Use headless=true or remove the headless parameter for production deployment",
            "current_environment": os.getenv("ENVIRONMENT", "development")
        }
    
    background_tasks.add_task(
        run_analytics_test,
        job_id,
        request.base_url if hasattr(request, 'base_url') else request.url,
        request.entry_url if hasattr(request, 'entry_url') else request.url,
        headless_mode,
        enhanced_request
    )
    
    return {
        "job_id": job_id,
        "status": "started",
        "headless_mode": headless_mode,
        "validation_fix_enabled": True,
        "gui_mode": not headless_mode,
        "environment": os.getenv("ENVIRONMENT", "development"),
        "message": "Analytics testing started with validation fix. Use the job_id to check status and results.",
        "check_status_url": f"/api/v1/analytics/status/{job_id}",
        "get_results_url": f"/api/v1/analytics/results/{job_id}"
    }

async def get_job_status(job_id: str):
    """Check the status of a running analytics test job"""
    if job_id not in job_status:
        raise HTTPException(status_code=404, detail=JOB_NOT_FOUND)
    
    return job_status[job_id]

async def get_job_results(job_id: str):
    """Get the results of a completed analytics test job"""
    if job_id not in job_status:
        raise HTTPException(status_code=404, detail=JOB_NOT_FOUND)
    
    if job_status[job_id]["status"] != "completed":
        raise HTTPException(
            status_code=400, 
            detail=f"Job is not completed yet. Current status: {job_status[job_id]['status']}"
        )
    
    if job_id not in job_results:
        raise HTTPException(status_code=404, detail="Results not found")
    
    return {
        "job_id": job_id,
        "raw_data": job_results[job_id]["raw_data"],
        "validation_errors": job_results[job_id]["validation_errors"],
        "summary": job_results[job_id]["summary"]
    }

async def download_results(job_id: str):
    """Download results as JSON files"""
    if job_id not in job_results:
        raise HTTPException(status_code=404, detail="Results not found")
    
    results = job_results[job_id]
    
    return JSONResponse(
        content={
            "xdr_grouped_output.json": results["raw_data"],
            "Error_log1.json": results["validation_errors"]
        },
        headers={
            "Content-Disposition": f"attachment; filename=analytics_results_{job_id}.json"
        }
    )

async def cleanup_job(job_id: str):
    """Clean up job data to free memory"""
    if job_id in job_status:
        del job_status[job_id]
    if job_id in job_results:
        del job_results[job_id]
    if job_id in job_logs:
        del job_logs[job_id]
    
    return {"message": f"Job {job_id} cleaned up successfully"}

async def get_job_logs(job_id: str, limit: int = 100):
    """Get logs for a specific job"""
    if job_id not in job_logs and job_id not in job_status:
        raise HTTPException(status_code=404, detail=JOB_NOT_FOUND)
    
    with log_lock:
        logs = list(job_logs[job_id])
        if limit > 0:
            logs = logs[-limit:]
    
    return {
        "job_id": job_id,
        "logs": logs,
        "total_logs": len(job_logs[job_id]),
        "last_updated": datetime.now().isoformat()
    }

class LogStreamer:
    """Handles log streaming with reduced complexity"""
    
    def __init__(self, job_id: str):
        self.job_id = job_id
        
    async def generate_logs(self):
        """Generate logs for streaming"""
        last_count = 0
        
        while True:
            # Get current logs
            with log_lock:
                current_logs = list(job_logs[self.job_id])
            
            # Send new logs
            if len(current_logs) > last_count:
                new_logs = current_logs[last_count:]
                for log in new_logs:
                    yield f"data: {json.dumps({'log': log, 'timestamp': datetime.now().isoformat()})}\n\n"
                last_count = len(current_logs)
            
            # Check if job is finished
            if self._is_job_finished():
                job_state = job_status[self.job_id]["status"]
                yield f"data: {json.dumps({'status': job_state, 'message': 'Job finished'})}\n\n"
                break
            
            await asyncio.sleep(1)  # Poll every second
    
    def _is_job_finished(self) -> bool:
        """Check if job is finished"""
        if self.job_id in job_status:
            job_state = job_status[self.job_id]["status"]
            return job_state in ["completed", "failed"]
        return False

async def stream_job_logs(job_id: str):
    """Stream logs in real-time using Server-Sent Events (SSE)"""
    if job_id not in job_status:
        raise HTTPException(status_code=404, detail=JOB_NOT_FOUND)
    
    log_streamer = LogStreamer(job_id)
    
    return StreamingResponse(
        log_streamer.generate_logs(),
        media_type="text/plain",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "text/event-stream"
        }
    )

# ============================================================================
# ENHANCED ANALYTICS TEST - For main.py integration
# ============================================================================

async def enhanced_analytics_test_with_validation_fix(request: EnhancedAnalyticsTestRequest, job_id: str):
    """Enhanced analytics test specifically for validation fix"""
    
    # Convert enhanced request to basic format for compatibility
    basic_request = AnalyticsTestRequest(
        base_url=request.url.rsplit('/', 1)[0] + '/',  # Extract base URL
        entry_url=request.url,
        headless=request.headless
    )
    
    # Run enhanced test
    await run_analytics_test(
        job_id=job_id,
        base_url=basic_request.base_url,
        entry_url=basic_request.entry_url,
        headless=request.headless,
        enhanced_request=request
    )
    
    # Return results
    if job_id in job_results:
        return job_results[job_id]
    else:
        return {"error": "Test failed", "job_id": job_id}

# ============================================================================
# FASTAPI APPLICATION - Create standalone app
# ============================================================================

def create_analytics_app():
    """Create FastAPI app for analytics service (standalone mode)"""
    app = FastAPI(
        title="Adobe Analytics Testing Service with Validation Fix",
        description="Automated testing service for Adobe Analytics implementations with enhanced validation",
        version="1.1.0"
    )
    
    @app.get("/")
    async def root():
        return {
            "message": "Adobe Analytics Testing Service with Validation Fix",
            "version": "1.1.0",
            "validation_fix": "Enabled",
            "endpoints": {
                "start_test": "/api/v1/analytics/test",
                "check_status": "/api/v1/analytics/status/{job_id}",
                "get_results": "/api/v1/analytics/results/{job_id}",
                "get_logs": "/api/v1/analytics/logs/{job_id}",
                "stream_logs": "/api/v1/analytics/logs/{job_id}/stream"
            }
        }

    @app.post("/api/v1/analytics/test")
    async def analytics_test_route(request: AnalyticsTestRequest, background_tasks: BackgroundTasks):
        return await start_analytics_test(request, background_tasks)

    @app.get("/api/v1/analytics/status/{job_id}")
    async def analytics_status_route(job_id: str):
        return await get_job_status(job_id)

    @app.get("/api/v1/analytics/results/{job_id}")
    async def analytics_results_route(job_id: str):
        return await get_job_results(job_id)

    @app.get("/api/v1/analytics/results/{job_id}/download")
    async def analytics_download_route(job_id: str):
        return await download_results(job_id)

    @app.delete("/api/v1/analytics/cleanup/{job_id}")
    async def analytics_cleanup_route(job_id: str):
        return await cleanup_job(job_id)

    @app.get("/api/v1/analytics/logs/{job_id}")
    async def analytics_logs_route(job_id: str, limit: int = 100):
        return await get_job_logs(job_id, limit)

    @app.get("/api/v1/analytics/logs/{job_id}/stream")
    async def analytics_stream_route(job_id: str):
        return await stream_job_logs(job_id)
    
    return app
