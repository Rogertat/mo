"""
GTM Data Layer Service - extracts GTM/GA4 data from websites for validation.
Reads window.dataLayer and intercepts GA4 collect requests (no injection).
"""

import asyncio
import json
import logging
import os
import threading
import time
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from playwright.async_api import async_playwright

from core.validate.common import AsyncXrapper, ValidationCancelledError
from core.contract.data_layer_globals import NAMESPACE_DATA_LAYER

logger = logging.getLogger(__name__)

# Injected into web_data for validation gate (not a page URL).
GTM_PROBE_AGGREGATE_KEY = "__gtm_probe_aggregate__"

# GA4 collect endpoint detection (aligned with core.audit.engines.gtm / launch)
GA4_HOSTS_EXACT = {"www.google-analytics.com", "analytics.google.com"}
GA4_HOST_SUFFIXES = ("google-analytics.com", "g.doubleclick.net")
GA4_PATHS = {"/collect", "/g/collect", "/mp/collect"}

_DL_NS = json.dumps(NAMESPACE_DATA_LAYER)

# Page probe: inline GTM loader often has no script[src] until after gtm.js injects.
GTM_PAGE_PROBE_JS = f"""() => {{
  const srcHit = Array.from(document.querySelectorAll('script[src]')).some((s) => {{
    const u = (s.src || '').toLowerCase();
    return u.includes('googletagmanager.com') || u.includes('gtm.js');
  }});
  const inlineHit = Array.from(document.querySelectorAll('script:not([src])')).some((s) => {{
    const t = (s.textContent || '').toLowerCase();
    return t.includes('googletagmanager') || t.includes('gtm-') || t.includes('www.googletagmanager');
  }});
  const iframeHit = Array.from(document.querySelectorAll('iframe[src]')).some((f) => {{
    return (f.src || '').toLowerCase().includes('googletagmanager.com');
  }});
  const gtmWin =
    typeof window.google_tag_manager === 'object' &&
    window.google_tag_manager !== null &&
    Object.keys(window.google_tag_manager).length > 0;
  let dl = [];
  try {{
    const raw = window[{_DL_NS}];
    if (Array.isArray(raw)) {{
      dl = raw.map((entry) => {{
        if (entry == null) return null;
        if (typeof entry !== 'object') return entry;
        try {{
          return JSON.parse(JSON.stringify(entry));
        }} catch (_) {{
          return {{ _nonSerializableGtmEntry: true }};
        }}
      }}).filter((x) => x != null);
    }}
  }} catch (_) {{
    dl = [];
  }}
  const hasDlContent = Array.isArray(window[{_DL_NS}]) && window[{_DL_NS}].length > 0;
  return {{
    gtm_container_detected:
      Boolean(srcHit || inlineHit || iframeHit || gtmWin || hasDlContent),
    data_layer: dl,
  }};
}}"""


def _is_ga4_collect(host: str, path: str) -> bool:
    """Return True if request looks like GA4 collect endpoint."""
    h = (host or "").lower()
    p = (path or "").rstrip("/") or "/"
    # Google Ads CCM beacons (/ccm/collect) also send en=page_view — exclude them.
    if p == "/ccm/collect" or p.startswith("/ccm/"):
        return False
    if p not in GA4_PATHS:
        return False
    if h in GA4_HOSTS_EXACT:
        return True
    return any(h.endswith(suf) for suf in GA4_HOST_SUFFIXES)


