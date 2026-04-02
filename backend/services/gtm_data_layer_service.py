"""
GTM Data Layer Service - extracts GTM/GA4 data from websites for validation.
Reads window.dataLayer and intercepts GA4 collect requests (no injection).
"""

import asyncio
import json
import logging
import os
import threading
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from playwright.async_api import async_playwright

from core_services import AsyncXrapper, ValidationCancelledError

logger = logging.getLogger(__name__)

# GA4 collect endpoint detection (aligned with advanced_analytics_audit_engine)
GA4_HOSTS_EXACT = {"www.google-analytics.com", "analytics.google.com"}
GA4_HOST_SUFFIXES = ("google-analytics.com", "g.doubleclick.net")
GA4_PATHS = {"/collect", "/g/collect", "/mp/collect"}


def _is_ga4_collect(host: str, path: str) -> bool:
    """Return True if request looks like GA4 collect endpoint."""
    h = (host or "").lower()
    p = (path or "").rstrip("/") or "/"
    if p not in GA4_PATHS:
        return False
    if h in GA4_HOSTS_EXACT:
        return True
    return any(h.endswith(suf) for suf in GA4_HOST_SUFFIXES)


def _parse_ga4_collect_events(
    query: str = "",
    post_data: str = "",
    fallback_url: str = "",
) -> List[Dict[str, Any]]:
    """Parse GA4 collect request into normalized event dicts."""
    try:
        qs = parse_qs(query or "")
        if isinstance(post_data, str) and post_data.strip():
            body = post_data.strip()
            if body.startswith("{"):
                try:
                    payload = json.loads(body)
                    if isinstance(payload.get("events"), list):
                        measurement_id = (
                            (qs.get("tid") or [""])[0]
                            or (qs.get("measurement_id") or [""])[0]
                            or "unknown"
                        )
                        out = []
                        for ev in payload.get("events") or []:
                            if not isinstance(ev, dict):
                                continue
                            name = (ev.get("name") or "").strip() or "unknown_event"
                            params_obj = ev.get("params") if isinstance(ev.get("params"), dict) else {}
                            params = {}
                            for k, v in (params_obj or {}).items():
                                if k is None or v is None:
                                    continue
                                kk = str(k)
                                key = kk if kk.startswith("ep.") else f"ep.{kk}"
                                params[key] = str(v)
                            page_url = (
                                str(params_obj.get("page_location"))
                                if isinstance(params_obj.get("page_location"), str)
                                else ""
                            ) or fallback_url
                            out.append({
                                "eventName": name,
                                "measurementId": measurement_id,
                                "pageUrl": page_url,
                                "parameters": params,
                                "timestamp": datetime.utcnow().isoformat().replace("+00:00", "Z"),
                                "v": (qs.get("v") or [""])[0],
                                "count": 1,
                            })
                        if out:
                            return out
                except (json.JSONDecodeError, TypeError):
                    pass
            try:
                qs_body = parse_qs(body)
                for k, v in qs_body.items():
                    qs.setdefault(k, []).extend(v) if isinstance(v, list) else qs.setdefault(k, []).append(v)
            except Exception:
                pass

        en_values = qs.get("en") or []
        if not isinstance(en_values, list):
            en_values = [en_values] if en_values else []
        if not en_values:
            en_values = ["unknown_event"]
        measurement_id = (qs.get("tid") or [""])[0] or (qs.get("measurement_id") or [""])[0] or "unknown"
        page_url = (qs.get("dl") or [fallback_url])[0] or fallback_url
        protocol_version = (qs.get("v") or [""])[0]
        out = []
        for idx, raw_name in enumerate(en_values):
            event_name = (raw_name or "").strip() or "unknown_event"
            params = {}
            for k, v in qs.items():
                if not k.startswith("ep.") or not v:
                    continue
                val = v[idx] if isinstance(v, list) and idx < len(v) else (v[0] if isinstance(v, list) else v)
                params[k] = str(val)
            out.append({
                "eventName": event_name,
                "measurementId": measurement_id,
                "pageUrl": page_url,
                "parameters": params,
                "timestamp": datetime.utcnow().isoformat().replace("+00:00", "Z"),
                "v": protocol_version,
                "count": 1,
            })
        return out
    except Exception:
        return []


