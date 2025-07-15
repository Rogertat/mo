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

# Windows-specific asyncio fix
if platform.system() == "Windows":
    # Set the event loop policy to WindowsProactorEventLoopPolicy to support subprocesses
    if sys.version_info >= (3, 8):
        try:
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        except AttributeError:
            # Fallback for older Python versions
            pass

# Environment-based configuration with GUI support for validation fix
IS_DEVELOPMENT = os.getenv("ENVIRONMENT", "development").lower() == "development"
DEFAULT_HEADLESS = not IS_DEVELOPMENT  # False for dev, True for production

# Set display for GUI operations (critical for validation fix)
if not os.getenv("DISPLAY") and platform.system() == "Linux":
    os.environ["DISPLAY"] = ":99"

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from typing import Dict, List, Optional
import time as t
from urllib.parse import urlparse, parse_qs

# Configure logging first
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# CRITICAL: Check for dependencies availability - MUST be defined before any functions use them
try:
    from xrapper_module import xrapper
    XRAPPER_AVAILABLE = True
    logger.info("✅ xrapper_module imported successfully")
except ImportError as e:
    XRAPPER_AVAILABLE = False
    logger.warning(f"⚠️ xrapper_module not available: {e}")

try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_AVAILABLE = True
    logger.info("✅ playwright imported successfully")
except ImportError as e:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning(f"⚠️ playwright not available: {e}")

# Global storage for job results (in production, use Redis or database)
job_results = {}
job_status = {}

# Global log storage with thread-safe deque (stores last 1000 log entries)
job_logs = defaultdict(lambda: deque(maxlen=1000))
log_lock = threading.Lock()

def add_job_log(job_id: str, level: str, message: str):
    """Thread-safe log addition"""
    timestamp = datetime.now().strftime("%I:%M:%S %p")
    log_entry = "[%s] %s: %s" % (timestamp, level.upper(), message)
    
    with log_lock:
        job_logs[job_id].append(log_entry)
    
    # Also log to console
    logger.info("Job %s: %s", job_id, message)

# Request/Response Models
class AnalyticsTestRequest(BaseModel):
    base_url: str = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/"
    entry_url: str = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/index.html"
    headless: Optional[bool] = None  # None means use environment default

# Enhanced request model for validation fix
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
    status: str  # "running", "completed", "failed"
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

# Enhanced browser setup for validation fix
def get_browser_args(use_gui: bool = False):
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
        # GUI mode args for better validation
        base_args.extend([
            "--start-maximized",
            "--enable-automation",
            "--disable-popup-blocking",
            "--enable-accelerated-2d-canvas",
            "--enable-gpu",
            "--enable-webgl"
        ])
    else:
        # Headless mode args
        base_args.extend([
            "--disable-accelerated-2d-canvas",
            "--no-first-run",
            "--no-zygote",
            "--disable-gpu"
        ])
    
    # Windows-specific args
    if platform.system() == "Windows":
        base_args.extend([
            "--disable-features=TranslateUI",
            "--disable-ipc-flooding-protection"
        ])
    
    return base_args

# Async version of xrapper module with validation fix
class AsyncXrapper:
    def __init__(self, base_url):
        self.base_url = base_url
        self.collected_urls = []

    async def extract_links(self, entry_url, headless=None, force_gui=False):
        if not PLAYWRIGHT_AVAILABLE:
            raise Exception("Playwright is not available. Please install it with: pip install playwright && playwright install")
            
        if headless is None:
            headless = DEFAULT_HEADLESS
        
        # Force GUI mode for better link extraction if requested
        use_gui = force_gui or not headless
        
        urls = []
        try:
            # Import here to ensure it's available
            from playwright.async_api import async_playwright
            
            async with async_playwright() as p:
                try:
                    # Use enhanced browser configuration
                    launch_options = {
                        "headless": not use_gui,
                        "args": get_browser_args(use_gui)
                    }
                    
                    browser = await p.chromium.launch(**launch_options)
                    
                    # Enhanced context for validation
                    context = await browser.new_context(
                        viewport={'width': 1366, 'height': 768},
                        user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                    )
                    page = await context.new_page()
                    
                    # Add timeout and error handling
                    await page.goto(entry_url, timeout=30000)
                    await page.wait_for_load_state("load", timeout=10000)
                    
                    # Additional wait for dynamic content
                    await page.wait_for_timeout(2000)
                    
                    url_count = await page.locator("a").count()
                    for i in range(url_count):
                        try:
                            a_tag = page.locator("a").nth(i)
                            if await a_tag.is_visible():
                                href = await a_tag.get_attribute("href")
                                if href and "https" not in href and "#" not in href:
                                    if "index" not in str(href):
                                        full_url = f"{self.base_url}{href}"
                                        urls.append(full_url)
                        except Exception as e:
                            # Skip problematic links
                            continue
                            
                    await browser.close()
                    
                except Exception as e:
                    logger.error(f"Browser launch/operation failed: {str(e)}")
                    raise e
                
        except Exception as e:
            # If link extraction fails, return empty list (will use entry_url only)
            logger.warning(f"Link extraction failed: {str(e)}")
            return []
        
        self.collected_urls = list(set(urls))  
        return self.collected_urls

    async def run(self, entry_url, headless=None, force_gui=False):
        urls = await self.extract_links(entry_url, headless, force_gui)
        return urls