def _merge_ga4_post_body_into_query(qs: dict, qs_body: dict) -> None:
    """Merge GA4 POST body params without duplicating `en` from query + body."""
    body_en = qs_body.get("en")
    for k, v in qs_body.items():
        if k == "en":
            continue
        if k.startswith("ep."):
            qs[k] = v if isinstance(v, list) else [v]
            continue
        if k not in qs:
            qs[k] = v if isinstance(v, list) else [v]
        elif isinstance(v, list):
            qs.setdefault(k, []).extend(v)
        else:
            qs.setdefault(k, []).append(v)
    if body_en is not None:
        qs["en"] = body_en if isinstance(body_en, list) else [body_en]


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
                _merge_ga4_post_body_into_query(qs, qs_body)
            except Exception:
                pass

        en_values = qs.get("en") or []
        if not isinstance(en_values, list):
            en_values = [en_values] if en_values else []
        if not en_values:
            for alt_key in ("_en", "ep.event_name", "epn.event_name"):
                alt = qs.get(alt_key)
                if isinstance(alt, list) and alt and str(alt[0]).strip():
                    en_values = [alt[0]]
                    break
                if alt and not isinstance(alt, list) and str(alt).strip():
                    en_values = [alt]
                    break
        if not en_values:
            return []
        measurement_id = (qs.get("tid") or [""])[0] or (qs.get("measurement_id") or [""])[0] or "unknown"
        page_url = (qs.get("dl") or [fallback_url])[0] or fallback_url
        protocol_version = (qs.get("v") or [""])[0]
        out = []
        for idx, raw_name in enumerate(en_values):
            event_name = (raw_name or "").strip()
            if not event_name:
                continue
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
        self._probe_gtm_detected = False
        self._probe_total_data_layer_items = 0
        self._probe_total_ga4_hits = 0

    def _reset_probe_aggregates(self) -> None:
        self._probe_gtm_detected = False
        self._probe_total_data_layer_items = 0
        self._probe_total_ga4_hits = 0

    def _accumulate_probe_stats(self, detected: bool, data_layer_items: int, ga4_hits: int) -> None:
        if detected:
            self._probe_gtm_detected = True
        self._probe_total_data_layer_items += max(0, int(data_layer_items))
        self._probe_total_ga4_hits += max(0, int(ga4_hits))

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
        self.console.clear()
        self._reset_probe_aggregates()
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
        analytics_detected = (
            self._probe_gtm_detected
            or self._probe_total_data_layer_items > 0
            or self._probe_total_ga4_hits > 0
        )
        final_output[GTM_PROBE_AGGREGATE_KEY] = {
            "gtm_detected": self._probe_gtm_detected,
            "total_data_layer_items": self._probe_total_data_layer_items,
            "total_ga4_hits": self._probe_total_ga4_hits,
            "pages_scanned": total_url,
        }
        final_check = (
            "FINAL ANALYTICS CHECK "
            f"gtm_detected={self._probe_gtm_detected} "
            f"total_data_layer_items={self._probe_total_data_layer_items} "
            f"total_ga4_hits={self._probe_total_ga4_hits} "
            f"pages_scanned_in_web_data={total_url}"
        )
        self._log(final_check)
        if analytics_detected:
            self._log("Analytics detected. Starting validation...")
        else:
            self._log("Analytics not detected. Skipping validation (probe totals zero).")
        return total_url, total_url, final_output

    async def collect_page(
        self,
        url: str,
        *,
        proof_actions: Optional[List[str]] = None,
        gesture_selector: str = "",
    ) -> Dict[str, Any]:
        """Collect GTM/GA4 signals for a single URL (heal-loop proof path).

        Uses CDP/nodriver only — same engine as audit. Playwright is never used
        for post-heal proof. ``proof_actions`` may include ``swipe`` so gesture
        heals are exercised before the dataLayer / g/collect snapshot.
        """
        target = str(url or "").strip()
        if not target:
            return {}
        self.console.clear()
        self._reset_probe_aggregates()
        self._ga4_events_for_url = defaultdict(list)
        await self._process_single_url_via_cdp(
            target,
            1,
            1,
            proof_actions=proof_actions,
            gesture_selector=gesture_selector,
        )
        for entry in self.console:
            if str(entry.get("url") or "").strip() == target:
                return {
                    "url": target,
                    "detected": bool(entry.get("detected") or entry.get("gtm_container_detected")),
                    "gtm_container_detected": bool(entry.get("gtm_container_detected")),
                    "data_layer": list(entry.get("data_layer") or []),
                    "data_layer_items": len(entry.get("data_layer") or []),
                    "ga4_events": list(entry.get("ga4_events") or entry.get("ga4_hits") or []),
                    "ga4_hits": list(entry.get("ga4_events") or entry.get("ga4_hits") or []),
                    "formtype": entry.get("formtype") or [{"Form": "No"}],
                }
        return {
            "url": target,
            "detected": False,
            "gtm_container_detected": False,
            "data_layer": [],
            "data_layer_items": 0,
            "ga4_events": [],
            "ga4_hits": [],
            "formtype": [{"Form": "No"}],
        }

    async def _process_single_url_via_cdp(
        self,
        url: str,
        countt: int,
        total_url: int,
        *,
        proof_actions: Optional[List[str]] = None,
        gesture_selector: str = "",
    ) -> None:
        """Heal-proof page collect via CDP/nodriver (no Playwright)."""
        from core.browser.cdp_page_adapter import open_cdp_page
        from core.browser.nodriver_pool import nodriver_enabled

        self._log(f"Testing page {countt}/{total_url}: {url}")
        self.url_url = url

        if not nodriver_enabled():
            raise RuntimeError(
                "GTM heal proof requires AUDIT_BROWSER_ENGINE=nodriver|cdp "
                "(Playwright is not used for post-heal proof)"
            )

        try:
            async with open_cdp_page() as page:
                page.on("request", lambda req, u=url: self._on_ga4_request(req, u))
                try:
                    await page.goto(url, timeout=30000, wait_until="domcontentloaded")
                    await page.wait_for_load_state("load", timeout=30000)
                    try:
                        await page.wait_for_function(
                            f"() => {{ const d = window[{_DL_NS}]; return (Array.isArray(d) && d.length > 0) || "
                            "(typeof window.google_tag_manager === 'object' && window.google_tag_manager !== null) || "
                            "Array.from(document.querySelectorAll('script[src]')).some(s => { const u = (s.src||'').toLowerCase(); "
                            "return u.includes('googletagmanager.com') || u.includes('gtm.js'); }); }",
                            timeout=10000,
                        )
                    except Exception:
                        await asyncio.sleep(5)
                    else:
                        await asyncio.sleep(1)

                    actions = [
                        str(item).strip().lower()
                        for item in (proof_actions or [])
                        if str(item).strip()
                    ]
                    if actions:
                        from core.heal.proof_actions import drive_heal_proof_action

                        selector = str(gesture_selector or "").strip()
                        baseline_ga4 = len(
                            getattr(self, "_ga4_events_for_url", {}).get(url, []) or []
                        )
                        for action in actions:
                            try:
                                await drive_heal_proof_action(
                                    page,
                                    {
                                        "interaction_filter_key": action,
                                        "element_selector": selector,
                                        "scenario_id": action,
                                    },
                                )
                            except Exception as action_exc:
                                logger.warning(
                                    "GTM heal proof drive failed for %s action=%s: %s",
                                    url,
                                    action,
                                    action_exc,
                                )
                        # AEP parity: poll for network signal after drive (hover/click
                        # → GA4 g/collect often lands 1–5s later, not instantly).
                        deadline = time.time() + 5.0
                        while time.time() < deadline:
                            current = len(
                                getattr(self, "_ga4_events_for_url", {}).get(url, []) or []
                            )
                            if current > baseline_ga4:
                                await asyncio.sleep(0.4)
                                break
                            await asyncio.sleep(0.25)
                        else:
                            await asyncio.sleep(0.5)

                    probe = await page.evaluate(GTM_PAGE_PROBE_JS)
                    if not isinstance(probe, dict):
                        probe = {}
                    gtm_container_detected = bool(probe.get("gtm_container_detected"))
                    data_layer = probe.get("data_layer") or []
                    if not isinstance(data_layer, list):
                        data_layer = []

                    ga4_n = len(getattr(self, "_ga4_events_for_url", {}).get(url, []) or [])
                    self._log(
                        "GTM probe %s detected=%s data_layer_items=%s ga4_hits=%s"
                        % (url, gtm_container_detected, len(data_layer), ga4_n)
                    )
                    self._accumulate_probe_stats(
                        gtm_container_detected, len(data_layer), ga4_n
                    )

                    formtype = [{"Form": "No"}]
                    try:
                        form_probe = await page.evaluate(
                            """() => {
                              const inputs = Array.from(document.querySelectorAll('input'));
                              let visible = 0;
                              for (const el of inputs) {
                                const style = window.getComputedStyle(el);
                                if (!style || style.display === 'none' || style.visibility === 'hidden') continue;
                                const rect = el.getBoundingClientRect();
                                if (rect.width > 0 && rect.height > 0) visible += 1;
                              }
                              return visible >= 2 ? [{Form: 'Yes'}] : [{Form: 'No'}];
                            }"""
                        )
                        if isinstance(form_probe, list) and form_probe:
                            formtype = form_probe
                    except Exception as form_exc:
                        logger.warning(
                            "GTM form-type enumeration failed for %s: %s", url, form_exc
                        )

                    ga4_list = list(getattr(self, "_ga4_events_for_url", {}).get(url, []))
                    self.console.append({
                        "url": url,
                        "data_layer": data_layer,
                        "ga4_events": ga4_list,
                        "ga4_hits": ga4_list,
                        "formtype": formtype,
                        "gtm_container_detected": gtm_container_detected,
                        "detected": gtm_container_detected,
                    })
                except Exception as e:
                    logger.warning(f"Page processing failed for {url}: {e}")
                    self.console.append({
                        "url": url,
                        "data_layer": [],
                        "ga4_events": [],
                        "ga4_hits": [],
                        "formtype": [{"Form": "No"}],
                        "gtm_container_detected": False,
                        "detected": False,
                    })
        except Exception as e:
            logger.error(f"Browser error for {url}: {e}")
            self.console.append({
                "url": url,
                "data_layer": [],
                "ga4_events": [],
                "ga4_hits": [],
                "formtype": [{"Form": "No"}],
                "gtm_container_detected": False,
                "detected": False,
            })
            if "AUDIT_BROWSER_ENGINE" in str(e) or "nodriver|cdp" in str(e):
                raise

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
                        "--disable-features=VizDisplayCompositor",
                        "--disable-blink-features=AutomationControlled",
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
                # Bind url into handler so late requests cannot attach to another page's bucket.
                page.on("request", lambda req, u=url: self._on_ga4_request(req, u))

                try:
                    await page.goto(url, timeout=30000, wait_until="domcontentloaded")
                    await page.wait_for_load_state("load", timeout=30000)
                    try:
                        await page.wait_for_function(
                            f"() => {{ const d = window[{_DL_NS}]; return (Array.isArray(d) && d.length > 0) || "
                            "(typeof window.google_tag_manager === 'object' && window.google_tag_manager !== null) || "
                            "Array.from(document.querySelectorAll('script[src]')).some(s => { const u = (s.src||'').toLowerCase(); "
                            "return u.includes('googletagmanager.com') || u.includes('gtm.js'); }); }",
                            timeout=10000,
                        )
                    except Exception:
                        await asyncio.sleep(5)
                    else:
                        await asyncio.sleep(1)

                    probe = await page.evaluate(GTM_PAGE_PROBE_JS)
                    if not isinstance(probe, dict):
                        probe = {}
                    gtm_container_detected = bool(probe.get("gtm_container_detected"))
                    data_layer = probe.get("data_layer") or []
                    if not isinstance(data_layer, list):
                        data_layer = []

                    ga4_n = len(getattr(self, "_ga4_events_for_url", {}).get(url, []) or [])
                    self._log(
                        "GTM probe %s detected=%s data_layer_items=%s ga4_hits=%s"
                        % (url, gtm_container_detected, len(data_layer), ga4_n)
                    )
                    self._accumulate_probe_stats(
                        gtm_container_detected, len(data_layer), ga4_n
                    )

                    formtype = [{"Form": "No"}]
                    try:
                        inputs = page.locator("input")
                        # await inside a genexp builds an async_generator; sum() cannot iterate it.
                        n_inputs = await inputs.count()
                        input_count = 0
                        for idx in range(n_inputs):
                            if await inputs.nth(idx).is_visible():
                                input_count += 1
                        formtype = (
                            [{"Form": "Yes"}] if input_count >= 2 else [{"Form": "No"}]
                        )
                    except Exception as form_exc:
                        logger.warning(
                            "GTM form-type enumeration failed for %s: %s", url, form_exc
                        )

                    ga4_list = list(getattr(self, "_ga4_events_for_url", {}).get(url, []))
                    self.console.append({
                        "url": url,
                        "data_layer": data_layer,
                        "ga4_events": ga4_list,
                        "ga4_hits": ga4_list,
                        "formtype": formtype,
                        "gtm_container_detected": gtm_container_detected,
                        "detected": gtm_container_detected,
                    })
                except Exception as e:
                    logger.warning(f"Page processing failed for {url}: {e}")
                    self.console.append({
                        "url": url,
                        "data_layer": [],
                        "ga4_events": [],
                        "ga4_hits": [],
                        "formtype": [{"Form": "No"}],
                        "gtm_container_detected": False,
                        "detected": False,
                    })
                finally:
                    await browser.close()
        except Exception as e:
            logger.error(f"Browser error for {url}: {e}")
            self.console.append({
                "url": url,
                "data_layer": [],
                "ga4_events": [],
                "ga4_hits": [],
                "formtype": [{"Form": "No"}],
                "gtm_container_detected": False,
                "detected": False,
            })

    def _on_ga4_request(self, request, page_url: Optional[str] = None) -> None:
        """Intercept GA4 collect requests and parse events."""
        try:
            url_key = (page_url or self.url_url or "").strip()
            if not url_key:
                logger.warning("GTM GA4 request skipped: missing page_url for attribution")
                return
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
                fallback_url=url_key,
            )
            for ev in events:
                self._ga4_events_for_url[url_key].append(ev)
        except Exception as e:
            logger.debug(f"GA4 request parse error: {e}")

    def _process_console_data(self) -> Dict[str, Any]:
        """Build pages array for validation; merge duplicate URLs; preserve crawl order."""
        grouped: Dict[str, Dict[str, Any]] = {}
        order: List[str] = []
        for entry in self.console:
            url_raw = entry.get("url")
            url = str(url_raw).strip() if url_raw else ""
            if not url:
                logger.warning("GTM console entry missing url, skipping row")
                continue
            dl = list(entry.get("data_layer") or [])
            ga4 = list(entry.get("ga4_events") or entry.get("ga4_hits") or [])
            gtm_d = bool(entry.get("detected") or entry.get("gtm_container_detected"))
            ft = entry.get("formtype", [{"Form": "No"}])
            if url not in grouped:
                order.append(url)
                grouped[url] = {
                    "data_layer": dl,
                    "ga4_events": ga4,
                    "ga4_hits": ga4,
                    "formtype": ft,
                    "gtm_container_detected": gtm_d,
                    "detected": gtm_d,
                }
            else:
                grouped[url]["data_layer"].extend(dl)
                grouped[url]["ga4_events"].extend(ga4)
                grouped[url]["ga4_hits"].extend(ga4)
                grouped[url]["gtm_container_detected"] = grouped[url].get(
                    "gtm_container_detected"
                ) or gtm_d
                grouped[url]["detected"] = grouped[url].get("detected") or gtm_d
        pages: List[Dict[str, Any]] = []
        for url in order:
            g = grouped[url]
            dl = g["data_layer"]
            ga4 = g["ga4_events"]
            pages.append({
                "url": url,
                "detected": bool(g.get("detected")),
                "data_layer_items": len(dl),
                "data_layer": dl,
                "ga4_events": ga4,
                "ga4_hits": ga4,
                "formtype": g.get("formtype", [{"Form": "No"}]),
                "gtm_container_detected": bool(g.get("gtm_container_detected")),
            })
            self._log(
                "GTM web_data row url=%s detected=%s data_layer_items=%s ga4_hits=%s"
                % (url, bool(g.get("detected")), len(dl), len(ga4))
            )
        return {"pages": pages}


# Step 2.8 — architecture §5 / Appendix F.3 preferred name
GtmDataLayerReader = GtmDataLayerService
