import asyncio
import os
import sys
import platform
from datetime import datetime
import uuid
import logging
from collections import deque, defaultdict
import threading

# Windows-specific asyncio fix
if platform.system() == "Windows":
    # Set the event loop policy to WindowsProactorEventLoopPolicy to support subprocesses
    if sys.version_info >= (3, 8):
        try:
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
        except AttributeError:
            # Fallback for older Python versions
            pass

# Environment-based configuration
IS_DEVELOPMENT = os.getenv("ENVIRONMENT", "development").lower() == "development"
DEFAULT_HEADLESS = not IS_DEVELOPMENT  # False for dev, True for production

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from typing import Dict, List, Optional
import json

# CRITICAL: Check for dependencies availability - MUST be defined before any functions use them
try:
    from xrapper_module import xrapper
    XRAPPER_AVAILABLE = True
    print("✅ xrapper_module imported successfully")
except ImportError as e:
    XRAPPER_AVAILABLE = False
    print(f"⚠️ xrapper_module not available: {e}")

try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_AVAILABLE = True
    print("✅ playwright imported successfully")
except ImportError as e:
    PLAYWRIGHT_AVAILABLE = False
    print(f"⚠️ playwright not available: {e}")

import time as t
from urllib.parse import urlparse, parse_qs

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Global storage for job results (in production, use Redis or database)
job_results = {}
job_status = {}

# Global log storage with thread-safe deque (stores last 1000 log entries)
job_logs = defaultdict(lambda: deque(maxlen=1000))
log_lock = threading.Lock()

def add_job_log(job_id: str, level: str, message: str):
    """Thread-safe log addition"""
    timestamp = datetime.now().strftime("%I:%M:%S %p")
    log_entry = f"[{timestamp}] {level.upper()}: {message}"
    
    with log_lock:
        job_logs[job_id].append(log_entry)
    
    # Also log to console
    logger.info(f"Job {job_id}: {message}")

# Request/Response Models
class AnalyticsTestRequest(BaseModel):
    base_url: str = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/"
    entry_url: str = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/index.html"
    headless: Optional[bool] = None  # None means use environment default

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

# Async version of xrapper module with Windows compatibility
class AsyncXrapper:
    def __init__(self, base_url):
        self.base_url = base_url
        self.collected_urls = []

    async def extract_links(self, entry_url, headless=None):
        if not PLAYWRIGHT_AVAILABLE:
            raise Exception("Playwright is not available. Please install it with: pip install playwright && playwright install")
            
        if headless is None:
            headless = DEFAULT_HEADLESS
            
        urls = []
        try:
            # Import here to ensure it's available
            from playwright.async_api import async_playwright
            
            async with async_playwright() as p:
                try:
                    # Use chromium with specific launch options for Windows compatibility
                    launch_options = {
                        "headless": headless,
                        "args": [
                            "--no-sandbox",
                            "--disable-setuid-sandbox",
                            "--disable-dev-shm-usage",
                            "--disable-accelerated-2d-canvas",
                            "--no-first-run",
                            "--no-zygote",
                            "--disable-gpu"
                        ]
                    }
                    
                    # On Windows, add specific args
                    if platform.system() == "Windows":
                        launch_options["args"].extend([
                            "--disable-features=TranslateUI",
                            "--disable-ipc-flooding-protection"
                        ])
                    
                    browser = await p.chromium.launch(**launch_options)
                    context = await browser.new_context()
                    page = await context.new_page()
                    
                    # Add timeout and error handling
                    await page.goto(entry_url, timeout=30000)
                    await page.wait_for_load_state("load", timeout=10000)
                    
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

    async def run(self, entry_url, headless=None):
        urls = await self.extract_links(entry_url, headless)
        return urls