# Enhanced analytics collector with validation fix
class AsyncAnalyticsCollector:
    def __init__(self, job_id=None, force_gui=False, debug_mode=False):
        self.console = []
        self.url_url = ""
        self.job_id = job_id
        self.force_gui = force_gui
        self.debug_mode = debug_mode
        self.screenshots = []
    
    async def inject_validation_fixes(self, page):
        """Inject JavaScript fixes for better validation"""
        if self.debug_mode and self.job_id:
            add_job_log(self.job_id, "INFO", "🔧 Injecting validation fixes...")
        
        # Fix 1: Ensure screen object exists
        await page.add_init_script("""
            if (!window.screen) {
                Object.defineProperty(window, 'screen', {
                    value: {
                        width: 1366,
                        height: 768,
                        availWidth: 1366,
                        availHeight: 728,
                        colorDepth: 24,
                        pixelDepth: 24
                    },
                    writable: false
                });
            }
        """)
        
        # Fix 2: Hide automation flags
        await page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined,
            });
            delete window.callPhantom;
            delete window._phantom;
            delete window.phantom;
        """)
        
        # Fix 3: Ensure localStorage exists
        await page.add_init_script("""
            if (!window.localStorage) {
                window.localStorage = {
                    getItem: (key) => null,
                    setItem: (key, value) => {},
                    removeItem: (key) => {},
                    clear: () => {},
                    length: 0
                };
            }
        """)
        
        # Fix 4: Enhanced error handling
        await page.add_init_script("""
            window._validationEnhanced = true;
            window.addEventListener('error', (e) => {
                console.log('Validation Error Caught:', e.message);
            });
        """)
    
    async def wait_for_analytics_initialization(self, page, timeout=10000):
        """Wait for analytics to properly load"""
        if self.debug_mode and self.job_id:
            add_job_log(self.job_id, "INFO", "⏳ Waiting for analytics initialization...")
        
        try:
            # Wait for common analytics objects
            await page.wait_for_function(
                """
                window.s || 
                (window.dataLayer && window.dataLayer.length > 0) || 
                window.adobe || 
                window.gtag || 
                window.ga ||
                window.adobeDataLayer
                """,
                timeout=timeout
            )
            if self.debug_mode and self.job_id:
                add_job_log(self.job_id, "INFO", "✅ Analytics objects detected")
            return True
        except Exception as e:
            if self.debug_mode and self.job_id:
                add_job_log(self.job_id, "WARNING", f"Analytics wait timeout: {str(e)}")
            return False
    
    async def take_screenshot(self, page, step: str):
        """Take screenshot for debugging"""
        if self.job_id:
            try:
                screenshot_path = f"/tmp/screenshot_{self.job_id}_{step}_{datetime.now().strftime('%H%M%S')}.png"
                await page.screenshot(path=screenshot_path, full_page=True)
                self.screenshots.append(screenshot_path)
                if self.debug_mode:
                    add_job_log(self.job_id, "INFO", f"📸 Screenshot saved: {screenshot_path}")
            except Exception as e:
                if self.debug_mode:
                    add_job_log(self.job_id, "WARNING", f"Screenshot failed: {str(e)}")

    async def intraction_click(self, intraction_element, context):
        def capture_request(request):
            self.capture_adobe_request_sync(request)
        
        context.on("request", capture_request)
        
        async with context.expect_page(timeout=5000) as new_tab_info:
            await intraction_element.click(modifiers=["Control"], timeout=10000, force=True)
        
        await asyncio.sleep(3)
        
        new_tab = await new_tab_info.value
        await new_tab.wait_for_load_state()
        await asyncio.sleep(2)
        
        adobe_data_layer = await new_tab.evaluate("() => window.adobeDataLayer")
        await new_tab.close()
        return adobe_data_layer

    async def interaction(self, page, button_count, context):
        for i in range(1, button_count):
            try:
                intraction_element = page.locator("button,a").nth(i)
                href = await intraction_element.get_attribute("href")
                if href is not None and href != "#":
                    if all(x not in str(href) for x in ["facebook", "instagram", "youtube", "twitter", "x"]):
                        if await intraction_element.is_visible() and await intraction_element.is_enabled():
                            # Enhanced interaction with hover
                            await intraction_element.hover()
                            await page.wait_for_timeout(300)
                            
                            logs = await self.intraction_click(intraction_element, context)
                            if logs:
                                if "Internal Campaign Clicks" in str(logs):
                                    for log in logs:
                                        if log["event"] == "Internal Campaign Clicks":
                                            data = {"url": self.url_url, "button_clicks": {"data": log, "href": href}}
                                            self.console.append(data)
                                else:
                                    data = {"url": self.url_url, "button_clicks": {"data": "No interaction event", "href": href}}
                                    self.console.append(data)
            except Exception as e:
                if self.debug_mode and self.job_id:
                    add_job_log(self.job_id, "WARNING", f"Button interaction failed: {str(e)}")
                continue

    def log_adobe_request_sync(self, request):
        url1 = request.url
        if "/ss" in url1 or "omtrdc.net" in url1 or "metrics.adobe.com" in url1 or "adobedc.net" in url1:
            parsed = urlparse(url1)
            query = parse_qs(parsed.query)
            events = query.get("events", [""])[0]
            
            event1 = []
            try:
                events = str(events).split(",")
                for i in events:
                    event1.append(i)
            except Exception as e:
                event1.append(events)

            data = {"url": self.url_url, "event_name_tracking": {"event": list(set(event1))}}
            self.console.append(data)

    def capture_adobe_request_sync(self, request):
        url1 = request.url
        if "ss" in url1 or "omtrdc.net" in url1 or "metrics.adobe.com" in url1 or "adobedc.net" in url1:
            parsed = urlparse(url1)
            query = parse_qs(parsed.query)
            events = query.get("events", [""])[0]
            
            event1 = []
            try:
                events = str(events).split(",")
                for i in events:
                    event1.append(i)
            except Exception as e:
                event1.append(events)

            data = {"url": self.url_url, "event_name_tracking": {"event": list(set(event1))}}
            self.console.append(data)

    async def form_validation(self, page, form_count, context):
        def capture_request(request):
            self.capture_adobe_request_sync(request)
        
        context.on("request", capture_request)
        
        for i in range(form_count):
            try:
                await asyncio.sleep(1)  # Reduced wait time
                form_tag = page.locator("input").nth(i)
                if await form_tag.is_visible():
                    # Enhanced form interaction
                    await form_tag.click()
                    await page.wait_for_timeout(300)
                    
                    # Fill with realistic data
                    input_type = await form_tag.get_attribute("type") or "text"
                    if input_type == "email":
                        await form_tag.fill("test@example.com")
                    elif input_type == "tel":
                        await form_tag.fill("+1234567890")
                    elif input_type in ["text", "search"]:
                        await form_tag.fill("test input")
                    
                    # Trigger events
                    await form_tag.dispatch_event("input")
                    await form_tag.dispatch_event("change")
                    await form_tag.dispatch_event("blur")
            except Exception as e:
                if self.debug_mode and self.job_id:
                    add_job_log(self.job_id, "WARNING", f"Form input {i} failed: {str(e)}")
                continue

    async def collect_analytics_data(self, base_url: str, entry_url: str, headless: bool = None):
        if not PLAYWRIGHT_AVAILABLE:
            raise Exception("Playwright is not available. Please install it with: pip install playwright && playwright install")
            
        if headless is None:
            headless = DEFAULT_HEADLESS
        
        # Determine if we should use GUI mode for validation fix
        use_gui = self.force_gui or not headless
        
        if use_gui and platform.system() == "Linux":
            # Verify display is available
            try:
                result = subprocess.run(["xdpyinfo", "-display", ":99"], 
                                      capture_output=True, timeout=5)
                if result.returncode == 0:
                    if self.job_id:
                        add_job_log(self.job_id, "INFO", "✅ GUI mode available - Display :99 ready")
                    os.environ["DISPLAY"] = ":99"
                else:
                    if self.job_id:
                        add_job_log(self.job_id, "WARNING", "⚠️ GUI mode requested but display not available, using headless")
                    use_gui = False
            except Exception as e:
                if self.job_id:
                    add_job_log(self.job_id, "WARNING", f"Display check failed: {str(e)}, using headless")
                use_gui = False
            
        self.console = []  # Reset console for each run
        
        try:
            if self.job_id:
                add_job_log(self.job_id, "INFO", "Initializing URL extraction...")
                if use_gui:
                    add_job_log(self.job_id, "INFO", "🖥️ Using GUI mode for better validation")
            
            xr = AsyncXrapper(base_url=base_url)
            url_list = await xr.run(entry_url, not use_gui, self.force_gui)  # Pass force_gui
            
            if self.job_id:
                add_job_log(self.job_id, "INFO", f"Found {len(url_list)} URLs to test: {url_list}")
            
            if not url_list:
                if self.job_id:
                    add_job_log(self.job_id, "WARNING", "No URLs found, testing entry URL only")
                url_list = [entry_url]
            
            # Import playwright here to ensure it's available
            from playwright.async_api import async_playwright
            
            for idx, url in enumerate(url_list, 1):
                if self.job_id:
                    add_job_log(self.job_id, "INFO", f"Testing page {idx}/{len(url_list)}: {url}")
                
                self.url_url = url
                async with async_playwright() as p:
                    try:
                        # Use enhanced browser configuration
                        launch_options = {
                            "headless": not use_gui,
                            "args": get_browser_args(use_gui)
                        }
                        
                        browser = await p.chromium.launch(**launch_options)
                        
                        # Enhanced context for validation
                        context = await browser.new_context(
                            viewport={'width': 1366, 'height': 768},
                            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                            permissions=['geolocation', 'notifications'],
                            locale='en-US',
                            timezone_id='America/New_York',
                            java_script_enabled=True
                        )
                        page = await context.new_page()
                        
                        # Inject validation fixes
                        await self.inject_validation_fixes(page)
                        
                        # Set up request listener
                        def handle_request(request):
                            self.log_adobe_request_sync(request)
                        
                        page.on("request", handle_request)
                        
                        if self.job_id:
                            add_job_log(self.job_id, "INFO", f"Loading page: {url}")
                        
                        await page.goto(url, timeout=30000)  # 30 second timeout
                        await page.wait_for_load_state("load", timeout=10000)
                        
                        # Take initial screenshot
                        await self.take_screenshot(page, f"initial_load_{idx}")
                        
                        # Wait for analytics initialization
                        await self.wait_for_analytics_initialization(page)
                        
                        # Additional wait for analytics to fully load
                        await page.wait_for_timeout(5000)
                        
                        # Test forms with enhanced interaction
                        inputs = page.locator("input")
                        form_count = await inputs.count()
                        input_count = 0
                        
                        for i in range(form_count):
                            input_tag = page.locator("input").nth(i)
                            if await input_tag.is_visible():
                                input_count += 1
                        
                        if input_count >= 2:
                            if self.job_id:
                                add_job_log(self.job_id, "INFO", f"Testing {input_count} form inputs")
                            await self.form_validation(page, input_count, context)
                            data = {"url": url, "formtype": {"Form": "Yes"}}
                            self.console.append(data)
                            
                            # Take screenshot after form interaction
                            await self.take_screenshot(page, f"form_filled_{idx}")
                        else:
                            data = {"url": url, "formtype": {"Form": "No"}}
                            self.console.append(data)

                        # Test button interactions with enhanced approach
                        button_count = await page.locator("button,a").count()    
                        if button_count != 0:
                            if self.job_id:
                                add_job_log(self.job_id, "INFO", f"Testing {button_count} button interactions")
                            await self.interaction(page, button_count, context)
                            
                            # Take screenshot after button interactions
                            await self.take_screenshot(page, f"buttons_clicked_{idx}")
                        
                        # Get Adobe Data Layer with better error handling
                        try:
                            demo = await page.evaluate("window.adobeDataLayer")
                            data = {"url": url, "console_data": demo if demo else []}  
                            self.console.append(data)
                        except Exception as e:
                            if self.job_id:
                                add_job_log(self.job_id, "WARNING", f"Could not get adobeDataLayer: {str(e)}")
                            data = {"url": url, "console_data": []}
                            self.console.append(data)
                        
                        # Take final screenshot
                        await self.take_screenshot(page, f"final_state_{idx}")
                        
                        await browser.close()
                        
                        if self.job_id:
                            add_job_log(self.job_id, "INFO", f"✅ Completed testing page {idx}/{len(url_list)}")
                            
                    except Exception as e:
                        if self.job_id:
                            add_job_log(self.job_id, "ERROR", f"Error testing page {url}: {str(e)}")
                        # Continue with next page
                        continue
            
            if self.job_id:
                add_job_log(self.job_id, "INFO", "Processing collected data...")
            
            return self.process_collected_data()
            
        except Exception as e:
            if self.job_id:
                add_job_log(self.job_id, "ERROR", f"Critical error in collect_analytics_data: {str(e)}")
            raise e

    def process_collected_data(self):
        grouped = defaultdict(lambda: defaultdict(list))
        
        for entry in self.console:
            url = entry['url']
            for key, value in entry.items():
                if key == "url":
                    continue

                if key == "event_name_tracking":
                    grouped[url]["event_name_tracking"].extend(value.get("event", []))
                elif key == "formtype":
                    grouped[url]["formtype"].append(value)
                elif key == "console_data":
                    grouped[url]["console_data"].extend(value)
                elif key == "button_clicks":
                    data = value["data"]
                    if isinstance(data, dict) and data.get("event") == "Internal Campaign Clicks":
                        cta_data = {}
                        for k, val in data.get("CTA", {}).items():
                            if isinstance(val, str):
                                cta_data[k] = val.strip()
                            else:
                                cta_data[k] = val
                        cta_data["href"] = value.get("href", "")
                        grouped[url]["internal_campaign_clicks"].append(cta_data)            
                    elif data == "No interaction event":
                        grouped[url]["no_interaction_clicks"].append({
                            "href": value["href"]
                        })
                    else:
                        grouped[url]["other_button_clicks"].append(value)

        # Remove duplicate events
        for url in grouped:
            if "event_name_tracking" in grouped[url]:
                grouped[url]["event_name_tracking"] = list(set(grouped[url]["event_name_tracking"]))
        
        return {url: dict(grouped[url]) for url in grouped}

# FIXED: Enhanced validation logic with configurable path handling
class AnalyticsValidator:
    def __init__(self, config_path=None):
        self.config_path = config_path or self.get_config_path()
        self.xdr_coredbs = None
        self.xdr_datas_layer = None
        self.load_config_files()
    
    def get_config_path(self):
        """Get configuration file path - FIXED to check current directory first"""
        # Get the directory where this script is located
        script_dir = os.path.dirname(os.path.abspath(__file__))
        
        # Possible config file locations in order of preference
        possible_paths = [
            # Same directory as script (main.py directory)
            script_dir,
            # Current working directory
            os.getcwd(),
            # Environment variable
            os.getenv("XDR_CONFIG_PATH", ""),
            # Config subdirectory in script dir
            os.path.join(script_dir, "config"),
            # Config subdirectory in current dir
            os.path.join(os.getcwd(), "config"),
            # xdr_json subdirectory
            os.path.join(script_dir, "xdr_json"),
            os.path.join(os.getcwd(), "xdr_json"),
            # App directory (for containers)
            "/app",
            "/app/config",
            # Original Windows path (fallback)
            "E:\\Xerago programmes\\xdr_json\\xdr_json\\"
        ]
        
        for path in possible_paths:
            if path and os.path.exists(path):
                # Check if required files exist in this path
                xdr_output_path = os.path.join(path, "xdr_output.json")
                xdr_path = os.path.join(path, "xdr.json")
                
                if os.path.exists(xdr_output_path) and os.path.exists(xdr_path):
                    logger.info(f"✅ Found config files in: {path}")
                    return path
        
        # If no path with both files found, return script directory as default
        logger.warning(f"⚠️ Config files not found, using script directory: {script_dir}")
        return script_dir
    
    def load_config_files(self):
        try:
            # Build full paths to config files
            xdr_output_path = os.path.join(self.config_path, "xdr_output.json")
            xdr_path = os.path.join(self.config_path, "xdr.json")
            
            logger.info(f"🔍 Looking for config files in: {self.config_path}")
            logger.info(f"📄 xdr_output.json path: {xdr_output_path}")
            logger.info(f"📄 xdr.json path: {xdr_path}")
            
            # Check if files exist
            if not os.path.exists(xdr_output_path):
                logger.warning(f"❌ Config file not found: {xdr_output_path}")
                self.create_default_xdr_output(xdr_output_path)
            
            if not os.path.exists(xdr_path):
                logger.warning(f"❌ Config file not found: {xdr_path}")
                self.create_default_xdr(xdr_path)
            
            # Load the files
            try:
                with open(xdr_output_path, "r", encoding="utf-8") as f:
                    self.xdr_coredbs = json.load(f)
                logger.info(f"✅ Loaded xdr_output.json: {len(self.xdr_coredbs)} items")
            except Exception as e:
                logger.error(f"❌ Failed to load xdr_output.json: {str(e)}")
                raise e
            
            try:
                with open(xdr_path, "r", encoding="utf-8") as f:
                    self.xdr_datas_layer = json.load(f)
                logger.info(f"✅ Loaded xdr.json: {len(self.xdr_datas_layer)} items")
            except Exception as e:
                logger.error(f"❌ Failed to load xdr.json: {str(e)}")
                raise e
                
            logger.info(f"✅ Configuration files loaded successfully from: {self.config_path}")
            
        except FileNotFoundError as e:
            logger.error(f"Configuration file not found: {e}")
            raise HTTPException(status_code=500, detail=f"Configuration file not found: {e}")
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in configuration file: {e}")
            raise HTTPException(status_code=500, detail=f"Invalid JSON in configuration file: {e}")
        except Exception as e:
            logger.error(f"Error loading configuration files: {e}")
            raise HTTPException(status_code=500, detail=f"Error loading configuration files: {e}")
    
    def create_default_xdr_output(self, path):
        """Create default xdr_output.json"""
        default_config = [
            {
                "Datalayer Trigger": "Form Load",
                "Event": "event1,event10",
                "Description": "Form load tracking"
            },
            {
                "Datalayer Trigger": "Form Start", 
                "Event": "event2",
                "Description": "Form start tracking"
            },
            {
                "Datalayer Trigger": "Page Load",
                "Event": "event3",
                "Description": "Page load tracking"
            },
            {
                "Datalayer Trigger": "Internal Campaign Clicks",
                "Event": "event11",
                "Description": "Internal campaign click tracking"
            }
        ]
        
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(default_config, f, indent=2)
        logger.info(f"📄 Created default xdr_output.json at: {path}")
    
    def create_default_xdr(self, path):
        """Create default xdr.json"""
        default_config = [
            {
                "label": "Form Load",
                "event": "Form Load",
                "form": {
                    "form_name": "string",
                    "form_type": "string", 
                    "form_section": "string"
                }
            },
            {
                "label": "Form Start",
                "event": "Form Start",
                "form": {
                    "form_name": "string",
                    "form_type": "string"
                }
            },
            {
                "label": "Page Load",
                "event": "Page Load",
                "page": {
                    "page_name": "string",
                    "page_type": "string",
                    "page_section": "string"
                }
            }
        ]
        
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(default_config, f, indent=2)
        logger.info(f"📄 Created default xdr.json at: {path}")
    
    def validate_analytics_data(self, web_data_layers: Dict):
        """Enhanced validation with better error handling"""
        negative_log = []
        
        try:
            # Ensure configs are loaded
            if not self.xdr_coredbs or not self.xdr_datas_layer:
                logger.error("❌ Configuration files not properly loaded")
                return {
                    "validation_failed": [{
                        "issue": "Configuration files not properly loaded",
                        "config_path": self.config_path,
                        "xdr_coredbs_loaded": self.xdr_coredbs is not None,
                        "xdr_datas_layer_loaded": self.xdr_datas_layer is not None
                    }]
                }
            
            logger.info(f"🔍 Starting validation with {len(web_data_layers)} pages")
            
            for key, value in web_data_layers.items():
                logger.info(f"📄 Validating page: {key}")
                
                # Form validation logic
                if value.get("formtype", [{}])[0].get("Form") == "Yes":
                    logger.info(f"   📝 Form page detected")
                    
                    if "form load" in str(value.get("console_data", [])).lower():
                        for console_data_value in value.get("console_data", []):
                            if console_data_value.get("event") == "Form Load":
                                if "form load" in str(self.xdr_datas_layer).lower():
                                    for xdr_data_vaue in self.xdr_datas_layer:
                                        if xdr_data_vaue.get("label") == console_data_value["event"]:
                                            form_load_dimension = xdr_data_vaue.get("form", {})
                                            
                                            if all(str(k).lower() in str(form_load_dimension).lower() 
                                                  for k in console_data_value.get("form", {}).keys()):
                                                if all(str(v).strip() != "" 
                                                      for v in console_data_value.get("form", {}).values()):
                                                    for xdr_coredb_value in self.xdr_coredbs:
                                                        if xdr_coredb_value.get("Datalayer Trigger") == "Form Load":
                                                            if xdr_coredb_value.get("Event") not in value.get("event_name_tracking", []):
                                                                data = {"url": key, "issue": f"Event name is missing for {console_data_value['event']}"}
                                                                negative_log.append(data)
                                                else:
                                                    data = {"url": key, "issue": f"Dimension values is missing for {console_data_value['event']}"}
                                                    negative_log.append(data)
                                            else:
                                                data = {"url": key, "issue": f"Dimension is missing in {console_data_value['event']}"}
                                                negative_log.append(data)
                    else:
                        data = {"url": key, "issue": "Formload is missing since it is form page"}
                        negative_log.append(data)
                    
                    # Form Start validation
                    if "form start" not in str(value.get("console_data", [])).lower():
                        data = {"url": key, "issue": "Formstart is missing since it is form page"}
                        negative_log.append(data)
                
                # Page Load validation
                if "page load" not in str(value.get("console_data", [])).lower():
                    data = {"url": key, "issue": "Page Load is missing"}
                    negative_log.append(data)
                
                # Button interaction validation
                if "no_interaction_clicks" in value:
                    href = [click.get("href") for click in value["no_interaction_clicks"]]
                    data = {"url": key, "issue": f"No Button interaction for these links {list(set(href))} from the url"}
                    negative_log.append(data)
            
            # Group by URL
            grouped_data = defaultdict(list)
            for item in negative_log:
                grouped_data[item['url']].append({'issue': item['issue']})
            
            logger.info(f"✅ Validation completed: {len(grouped_data)} pages with issues")
            return dict(grouped_data)
            
        except Exception as e:
            # Return detailed error instead of empty result
            logger.error(f"Validation error: {str(e)}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            return {
                "validation_failed": [{
                    "issue": f"Validation failed due to error: {str(e)}",
                    "error_type": type(e).__name__,
                    "traceback": traceback.format_exc(),
                    "config_path": self.config_path,
                    "current_directory": os.getcwd(),
                    "script_directory": os.path.dirname(os.path.abspath(__file__)),
                    "suggestions": [
                        "Ensure xdr_output.json and xdr.json exist in the same directory as the script",
                        "Check JSON format in configuration files",
                        "Verify file permissions",
                        "Try using absolute paths"
                    ]
                }]
            }

# Enhanced run_analytics_test function
async def run_analytics_test(job_id: str, base_url: str, entry_url: str, headless: bool, enhanced_request=None):
    try:
        job_status[job_id] = {
            "status": "running",
            "message": "Starting analytics data collection...",
            "started_at": datetime.now().isoformat()
        }
        
        add_job_log(job_id, "INFO", "Analytics testing job started")
        add_job_log(job_id, "INFO", f"Target Base URL: {base_url}")
        add_job_log(job_id, "INFO", f"Entry URL: {entry_url}")
        add_job_log(job_id, "INFO", f"Headless mode: {headless}")
        add_job_log(job_id, "INFO", f"Platform: {platform.system()}")
        add_job_log(job_id, "INFO", f"Script directory: {os.path.dirname(os.path.abspath(__file__))}")
        add_job_log(job_id, "INFO", f"Current directory: {os.getcwd()}")
        
        # Enhanced mode detection
        force_gui = False
        debug_mode = False
        if enhanced_request:
            force_gui = enhanced_request.force_gui or not enhanced_request.headless
            debug_mode = enhanced_request.debug_mode
            add_job_log(job_id, "INFO", f"Enhanced mode: GUI={force_gui}, Debug={debug_mode}")
        
        # Force set Windows event loop policy if needed
        if platform.system() == "Windows":
            import asyncio
            current_policy = asyncio.get_event_loop_policy()
            add_job_log(job_id, "INFO", f"Current event loop policy: {current_policy.__class__.__name__}")
            
            if not isinstance(current_policy, asyncio.WindowsProactorEventLoopPolicy):
                try:
                    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
                    add_job_log(job_id, "INFO", "✅ Switched to Windows ProactorEventLoopPolicy")
                except Exception as e:
                    add_job_log(job_id, "WARNING", f"Could not set Windows event loop policy: {e}")
        
        # Check if required modules are available
        try:
            add_job_log(job_id, "INFO", "Checking required dependencies...")
            
            if not PLAYWRIGHT_AVAILABLE:
                raise Exception("Playwright is not available. Please install it with: pip install playwright && playwright install")
            
            add_job_log(job_id, "INFO", "✅ Playwright available")
            
            if not XRAPPER_AVAILABLE:
                add_job_log(job_id, "WARNING", "Xrapper module not available, using built-in AsyncXrapper")
            else:
                add_job_log(job_id, "INFO", "✅ Xrapper module available")
                
        except Exception as e:
            raise Exception(f"Dependency check failed: {str(e)}")
        
        # Validate URLs
        add_job_log(job_id, "INFO", "Validating URLs...")
        if not base_url or not entry_url:
            raise Exception("Base URL and Entry URL are required")
        
        if not base_url.startswith(('http://', 'https://')):
            raise Exception(f"Invalid base URL format: {base_url}")
            
        if not entry_url.startswith(('http://', 'https://')):
            raise Exception(f"Invalid entry URL format: {entry_url}")
        
        add_job_log(job_id, "INFO", "✅ URLs validated successfully")
        
        # Update status
        job_status[job_id]["message"] = "Initializing web scraping..."
        add_job_log(job_id, "INFO", "Initializing AsyncAnalyticsCollector...")
        
        # Test Playwright initialization first
        add_job_log(job_id, "INFO", "Testing Playwright initialization...")
        try:
            from playwright.async_api import async_playwright
            async with async_playwright() as p:
                add_job_log(job_id, "INFO", "✅ Playwright initialization successful")
        except Exception as e:
            add_job_log(job_id, "ERROR", f"Playwright initialization failed: {str(e)}")
            if "NotImplementedError" in str(e):
                raise Exception("Windows subprocess issue detected. Please run the server using run_server.py instead of main.py")
            else:
                raise Exception(f"Playwright initialization failed: {str(e)}")
        
        # Collect analytics data with enhancements
        collector = AsyncAnalyticsCollector(job_id=job_id, force_gui=force_gui, debug_mode=debug_mode)
        add_job_log(job_id, "INFO", "Starting data collection process...")
        
        raw_data = await collector.collect_analytics_data(base_url, entry_url, headless)
        add_job_log(job_id, "INFO", f"✅ Data collection completed. Found {len(raw_data)} pages")
        
        job_status[job_id]["message"] = "Validating collected data..."
        add_job_log(job_id, "INFO", "Starting data validation against expected configuration...")
        
        # Enhanced validation with fixed config path handling
        try:
            # Create validator without explicit path - it will find the config files automatically
            validator = AnalyticsValidator()
            add_job_log(job_id, "INFO", f"✅ Validator created with config path: {validator.config_path}")
            
            validation_errors = validator.validate_analytics_data(raw_data)
            
            # Check if validation actually worked
            if "validation_failed" in validation_errors:
                error_info = validation_errors['validation_failed'][0]
                add_job_log(job_id, "WARNING", f"Validation failed: {error_info['issue']}")
                add_job_log(job_id, "INFO", "Proceeding with collected data...")
            else:
                add_job_log(job_id, "INFO", "✅ Data validation completed successfully")
                
        except Exception as e:
            add_job_log(job_id, "WARNING", f"Validation failed with exception: {str(e)}")
            add_job_log(job_id, "INFO", "Proceeding without validation...")
            
            validation_errors = {
                "validation_skipped": [{
                    "issue": f"Validation skipped due to error: {str(e)}",
                    "error_type": type(e).__name__,
                    "error_details": str(e),
                    "suggestions": [
                        "Ensure xdr_output.json and xdr.json files are in the same directory as main.py",
                        "Check JSON format in configuration files",
                        "Try using GUI mode (headless=false) for better validation",
                        "Verify file permissions and accessibility"
                    ]
                }]
            }
        
        # Generate summary
        summary = {
            "total_pages_tested": len(raw_data),
            "pages_with_errors": len(validation_errors),
            "total_errors": sum(len(errors) for errors in validation_errors.values()),
            "pages_tested": list(raw_data.keys()),
            "gui_mode_used": force_gui,
            "platform": platform.system(),
            "config_path_used": getattr(AnalyticsValidator(), 'config_path', 'unknown')
        }
        
        add_job_log(job_id, "INFO", f"Validation completed: {summary['total_pages_tested']} pages tested, {summary['pages_with_errors']} pages with errors")
        
        # Store results
        job_results[job_id] = {
            "raw_data": raw_data,
            "validation_errors": validation_errors,
            "summary": summary,
            "screenshots": getattr(collector, 'screenshots', [])
        }
        
        job_status[job_id].update({
            "status": "completed",
            "message": "Analytics testing completed successfully",
            "completed_at": datetime.now().isoformat()
        })
        
        add_job_log(job_id, "SUCCESS", "Analytics testing job completed successfully!")
        
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        
        error_message = str(e)
        if "NotImplementedError" in error_details:
            error_message = "Windows subprocess issue detected. Please run: python run_server.py instead of python main.py"
        
        job_status[job_id].update({
            "status": "failed",
            "message": f"Error: {error_message}",
            "completed_at": datetime.now().isoformat(),
            "error_details": error_details
        })
        
        add_job_log(job_id, "ERROR", f"Job failed with error: {error_message}")
        add_job_log(job_id, "ERROR", f"Full traceback: {error_details}")
        
        # Also log to console for debugging
        logger.error(f"Analytics job {job_id} failed:")
        logger.error(f"Error: {error_message}")
        logger.error(f"Traceback: {error_details}")

# Enhanced start_analytics_test function with validation fix
async def start_analytics_test(request: AnalyticsTestRequest, background_tasks: BackgroundTasks):
    """
    Start Adobe Analytics testing with enhanced validation fix.
    """
    job_id = str(uuid.uuid4())
    
    # Determine headless mode
    headless_mode = request.headless
    if headless_mode is None:
        headless_mode = DEFAULT_HEADLESS
    
    # For validation fix, convert to enhanced request
    enhanced_request = None
    if hasattr(request, 'url'):
        # If it's already an enhanced request
        enhanced_request = request
    else:
        # Convert basic request to enhanced for better validation
        enhanced_request = type('EnhancedRequest', (), {
            'force_gui': not headless_mode,  # Use GUI mode for better validation
            'debug_mode': True,
            'headless': headless_mode,
            'enhanced_validation': True
        })()
    
    # Warning if trying to use GUI mode in production
    if not headless_mode and not IS_DEVELOPMENT:
        return {
            "error": "GUI mode (headless=false) is not supported in production environment",
            "suggestion": "Use headless=true or remove the headless parameter for production deployment",
            "current_environment": os.getenv("ENVIRONMENT", "development")
        }
    
    # Start background task with enhancement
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

# Keep all your existing endpoint functions (get_job_status, get_job_results, etc.)
async def get_job_status(job_id: str):
    """Check the status of a running analytics test job."""
    if job_id not in job_status:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return job_status[job_id]

async def get_job_results(job_id: str):
    """Get the results of a completed analytics test job."""
    if job_id not in job_status:
        raise HTTPException(status_code=404, detail="Job not found")
    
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
    """Download results as JSON files."""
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
    """Clean up job data to free memory."""
    if job_id in job_status:
        del job_status[job_id]
    if job_id in job_results:
        del job_results[job_id]
    if job_id in job_logs:
        del job_logs[job_id]
    
    return {"message": f"Job {job_id} cleaned up successfully"}

async def get_job_logs(job_id: str, limit: int = 100):
    """Get logs for a specific job."""
    if job_id not in job_logs and job_id not in job_status:
        raise HTTPException(status_code=404, detail="Job not found")
    
    with log_lock:
        logs = list(job_logs[job_id])
        if limit > 0:
            logs = logs[-limit:]  # Get last N logs
    
    return {
        "job_id": job_id,
        "logs": logs,
        "total_logs": len(job_logs[job_id]),
        "last_updated": datetime.now().isoformat()
    }

async def stream_job_logs(job_id: str):
    """Stream logs in real-time using Server-Sent Events (SSE)"""
    if job_id not in job_status:
        raise HTTPException(status_code=404, detail="Job not found")
    
    async def generate_logs():
        last_count = 0
        while True:
            with log_lock:
                current_logs = list(job_logs[job_id])
                
            # Send new logs since last check
            if len(current_logs) > last_count:
                new_logs = current_logs[last_count:]
                for log in new_logs:
                    yield f"data: {json.dumps({'log': log, 'timestamp': datetime.now().isoformat()})}\n\n"
                last_count = len(current_logs)
            
            # Check if job is completed
            if job_id in job_status:
                job_state = job_status[job_id]["status"]
                if job_state in ["completed", "failed"]:
                    yield f"data: {json.dumps({'status': job_state, 'message': 'Job finished'})}\n\n"
                    break
            
            await asyncio.sleep(1)  # Poll every second
    
    return StreamingResponse(
        generate_logs(),
        media_type="text/plain",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "text/event-stream"
        }
    )

# Enhanced analytics test function for main.py integration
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

# Create FastAPI app for analytics service (standalone mode)
def create_analytics_app():
    app = FastAPI(
        title="Adobe Analytics Testing Service with Validation Fix",
        description="Automated testing service for Adobe Analytics implementations with enhanced validation",
        version="1.1.0"
    )
    
    # API Endpoints using the individual functions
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