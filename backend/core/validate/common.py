"""Shared validation helpers for XRapper analytics validation."""
"""
Core Services and Classes for XRapper Analytics Validation
Contains all core functionality, logging, and validation logic
"""

import asyncio
import json
import os
import time
from datetime import datetime
import logging
from pathlib import Path
import pymysql
from collections import defaultdict
from urllib.parse import urlparse, parse_qs
from playwright.async_api import async_playwright
import platform
import threading
import uuid

# Ensure this module consistently uses backend/.env DB settings
from dotenv import load_dotenv

_ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"
if _ENV_PATH.exists():
    load_dotenv(dotenv_path=_ENV_PATH)
else:
    load_dotenv()

try:
    # Reuse the same DB settings the backend uses elsewhere
    from db.engine import MYSQL_CONFIG
except Exception:
    MYSQL_CONFIG = None  # type: ignore[assignment]


class ValidationCancelledError(Exception):
    """Raised when the user aborts validation via the API cancel signal."""

    pass


class TimestampFormatter(logging.Formatter):
    def format(self, record):
        # Create timestamp in [HH:MM:SS AM/PM] format
        timestamp = datetime.now().strftime("[%I:%M:%S %p]")
        record.timestamp = timestamp
        return f"{timestamp} {record.levelname}: {record.getMessage()}"

class LogCapture:
    """Custom log handler to capture logs for API endpoints"""
    def __init__(self):
        self.logs = []
        self.max_logs = 1000  # Keep last 1000 log entries
        self.lock = threading.Lock()
    
    def add_log(self, message):
        with self.lock:
            timestamp = datetime.now().strftime("[%I:%M:%S %p]")
            self.logs.append(f"{timestamp} {message}")
            # Keep only last max_logs entries
            if len(self.logs) > self.max_logs:
                self.logs = self.logs[-self.max_logs:]
    
    def get_logs(self):
        with self.lock:
            return self.logs.copy()
    
    def clear_logs(self):
        with self.lock:
            self.logs.clear()

class AsyncXrapper:
    """Async version that replicates xrapper_module.py exactly"""
    
    def __init__(self, base_url, headless=True, cancel_event: threading.Event | None = None):
        self.base_url = base_url
        self.collected_urls = []
        self.headless = headless
        self._cancel_event = cancel_event

    async def extract_links(self, entry_url):
        urls = []
        
        print(f"🌐 XRAPPER: Starting link extraction from {entry_url}")
        print(f"🖥️ XRAPPER: Environment - headless={self.headless}, platform={platform.system()}")
        
        try:
            async with async_playwright() as p:
                # Enhanced browser launch options for different environments
                launch_options = {
                    "headless": self.headless,
                    "args": [
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-web-security",
                        "--disable-features=VizDisplayCompositor",
                        "--disable-blink-features=AutomationControlled"
                    ]
                }
                
                # Add environment-specific options
                environment = os.getenv("ENVIRONMENT", "development")
                if environment == "production" or not os.getenv("DISPLAY"):
                    launch_options["args"].extend([
                        "--disable-gpu",
                        "--no-first-run",
                        "--no-zygote"
                    ])
                    print("🔧 XRAPPER: Using production browser settings")
                
                print(f"🚀 XRAPPER: Launching browser with options: {launch_options}")
                browser = await p.chromium.launch(**launch_options)
                context = await browser.new_context(
                    viewport={'width': 1366, 'height': 768},
                    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                )
                page = await context.new_page()
                
                print(f"📄 XRAPPER: Navigating to {entry_url}")
                await page.goto(entry_url, timeout=30000)
                await page.wait_for_load_state("load", timeout=30000)
                
                print("🔍 XRAPPER: Extracting links...")
                url_count = await page.locator("a").count()
                print(f"📊 XRAPPER: Found {url_count} anchor tags")
                
                for i in range(url_count):
                    if self._cancel_event is not None and self._cancel_event.is_set():
                        logging.info("XRAPPER: link extraction stopped (validation abort)")
                        await browser.close()
                        raise ValidationCancelledError("Validation cancelled by user request")
                    try:
                        a_tag = page.locator("a").nth(i)
                        if await a_tag.is_visible():
                            href = await a_tag.get_attribute("href")
                            if href and "https" not in href and "#" not in href:
                                print(f"🔗 XRAPPER: Processing href: {href}")
                                # Replicate the exact same logic: base_url + href
                                full_url = f"{self.base_url}{href}"
                                urls.append(full_url)
                    except Exception as link_error:
                        print(f"⚠️ XRAPPER: Error processing link {i}: {link_error}")
                        continue
                
                print(f" XRAPPER: Successfully extracted {len(urls)} URLs")
                await browser.close()
        
        except ValidationCancelledError:
            raise
        except Exception as e:
            print(f"❌ XRAPPER: Browser error: {str(e)}")
            logging.error("Error in extract_links: %s", e)
            
            # Fallback: Return at least the entry URL for validation
            print("🔄 XRAPPER: Using fallback - returning entry URL only")
            urls = [entry_url]
        
        self.collected_urls = list(set(urls))
        print(f"🎯 XRAPPER: Final URL list: {self.collected_urls}")
        return self.collected_urls

    async def run(self, entry_url):
        urls = await self.extract_links(entry_url)
        return urls