# Your existing data collection logic wrapped in an async class
class AsyncAnalyticsCollector:
    def __init__(self, job_id=None):
        self.console = []
        self.url_url = ""
        self.job_id = job_id
    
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
            intraction_element = page.locator("button,a").nth(i)
            href = await intraction_element.get_attribute("href")
            if href is not None and href != "#":
                if all(x not in str(href) for x in ["facebook", "instagram", "youtube", "twitter", "x"]):
                    if await intraction_element.is_visible() and await intraction_element.is_enabled():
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
            await asyncio.sleep(3)
            form_tag = page.locator("input").nth(i)
            if await form_tag.is_visible():
                await form_tag.click()

    async def collect_analytics_data(self, base_url: str, entry_url: str, headless: bool = None):
        if not PLAYWRIGHT_AVAILABLE:
            raise Exception("Playwright is not available. Please install it with: pip install playwright && playwright install")
            
        if headless is None:
            headless = DEFAULT_HEADLESS
            
        self.console = []  # Reset console for each run
        
        try:
            if self.job_id:
                add_job_log(self.job_id, "INFO", "Initializing URL extraction...")
            
            xr = AsyncXrapper(base_url=base_url)
            url_list = await xr.run(entry_url, headless)
            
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
                        # Use the same launch options as AsyncXrapper
                        launch_options = {
                            "headless": headless,
                            "args": [
                                "--no-sandbox",
                                "--disable-setuid-sandbox",
                                "--disable-dev-shm-usage",
                                "--disable-accelerated-2d-canvas",
                                "--no-first-run",
                                "--no-zygote",
                                "--disable-gpu"
                            ]
                        }
                        
                        # On Windows, add specific args
                        if platform.system() == "Windows":
                            launch_options["args"].extend([
                                "--disable-features=TranslateUI",
                                "--disable-ipc-flooding-protection"
                            ])
                        
                        browser = await p.chromium.launch(**launch_options)
                        context = await browser.new_context()
                        page = await context.new_page()
                        
                        # Set up request listener
                        def handle_request(request):
                            self.log_adobe_request_sync(request)
                        
                        page.on("request", handle_request)
                        
                        if self.job_id:
                            add_job_log(self.job_id, "INFO", f"Loading page: {url}")
                        
                        await page.goto(url, timeout=30000)  # 30 second timeout
                        await page.wait_for_load_state("load", timeout=10000)
                        
                        # Test forms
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
                        else:
                            data = {"url": url, "formtype": {"Form": "No"}}
                            self.console.append(data)

                        # Test button interactions
                        button_count = await page.locator("button,a").count()    
                        if button_count != 0:
                            if self.job_id:
                                add_job_log(self.job_id, "INFO", f"Testing {button_count} button interactions")
                            await self.interaction(page, button_count, context)
                        
                        # Get Adobe Data Layer
                        try:
                            demo = await page.evaluate("window.adobeDataLayer")
                            data = {"url": url, "console_data": demo if demo else []}  
                            self.console.append(data)
                        except Exception as e:
                            if self.job_id:
                                add_job_log(self.job_id, "WARNING", f"Could not get adobeDataLayer: {str(e)}")
                            data = {"url": url, "console_data": []}
                            self.console.append(data)
                        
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

# Validation logic
class AnalyticsValidator:
    def __init__(self):
        self.load_config_files()
    
    def load_config_files(self):
        try:
            config_path = "E:\\Xerago programmes\\xdr_json\\xdr_json\\"
            
            # Check if config files exist
            xdr_output_path = f"{config_path}xdr_output.json"
            xdr_path = f"{config_path}xdr.json"
            
            if not os.path.exists(xdr_output_path):
                logger.warning(f"Config file not found: {xdr_output_path}")
                raise FileNotFoundError(f"xdr_output.json not found at {xdr_output_path}")
            
            if not os.path.exists(xdr_path):
                logger.warning(f"Config file not found: {xdr_path}")
                raise FileNotFoundError(f"xdr.json not found at {xdr_path}")
            
            with open(xdr_output_path, "r", encoding="utf-8") as f:
                self.xdr_coredbs = json.load(f)
            
            with open(xdr_path, "r", encoding="utf-8") as f:
                self.xdr_datas_layer = json.load(f)
                
            logger.info("✅ Configuration files loaded successfully")
            
        except FileNotFoundError as e:
            logger.error(f"Configuration file not found: {e}")
            raise HTTPException(status_code=500, detail=f"Configuration file not found: {e}")
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in configuration file: {e}")
            raise HTTPException(status_code=500, detail=f"Invalid JSON in configuration file: {e}")
        except Exception as e:
            logger.error(f"Error loading configuration files: {e}")
            raise HTTPException(status_code=500, detail=f"Error loading configuration files: {e}")
    
    def validate_analytics_data(self, web_data_layers: Dict):
        negative_log = []
        
        for key, value in web_data_layers.items():
            # Form validation logic
            if value.get("formtype", [{}])[0].get("Form") == "Yes":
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
        
        return dict(grouped_data)