class GtmDataLayerService:
    """
    Extracts GTM/GA4 data from websites for validation.
    No snippet injection; reads window.dataLayer and observes GA4 beacons.
    """

    def __init__(self, headless: bool = True, log_capture=None, cancel_event: threading.Event | None = None):
        self.console: List[Dict[str, Any]] = []
        self.url_url = ""
        self.headless = headless
        self.log_capture = log_capture
        self._cancel_event = cancel_event

    def _raise_if_cancelled(self) -> None:
        if self._cancel_event is not None and self._cancel_event.is_set():
            raise ValidationCancelledError("Validation cancelled by user request")

    def _log(self, msg: str) -> None:
        if self.log_capture:
            self.log_capture.add_log(f"INFO: {msg}")
        logger.info(msg)

    async def extract_data_layers(self, website_url: str) -> tuple:
        """
        Extract GTM dataLayer and GA4 events from URLs.
        Returns (total_pages, scanned_pages, web_data).
        """
        self._log("GTM data layer extraction started")
        self._log(f"Target URL: {website_url}")
        self._log(f"Headless: {self.headless}")
        self._ga4_events_for_url = defaultdict(list)
        self._raise_if_cancelled()

        xr = AsyncXrapper(
            base_url=f"{website_url}/",
            headless=self.headless,
            cancel_event=self._cancel_event,
        )
        url_list = await xr.run(website_url)
        self._raise_if_cancelled()
        total_url = len(url_list)
        self._log(f"Found {total_url} URLs to test")
        self._raise_if_cancelled()

        for countt, url in enumerate(url_list, 1):
            self._raise_if_cancelled()
            await self._process_single_url(url, countt, total_url)

        self._raise_if_cancelled()
        self._log(f"Data collection completed. Processed {total_url} pages")
        final_output = self._process_console_data()
        return total_url, total_url, final_output

    async def _process_single_url(self, url: str, countt: int, total_url: int) -> None:
        """Process a single URL: read dataLayer, intercept GA4 requests."""
        self._log(f"Testing page {countt}/{total_url}: {url}")
        self.url_url = url

        try:
            async with async_playwright() as p:
                launch_options = {
                    "headless": self.headless,
                    "args": [
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-web-security",
                    ],
                }
                if os.getenv("ENVIRONMENT") == "production" or not os.getenv("DISPLAY"):
                    launch_options["args"].extend(["--disable-gpu", "--no-first-run"])

                browser = await p.chromium.launch(**launch_options)
                context = await browser.new_context(
                    viewport={"width": 1366, "height": 768},
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                )
                page = await context.new_page()
                page.on("request", lambda req: self._on_ga4_request(req))

                try:
                    await page.goto(url, timeout=30000)
                    await page.wait_for_load_state("load", timeout=30000)
                    # Give GTM/GA4 enough time to initialize and emit delayed events
                    # (some sites fire form_start/user_engagement a few seconds after load).
                    await asyncio.sleep(6)

                    data_layer = await page.evaluate("() => window.dataLayer || []")
                    if not isinstance(data_layer, list):
                        data_layer = []

                    inputs = page.locator("input")
                    input_count = sum(1 for i in range(await inputs.count()) if await inputs.nth(i).is_visible())
                    formtype = [{"Form": "Yes"}] if input_count >= 2 else [{"Form": "No"}]

                    self.console.append({
                        "url": url,
                        "data_layer": data_layer,
                        "ga4_events": list(getattr(self, "_ga4_events_for_url", {}).get(url, [])),
                        "formtype": formtype,
                    })
                except Exception as e:
                    logger.warning(f"Page processing failed for {url}: {e}")
                    self.console.append({
                        "url": url,
                        "data_layer": [],
                        "ga4_events": [],
                        "formtype": [{"Form": "No"}],
                    })
                finally:
                    await browser.close()
        except Exception as e:
            logger.error(f"Browser error for {url}: {e}")
            self.console.append({
                "url": url,
                "data_layer": [],
                "ga4_events": [],
                "formtype": [{"Form": "No"}],
            })

    def _on_ga4_request(self, request) -> None:
        """Intercept GA4 collect requests and parse events."""
        try:
            parsed = urlparse(request.url)
            if not _is_ga4_collect(parsed.hostname or "", parsed.path):
                return
            post_data = ""
            try:
                post_data = request.post_data or ""
            except Exception:
                pass
            events = _parse_ga4_collect_events(
                query=parsed.query or "",
                post_data=post_data,
                fallback_url=self.url_url,
            )
            for ev in events:
                self._ga4_events_for_url[self.url_url].append(ev)
        except Exception as e:
            logger.debug(f"GA4 request parse error: {e}")

    def _process_console_data(self) -> Dict[str, Dict[str, Any]]:
        """Group collected data by URL for validation."""
        grouped = defaultdict(lambda: {
            "data_layer": [],
            "ga4_events": [],
            "formtype": [{"Form": "No"}],
        })
        for entry in self.console:
            url = entry.get("url", "")
            if url not in grouped:
                grouped[url] = {
                    "data_layer": list(entry.get("data_layer") or []),
                    "ga4_events": list(entry.get("ga4_events") or []),
                    "formtype": entry.get("formtype", [{"Form": "No"}]),
                }
            else:
                grouped[url]["ga4_events"].extend(entry.get("ga4_events") or [])
        return dict(grouped)