async def run_analytics_test(job_id: str, base_url: str, entry_url: str, headless: bool):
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
        
        # Collect analytics data
        collector = AsyncAnalyticsCollector(job_id=job_id)
        add_job_log(job_id, "INFO", "Starting data collection process...")
        
        raw_data = await collector.collect_analytics_data(base_url, entry_url, headless)
        add_job_log(job_id, "INFO", f"✅ Data collection completed. Found {len(raw_data)} pages")
        
        job_status[job_id]["message"] = "Validating collected data..."
        add_job_log(job_id, "INFO", "Starting data validation against expected configuration...")
        
        # Validate data
        try:
            validator = AnalyticsValidator()
            validation_errors = validator.validate_analytics_data(raw_data)
            add_job_log(job_id, "INFO", "✅ Data validation completed")
        except Exception as e:
            add_job_log(job_id, "WARNING", f"Validation failed: {str(e)}")
            add_job_log(job_id, "INFO", "Proceeding without validation...")
            validation_errors = {"validation_skipped": [{"issue": f"Validation skipped due to error: {str(e)}"}]}
        
        # Generate summary
        summary = {
            "total_pages_tested": len(raw_data),
            "pages_with_errors": len(validation_errors),
            "total_errors": sum(len(errors) for errors in validation_errors.values()),
            "pages_tested": list(raw_data.keys())
        }
        
        add_job_log(job_id, "INFO", f"Validation completed: {summary['total_pages_tested']} pages tested, {summary['pages_with_errors']} pages with errors")
        
        # Store results
        job_results[job_id] = {
            "raw_data": raw_data,
            "validation_errors": validation_errors,
            "summary": summary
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

# Individual endpoint functions that can be imported
async def start_analytics_test(request: AnalyticsTestRequest, background_tasks: BackgroundTasks):
    """
    Start Adobe Analytics testing for a website.
    This endpoint runs the same process as your main.py script.
    
    headless parameter:
    - null/not provided: Uses environment default (False for dev, True for production)
    - true: Forces headless mode (no browser window)
    - false: Forces GUI mode (shows browser window) - only works in development
    """
    job_id = str(uuid.uuid4())
    
    # Determine headless mode
    headless_mode = request.headless
    if headless_mode is None:
        headless_mode = DEFAULT_HEADLESS
    
    # Warning if trying to use GUI mode in production
    if not headless_mode and not IS_DEVELOPMENT:
        return {
            "error": "GUI mode (headless=false) is not supported in production environment",
            "suggestion": "Use headless=true or remove the headless parameter for production deployment",
            "current_environment": os.getenv("ENVIRONMENT", "development")
        }
    
    # Start background task
    background_tasks.add_task(
        run_analytics_test,
        job_id,
        request.base_url,
        request.entry_url,
        headless_mode
    )
    
    return {
        "job_id": job_id,
        "status": "started",
        "headless_mode": headless_mode,
        "environment": os.getenv("ENVIRONMENT", "development"),
        "message": "Analytics testing started. Use the job_id to check status and results.",
        "check_status_url": f"/api/v1/analytics/status/{job_id}",
        "get_results_url": f"/api/v1/analytics/results/{job_id}"
    }

async def get_job_status(job_id: str):
    """
    Check the status of a running analytics test job.
    """
    if job_id not in job_status:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return job_status[job_id]

async def get_job_results(job_id: str):
    """
    Get the results of a completed analytics test job.
    Returns the same data as your xdr_grouped_output.json and Error_log1.json files.
    """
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
    """
    Download results as JSON files (similar to your original output files).
    """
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
    """
    Clean up job data to free memory.
    """
    if job_id in job_status:
        del job_status[job_id]
    if job_id in job_results:
        del job_results[job_id]
    if job_id in job_logs:
        del job_logs[job_id]
    
    return {"message": f"Job {job_id} cleaned up successfully"}

async def get_job_logs(job_id: str, limit: int = 100):
    """
    Get logs for a specific job in the format:
    [1:45:22 PM] INFO: Initializing Xrapper for project...
    """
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
    """
    Stream logs in real-time using Server-Sent Events (SSE)
    """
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

# Create FastAPI app for analytics service (standalone mode)
def create_analytics_app():
    app = FastAPI(
        title="Adobe Analytics Testing Service",
        description="Automated testing service for Adobe Analytics implementations",
        version="1.0.0"
    )
    
    # API Endpoints using the individual functions
    @app.get("/")
    async def root():
        return {
            "message": "Adobe Analytics Testing Service",
            "version": "1.0.0",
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