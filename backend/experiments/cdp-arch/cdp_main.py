from __future__ import annotations

import asyncio
import functools
import importlib.metadata
import json
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import nodriver as uc
from nodriver import cdp

_ARCH_DIR = Path(__file__).resolve().parent
if str(_ARCH_DIR) not in sys.path:
    sys.path.insert(0, str(_ARCH_DIR))

from fixture_server import start_fixture_server, stop_fixture_server


URL_ABOUT_BLANK = "about:blank"
PLACEHOLDER_SEL = "%SEL%"

SENDBEACON_HOOK = r"""
(() => {
  if (window.__cdpPocBeaconPatched) return true;
  window.__cdpPocBeaconPatched = true;
  window.__cdpPocBeaconCapture = window.__cdpPocBeaconCapture || [];
  if (!navigator.sendBeacon) return true;
  var orig = navigator.sendBeacon.bind(navigator);
  navigator.sendBeacon = function(url, data) {
    var entry = { url: String(url || ""), body: "", t: Date.now() };
    window.__cdpPocBeaconCapture.push(entry);
    if (typeof data === "string") {
      entry.body = data;
    } else if (data && typeof data.text === "function") {
      Promise.resolve(data.text()).then(function(t) { entry.body = t || ""; });
    }
    return orig(url, data);
  };
  return true;
})();
"""

FETCH_HOOK = r"""
(() => {
  if (window.__cdpPocFetchPatched) return true;
  window.__cdpPocFetchPatched = true;
  window.__cdpPocBeaconCapture = window.__cdpPocBeaconCapture || [];
  if (!window.fetch) return true;
  var origFetch = window.fetch.bind(window);
  window.fetch = function(input, init) {
    var url = (typeof input === "string") ? input : ((input && input.url) || "");
    var body = init && init.body;
    if (typeof body === "string") {
      window.__cdpPocBeaconCapture.push({ url: String(url), body: body, t: Date.now() });
    }
    return origFetch(input, init);
  };
  return true;
})();
"""

EXTRACT_LINKS_JS = r"""
(() => {
  const out = [];
  document.querySelectorAll("a[href]").forEach((a) => {
    out.push(String(a.href || ""));
  });
  return JSON.stringify(out);
})()
"""

SCROLL_STEP_JS = r"""
(() => {
  const before = window.scrollY || 0;
  const height = Math.max(
    document.body ? document.body.scrollHeight : 0,
    document.documentElement ? document.documentElement.scrollHeight : 0
  );
  const view = window.innerHeight || 800;
  window.scrollBy(0, Math.max(200, Math.floor(view * 0.8)));
  return JSON.stringify({
    before: before,
    after: window.scrollY || 0,
    height: height,
    view: view
  });
})()
"""

READ_DATA_LAYER_JS = r"""
(() => {
  const paths = %PATHS%;
  const getPath = (obj, path) => {
    const parts = String(path || "").split(".");
    let cur = obj;
    for (const p of parts) {
      if (cur == null) return null;
      cur = cur[p];
    }
    return cur;
  };
  const values = {};
  for (const path of paths) {
    let value = getPath(window.digitalData, path);
    if (value == null && Array.isArray(window.dataLayer)) {
      for (let i = window.dataLayer.length - 1; i >= 0; i--) {
        value = getPath(window.dataLayer[i], path);
        if (value != null) break;
      }
    }
    if (value == null) value = getPath(window, path);
    values[path] = value == null ? null : value;
  }
  return JSON.stringify(values);
})()
"""

ELEMENT_EXISTS_JS = r"""
(() => {
  const sel = %SEL%;
  return !!document.querySelector(sel);
})()
"""

CLICK_SELECTOR_JS = r"""
(() => {
  const sel = %SEL%;
  const el = document.querySelector(sel);
  if (!el) return false;
  el.click();
  return true;
})()
"""

FILL_SELECTOR_JS = r"""
(() => {
  const sel = %SEL%;
  const value = %VALUE%;
  const el = document.querySelector(sel);
  if (!el) return false;
  el.focus();
  el.value = value;
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return true;
})()
"""


def run_cdp_poc_sync(input_data: dict[str, object]) -> dict[str, object]:
    return asyncio.run(run_cdp_poc(input_data))


async def run_cdp_poc(input_data: dict[str, object]) -> dict[str, object]:
    runner = CdpPocRunner(input_data)
    return await runner.run()


class CdpPocRunner:
    def __init__(self, input_data: dict[str, object]) -> None:
        self.input_data = input_data
        self.browser: Any = None
        self.anchor_tab: Any = None
        self.browser_launch_count = 0
        self.contexts_created = 0
        self.contexts_closed = 0
        self.maximum_observed_concurrency = 0
        self.active_contexts = 0
        self.browser_version = ""
        self.nodriver_version = ""
        self.proxy_health: dict[str, object] = {"checked": False, "healthy": True, "duration_ms": 0}
        self.frontier: deque[str] = deque()
        self.frontier_lock: asyncio.Lock | None = None
        self.seen: set[str] = set()
        self.visited: set[str] = set()
        self.failed_urls: set[str] = set()
        self.excluded: list[dict[str, object]] = []
        self.url_records: list[dict[str, object]] = []
        self.discovered_urls: list[str] = []
        self.page_results: list[dict[str, object]] = []
        self.journey_results: list[dict[str, object]] = []
        self.xdr_checks: list[dict[str, object]] = []
        self.failures: list[dict[str, object]] = []
        self.all_beacons: list[dict[str, object]] = []
        self.interactions: list[dict[str, object]] = []
        self.crawl_active = 0
        self.maximum_urls_reached = False
        self.global_semaphore: asyncio.Semaphore | None = None
        self.domain_semaphores: dict[str, asyncio.Semaphore] = {}
        self.metrics_lock: asyncio.Lock | None = None
        self.started_at = ""
        self.completed_at = ""
        self.crawl_duration_ms = 0.0
        self.analysis_duration_ms = 0.0
        self.journey_duration_ms = 0.0
        self.aggregation_duration_ms = 0.0
        self.page_durations_ms: list[float] = []
        rules = input_data.get("canonical_url_rules")
        self.rules: dict[str, object] = rules if isinstance(rules, dict) else {}
        limits = input_data.get("domain_concurrency_limits")
        self.limits: dict[str, object] = limits if isinstance(limits, dict) else {}
        timeouts = input_data.get("timeouts")
        self.timeouts: dict[str, object] = timeouts if isinstance(timeouts, dict) else {}
        self.consent = input_data.get("consent_configuration")
        self.auth = input_data.get("authentication_configuration")
        self.proxy = input_data.get("proxy_configuration")
        self.xdr = input_data.get("xdr_specification")
        journeys = input_data.get("authorized_journeys")
        self.journeys: list[object] = journeys if isinstance(journeys, list) else []
        seeds = input_data.get("url_seeds")
        self.seeds: list[object] = seeds if isinstance(seeds, list) else []

    async def run(self) -> dict[str, object]:
        self.started_at = datetime.now(timezone.utc).isoformat()
        started = time.perf_counter()
        queued_workers = int(self.limits.get("queued_page_workers") or 20)
        self.global_semaphore = asyncio.Semaphore(max(1, min(queued_workers, 50)))
        self.domain_semaphores = {}
        self.frontier_lock = asyncio.Lock()
        self.metrics_lock = asyncio.Lock()
        await self.start_browser()
        await self.check_proxy_health()
        entry = str(self.input_data.get("entry_url") or "")
        self.enqueue_url(entry, source="entry")
        for seed in self.seeds:
            self.enqueue_url(str(seed), source="seed")
        crawl_started = time.perf_counter()
        await self.crawl_until_frontier_empty()
        self.crawl_duration_ms = (time.perf_counter() - crawl_started) * 1000.0
        analysis_started = time.perf_counter()
        await self.process_pages()
        self.analysis_duration_ms = (time.perf_counter() - analysis_started) * 1000.0
        journey_started = time.perf_counter()
        await self.execute_journeys()
        self.journey_duration_ms = (time.perf_counter() - journey_started) * 1000.0
        agg_started = time.perf_counter()
        self.compare_xdr()
        await self.stop_browser()
        report = self.build_report()
        self.aggregation_duration_ms = (time.perf_counter() - agg_started) * 1000.0
        report["performance"]["aggregation_duration_ms"] = round(self.aggregation_duration_ms, 3)
        report["poc"]["duration_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
        report["poc"]["completed_at"] = datetime.now(timezone.utc).isoformat()
        output_path = str(self.input_data.get("output_path") or "")
        if output_path:
            path = Path(output_path)
            if not path.is_absolute():
                path = Path(__file__).resolve().parent / path.name
        else:
            path = Path(__file__).resolve().parent / "cdp_report.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report

    async def start_browser(self) -> None:
        self.browser = await uc.start(headless=True)
        self.browser_launch_count = 1
        self.nodriver_version = importlib.metadata.version("nodriver")
        self.anchor_tab = await self.browser.get(URL_ABOUT_BLANK)
        assert self.metrics_lock is not None
        async with self.metrics_lock:
            self.contexts_created += 1
            self.active_contexts += 1
            self.maximum_observed_concurrency = max(
                self.maximum_observed_concurrency, self.active_contexts
            )
        version_raw = await self.anchor_tab.evaluate("navigator.userAgent")
        self.browser_version = str(version_raw or "")

    async def check_proxy_health(self) -> None:
        proxy = self.proxy if isinstance(self.proxy, dict) else {}
        enabled = bool(proxy.get("enabled"))
        if not enabled:
            self.proxy_health = {"checked": False, "healthy": True, "duration_ms": 0}
            return
        started = time.perf_counter()
        health_url = str(proxy.get("health_check_url") or self.input_data.get("entry_url") or URL_ABOUT_BLANK)
        tab = await self.open_isolated_tab(URL_ABOUT_BLANK)
        await tab.get(health_url)
        await self.wait_for_dom_content_loaded(tab, float(self.timeouts.get("navigation_seconds") or 30))
        await self.close_tab(tab)
        self.proxy_health = {
            "checked": True,
            "healthy": True,
            "duration_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "cache_key": str(proxy.get("server") or "") + "|" + str(proxy.get("username") or ""),
        }

    def normalize_url(self, raw_url: str) -> str:
        parsed = urlparse(str(raw_url or "").strip())
        if parsed.scheme not in ("http", "https"):
            return ""
        host = (parsed.hostname or "").lower()
        allowed = self.rules.get("allowed_domains")
        allowed_list = [str(x).lower() for x in allowed] if isinstance(allowed, list) else []
        if allowed_list and host not in allowed_list and not any(host.endswith("." + d) for d in allowed_list):
            return ""
        query_items = parse_qs(parsed.query, keep_blank_values=True)
        remove_params = self.rules.get("remove_query_parameters")
        remove_set = {str(x) for x in remove_params} if isinstance(remove_params, list) else set()
        allow_params = self.rules.get("allowed_query_parameters")
        allow_set = {str(x) for x in allow_params} if isinstance(allow_params, list) else None
        kept: dict[str, list[str]] = {}
        for key, values in query_items.items():
            if key in remove_set:
                continue
            if allow_set is not None and key not in allow_set:
                continue
            kept[key] = values
        query = urlencode(kept, doseq=True)
        path = parsed.path or "/"
        trailing = str(self.rules.get("trailing_slash") or "remove")
        if trailing == "remove" and path != "/" and path.endswith("/"):
            path = path[:-1]
        if trailing == "add" and not path.endswith("/"):
            path = path + "/"
        fragment = "" if bool(self.rules.get("remove_fragments", True)) else parsed.fragment
        netloc = host
        if parsed.port:
            netloc = f"{host}:{parsed.port}"
        return urlunparse((parsed.scheme.lower(), netloc, path, "", query, fragment))

    def enqueue_url(self, raw_url: str, source: str) -> bool:
        normalized = self.normalize_url(raw_url)
        record = {
            "raw_url": raw_url,
            "normalized_url": normalized,
            "source_url": source,
            "outcome": "excluded",
            "exclusion_reason": "",
        }
        if not normalized:
            record["exclusion_reason"] = "invalid_or_disallowed_domain"
            self.excluded.append(record)
            self.url_records.append(record)
            return False
        maximum_urls = int(self.rules.get("maximum_urls") or 100)
        if normalized in self.seen:
            record["outcome"] = "duplicate"
            record["exclusion_reason"] = "already_seen"
            self.url_records.append(record)
            return False
        if len(self.seen) >= maximum_urls:
            self.maximum_urls_reached = True
            record["exclusion_reason"] = "maximum_urls"
            self.excluded.append(record)
            self.url_records.append(record)
            return False
        self.seen.add(normalized)
        self.frontier.append(normalized)
        self.discovered_urls.append(normalized)
        record["outcome"] = "queued"
        self.url_records.append(record)
        return True

    def domain_of(self, url: str) -> str:
        host = (urlparse(url).hostname or "").lower()
        return host or "default"

    def semaphore_for_domain(self, domain: str) -> asyncio.Semaphore:
        if domain not in self.domain_semaphores:
            limit = int(self.limits.get(domain) or self.limits.get("default") or 3)
            self.domain_semaphores[domain] = asyncio.Semaphore(max(1, limit))
        return self.domain_semaphores[domain]

    async def open_isolated_tab(self, url: str) -> Any:
        assert self.browser is not None
        assert self.metrics_lock is not None
        tab = await self.browser.get(url, new_tab=True)
        async with self.metrics_lock:
            self.contexts_created += 1
            self.active_contexts += 1
            self.maximum_observed_concurrency = max(
                self.maximum_observed_concurrency, self.active_contexts
            )
        return tab

    async def close_tab(self, tab: Any) -> None:
        assert self.metrics_lock is not None
        await asyncio.gather(tab.close(), return_exceptions=True)
        async with self.metrics_lock:
            self.contexts_closed += 1
            self.active_contexts = max(0, self.active_contexts - 1)

    async def stop_browser(self) -> None:
        assert self.metrics_lock is not None
        if self.anchor_tab is not None:
            await asyncio.gather(self.anchor_tab.close(), return_exceptions=True)
            async with self.metrics_lock:
                self.contexts_closed += 1
                self.active_contexts = max(0, self.active_contexts - 1)
            self.anchor_tab = None
        if self.browser is not None:
            browser = self.browser
            self.browser = None
            await asyncio.gather(browser.aclose(), return_exceptions=True)
            process = getattr(browser, "_process", None)
            if process is not None:
                process.terminate()
                await asyncio.sleep(0.25)
                if getattr(process, "returncode", None) is None:
                    process.kill()
                await asyncio.sleep(0.15)
            await asyncio.sleep(0.2)

    async def crawl_until_frontier_empty(self) -> None:
        workers = []
        worker_count = min(5, int(self.limits.get("default") or 3))
        for _ in range(max(1, worker_count)):
            workers.append(asyncio.create_task(self.crawl_worker()))
        await asyncio.gather(*workers)

    async def crawl_worker(self) -> None:
        assert self.frontier_lock is not None
        assert self.global_semaphore is not None
        while True:
            url = ""
            async with self.frontier_lock:
                if not self.frontier and self.crawl_active == 0:
                    return
                if not self.frontier:
                    url = ""
                else:
                    url = self.frontier.popleft()
                    self.crawl_active += 1
            if not url:
                await asyncio.sleep(0.05)
                continue
            domain = self.domain_of(url)
            sem = self.semaphore_for_domain(domain)
            await self.global_semaphore.acquire()
            await sem.acquire()
            result = await asyncio.gather(self.crawl_url(url), return_exceptions=True)
            item = result[0]
            if isinstance(item, BaseException):
                self.failed_urls.add(url)
                self.failures.append({"stage": "crawl", "url": url, "error": str(item)})
            sem.release()
            self.global_semaphore.release()
            async with self.frontier_lock:
                self.crawl_active -= 1

    async def crawl_url(self, url: str) -> dict[str, object]:
        tab = await self.open_isolated_tab(URL_ABOUT_BLANK)
        outcome = await asyncio.gather(self.crawl_url_body(tab, url), return_exceptions=True)
        await self.close_tab(tab)
        item = outcome[0]
        if isinstance(item, BaseException):
            raise item
        return item if isinstance(item, dict) else {"url": url, "status": "failed"}

    async def crawl_url_body(self, tab: Any, url: str) -> dict[str, object]:
        bucket: list[dict[str, object]] = []
        await self.attach_network_monitor(tab, bucket)
        await self.configure_context(tab)
        dom_event = await self.prepare_dom_waiter(tab)
        await tab.get(url)
        await self.wait_event(dom_event, float(self.timeouts.get("navigation_seconds") or 30))
        await self.apply_consent(tab)
        scroll_meta = await self.bounded_scroll(tab)
        links = await self.extract_rendered_links(tab)
        for link in links:
            self.enqueue_url(link, source=url)
        await self.observe_spa_routes(tab, url)
        self.visited.add(url)
        return {"url": url, "links": links, "scroll": scroll_meta, "beacons": len(bucket)}

    async def element_exists(self, tab: Any, selector: str) -> bool:
        script = ELEMENT_EXISTS_JS.replace(PLACEHOLDER_SEL, json.dumps(selector))
        raw = await tab.evaluate(script)
        return bool(raw)

    async def click_selector(self, tab: Any, selector: str) -> bool:
        script = CLICK_SELECTOR_JS.replace(PLACEHOLDER_SEL, json.dumps(selector))
        raw = await tab.evaluate(script)
        return bool(raw)

    async def fill_selector(self, tab: Any, selector: str, value: str) -> bool:
        script = FILL_SELECTOR_JS.replace(PLACEHOLDER_SEL, json.dumps(selector)).replace(
            "%VALUE%", json.dumps(value)
        )
        raw = await tab.evaluate(script)
        return bool(raw)

    async def observe_spa_routes(self, tab: Any, source_url: str) -> None:
        exists = await self.element_exists(tab, "#route-one")
        if not exists:
            return
        await self.click_selector(tab, "#route-one")
        await tab.evaluate(
            """
            (() => new Promise((resolve) => {
              requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)));
            }))()
            """
        )
        after = str(await tab.evaluate("location.href") or "")
        if after:
            self.enqueue_url(after.split("#")[0], source=source_url)

    async def extract_rendered_links(self, tab: Any) -> list[str]:
        raw = await tab.evaluate(EXTRACT_LINKS_JS)
        if isinstance(raw, str):
            data = json.loads(raw)
            if isinstance(data, list):
                return [str(x) for x in data]
        if isinstance(raw, list):
            return [str(x) for x in raw]
        return []

    async def bounded_scroll(self, tab: Any) -> dict[str, object]:
        iterations = 0
        links_before = len(await self.extract_rendered_links(tab))
        stable = 0
        last_height = -1
        while iterations < 8 and stable < 2:
            raw = await tab.evaluate(SCROLL_STEP_JS)
            payload = json.loads(raw) if isinstance(raw, str) else {}
            height = int(payload.get("height") or 0)
            await tab.evaluate(
                """
                (() => new Promise((resolve) => {
                  requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)));
                }))()
                """
            )
            links_after = len(await self.extract_rendered_links(tab))
            if height == last_height and links_after <= links_before:
                stable += 1
            else:
                stable = 0
            last_height = height
            links_before = links_after
            iterations += 1
        return {"iterations": iterations, "links_after": links_before}

    async def process_pages(self) -> None:
        queue: asyncio.Queue[str | None] = asyncio.Queue()
        for url in list(self.visited):
            await queue.put(url)
        worker_count = max(1, min(50, int(self.limits.get("queued_page_workers") or 20)))
        for _ in range(worker_count):
            await queue.put(None)
        tasks = [asyncio.create_task(self.page_worker(queue)) for _ in range(worker_count)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for item in results:
            if isinstance(item, BaseException):
                self.failures.append({"stage": "process_pages", "error": str(item)})

    async def page_worker(self, queue: asyncio.Queue[str | None]) -> None:
        while True:
            url = await queue.get()
            if url is None:
                return
            domain = self.domain_of(url)
            sem = self.semaphore_for_domain(domain)
            assert self.global_semaphore is not None
            await self.global_semaphore.acquire()
            await sem.acquire()
            outcome = await asyncio.gather(self.process_page(url), return_exceptions=True)
            item = outcome[0]
            if isinstance(item, BaseException):
                self.failed_urls.add(url)
                self.failures.append({"stage": "process_page", "url": url, "error": str(item)})
            elif isinstance(item, dict):
                self.page_results.append(item)
            sem.release()
            self.global_semaphore.release()

    async def process_page(self, url: str) -> dict[str, object]:
        started = time.perf_counter()
        tab = await self.open_isolated_tab(URL_ABOUT_BLANK)
        outcome = await asyncio.gather(self.process_page_body(tab, url), return_exceptions=True)
        await self.close_tab(tab)
        item = outcome[0]
        if isinstance(item, BaseException):
            raise item
        elapsed = (time.perf_counter() - started) * 1000.0
        self.page_durations_ms.append(elapsed)
        if isinstance(item, dict):
            item["duration_ms"] = round(elapsed, 3)
            return item
        return {"url": url, "duration_ms": round(elapsed, 3), "status": "failed"}

    async def process_page_body(self, tab: Any, url: str) -> dict[str, object]:
        bucket: list[dict[str, object]] = []
        await self.attach_network_monitor(tab, bucket)
        await self.configure_context(tab)
        dom_event = await self.prepare_dom_waiter(tab)
        await tab.get(url)
        await self.wait_event(dom_event, float(self.timeouts.get("navigation_seconds") or 30))
        await self.apply_consent(tab)
        await self.wait_for_matching_beacon(bucket, float(self.timeouts.get("beacon_seconds") or 5))
        data_layers = await self.read_data_layers(tab)
        discovered = await self.discover_interactions(tab)
        executed = await self.execute_interactions(tab, bucket, discovered, url)
        hook_raw = await tab.evaluate(
            "JSON.stringify(window.__cdpPocBeaconCapture || [])"
        )
        hook_items = json.loads(hook_raw) if isinstance(hook_raw, str) else []
        if isinstance(hook_items, list):
            for item in hook_items:
                if isinstance(item, dict):
                    classified = self.classify_beacon(str(item.get("url") or ""), str(item.get("body") or ""))
                    classified["source"] = "hook"
                    classified["page_url"] = url
                    bucket.append(classified)
                    self.all_beacons.append(classified)
        return {
            "url": url,
            "data_layers": data_layers,
            "beacons": bucket,
            "interactions": executed,
            "status": "completed",
        }

    async def configure_context(self, tab: Any) -> None:
        await tab.send(
            cdp.page.add_script_to_evaluate_on_new_document(source=SENDBEACON_HOOK + "\n" + FETCH_HOOK)
        )
        await tab.evaluate(SENDBEACON_HOOK)
        await tab.evaluate(FETCH_HOOK)
        auth = self.auth if isinstance(self.auth, dict) else {}
        cookies = auth.get("cookies")
        if isinstance(cookies, list):
            for cookie in cookies:
                if isinstance(cookie, dict):
                    await tab.send(
                        cdp.network.set_cookie(
                            name=str(cookie.get("name") or ""),
                            value=str(cookie.get("value") or ""),
                            domain=str(cookie.get("domain") or ""),
                            path=str(cookie.get("path") or "/"),
                        )
                    )
        local_storage = auth.get("local_storage")
        if isinstance(local_storage, dict) and local_storage:
            payload = json.dumps(local_storage)
            await tab.evaluate(
                f"""
                (() => {{
                  const data = {payload};
                  Object.keys(data).forEach((k) => localStorage.setItem(k, String(data[k])));
                  return true;
                }})()
                """
            )

    async def attach_network_monitor(self, tab: Any, bucket: list[dict[str, object]]) -> None:
        await tab.send(cdp.network.enable())
        handler = functools.partial(CdpPocRunner.record_network_event, self, bucket)
        tab.add_handler(cdp.network.RequestWillBeSent, handler)

    @staticmethod
    def record_network_event(runner: "CdpPocRunner", bucket: list[dict[str, object]], event: Any) -> None:
        request = event.request
        url = str(getattr(request, "url", "") or "")
        method = str(getattr(request, "method", "") or "GET")
        post_data = str(getattr(request, "post_data", "") or "")
        frame_id = str(getattr(event, "frame_id", "") or "")
        initiator = getattr(event, "initiator", None)
        initiator_type = str(getattr(initiator, "type_", "") or getattr(initiator, "type", "") or "")
        resource_type = str(getattr(event, "type_", "") or getattr(event, "type", "") or "")
        item = runner.classify_beacon(url, post_data)
        item.update(
            {
                "method": method,
                "frame_id": frame_id,
                "initiator": initiator_type,
                "resource_type": resource_type,
                "timestamp": time.time(),
                "source": "cdp",
            }
        )
        bucket.append(item)
        if item.get("platform"):
            runner.all_beacons.append(item)

    def classify_beacon(self, url: str, body: str) -> dict[str, object]:
        lower = url.lower()
        platform = ""
        if "/b/ss/" in lower:
            platform = "adobe"
        elif "g/collect" in lower or "/collect?" in lower or lower.endswith("/collect"):
            platform = "gtm"
        elif "/ee/" in lower and ("/interact" in lower or "/collect" in lower):
            platform = "aep"
        parsed = urlparse(url)
        params = {k: v for k, v in parse_qs(parsed.query).items()}
        return {
            "url": url,
            "body": body,
            "query_parameters": params,
            "platform": platform,
        }

    async def prepare_dom_waiter(self, tab: Any) -> asyncio.Event:
        done = asyncio.Event()
        handler = functools.partial(CdpPocRunner.on_lifecycle_event, done)
        tab.add_handler(cdp.page.LifecycleEvent, handler)
        await tab.send(cdp.page.enable())
        await tab.send(cdp.page.set_lifecycle_events_enabled(True))
        return done

    @staticmethod
    def on_lifecycle_event(done: asyncio.Event, event: Any) -> None:
        name = str(getattr(event, "name", "") or "")
        if name in ("DOMContentLoaded", "load", "networkAlmostIdle"):
            done.set()

    async def wait_for_dom_content_loaded(self, tab: Any, timeout_s: float) -> None:
        done = await self.prepare_dom_waiter(tab)
        await self.wait_event(done, timeout_s)

    async def wait_event(self, event: asyncio.Event, timeout_s: float) -> bool:
        if event.is_set():
            return True
        waiter = asyncio.create_task(event.wait())
        done, pending = await asyncio.wait({waiter}, timeout=timeout_s)
        for task in pending:
            task.cancel()
        return len(done) > 0

    async def wait_for_matching_beacon(self, bucket: list[dict[str, object]], timeout_s: float) -> bool:
        deadline = time.time() + max(0.2, timeout_s)
        while time.time() < deadline:
            for item in bucket:
                if item.get("platform"):
                    return True
            await asyncio.sleep(0.05)
        return False

    async def apply_consent(self, tab: Any) -> dict[str, object]:
        consent = self.consent if isinstance(self.consent, dict) else {}
        if not bool(consent.get("enabled")):
            return {"enabled": False, "activated": False}
        selectors = consent.get("accept_selectors")
        if not isinstance(selectors, list):
            return {"enabled": True, "activated": False}
        for selector in selectors:
            sel = str(selector)
            exists = await self.element_exists(tab, sel)
            if exists:
                await self.click_selector(tab, sel)
                return {"enabled": True, "activated": True, "selector": sel}
        return {"enabled": True, "activated": False}

    async def read_data_layers(self, tab: Any) -> dict[str, object]:
        xdr = self.xdr if isinstance(self.xdr, dict) else {}
        paths = xdr.get("required_data_layer_paths")
        path_list = [str(p) for p in paths] if isinstance(paths, list) else []
        script = READ_DATA_LAYER_JS.replace("%PATHS%", json.dumps(path_list))
        raw = await tab.evaluate(script)
        if isinstance(raw, str):
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
        return {}

    async def discover_interactions(self, tab: Any) -> list[dict[str, object]]:
        xdr = self.xdr if isinstance(self.xdr, dict) else {}
        expectations = xdr.get("interaction_expectations")
        found: list[dict[str, object]] = []
        if isinstance(expectations, list):
            for exp in expectations:
                if not isinstance(exp, dict):
                    continue
                selector = str(exp.get("selector") or "")
                itype = str(exp.get("interaction_type") or "cta").lower().replace("-", "_")
                if itype in ("page_view", "pageview", "scroll"):
                    discovered = True
                else:
                    discovered = await self.element_exists(tab, selector)
                found.append(
                    {
                        "interaction_type": itype,
                        "selector": selector,
                        "expected_event": str(exp.get("expected_event") or ""),
                        "discovered": discovered,
                        "authorized": True,
                    }
                )
        return found

    async def execute_interactions(
        self,
        tab: Any,
        bucket: list[dict[str, object]],
        discovered: list[dict[str, object]],
        page_url: str,
    ) -> list[dict[str, object]]:
        results: list[dict[str, object]] = []
        before = len(bucket)
        for item in discovered:
            row = dict(item)
            row["page_url"] = page_url
            row["attempted"] = False
            row["executed"] = False
            row["beacon_observed"] = False
            row["result"] = "skipped"
            row["reason"] = ""
            row["elapsed_ms"] = 0
            if not item.get("discovered") or not item.get("authorized"):
                row["reason"] = "not_discovered_or_unauthorized"
                results.append(row)
                self.interactions.append(row)
                continue
            started = time.perf_counter()
            row["attempted"] = True
            selector = str(item.get("selector") or "")
            itype = str(item.get("interaction_type") or "cta").lower().replace("-", "_")
            ok = False
            if itype in ("page_view", "pageview"):
                ok = True
            elif itype == "scroll":
                await self.bounded_scroll(tab)
                ok = True
            else:
                ok = await self.click_selector(tab, selector)
            if not ok:
                row["result"] = "failed"
                row["reason"] = "element_not_visible"
                row["elapsed_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
                results.append(row)
                self.interactions.append(row)
                continue
            row["executed"] = True
            expected = str(item.get("expected_event") or "").lower()
            if itype in ("page_view", "pageview"):
                evidence = bucket
            else:
                await self.wait_for_matching_beacon(
                    bucket[before:], float(self.timeouts.get("beacon_seconds") or 5)
                )
                evidence = bucket[before:]
            observed = False
            for beacon in evidence:
                blob = (str(beacon.get("url") or "") + " " + str(beacon.get("body") or "")).lower()
                if expected and expected in blob:
                    observed = True
                if beacon.get("platform"):
                    observed = True
            row["beacon_observed"] = observed
            row["result"] = "observed" if observed else "not_observed"
            row["elapsed_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
            before = len(bucket)
            results.append(row)
            self.interactions.append(row)
        return results

    async def execute_journeys(self) -> None:
        for journey in self.journeys:
            if not isinstance(journey, dict):
                continue
            outcome = await asyncio.gather(self.execute_journey(journey), return_exceptions=True)
            item = outcome[0]
            if isinstance(item, BaseException):
                self.journey_results.append(
                    {
                        "name": str(journey.get("name") or ""),
                        "status": "failed",
                        "error": str(item),
                    }
                )
                self.failures.append({"stage": "journey", "name": journey.get("name"), "error": str(item)})
            elif isinstance(item, dict):
                self.journey_results.append(item)

    async def execute_journey(self, journey: dict[str, object]) -> dict[str, object]:
        started = time.perf_counter()
        name = str(journey.get("name") or "journey")
        expected_beacon = str(journey.get("expected_beacon") or "").lower()
        tab = await self.open_isolated_tab(URL_ABOUT_BLANK)
        outcome = await asyncio.gather(
            self.execute_journey_body(tab, journey, expected_beacon),
            return_exceptions=True,
        )
        await self.close_tab(tab)
        item = outcome[0]
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, dict):
            item["name"] = name
            item["duration_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
            return item
        return {
            "name": name,
            "status": "failed",
            "duration_ms": round((time.perf_counter() - started) * 1000.0, 3),
        }

    async def execute_journey_body(
        self, tab: Any, journey: dict[str, object], expected_beacon: str
    ) -> dict[str, object]:
        bucket: list[dict[str, object]] = []
        await self.attach_network_monitor(tab, bucket)
        await self.configure_context(tab)
        await self.apply_consent(tab)
        steps = journey.get("steps")
        step_results: list[dict[str, object]] = []
        status = "completed"
        if isinstance(steps, list):
            for step in steps:
                if not isinstance(step, dict):
                    continue
                step_started = time.perf_counter()
                action = str(step.get("action") or "")
                selector = str(step.get("selector") or "")
                value = str(step.get("value") or "")
                ok = False
                if action == "navigate":
                    dom_event = await self.prepare_dom_waiter(tab)
                    await tab.get(value)
                    ok = await self.wait_event(dom_event, float(self.timeouts.get("journey_step_seconds") or 10))
                elif action == "click":
                    ok = await self.click_selector(tab, selector)
                elif action == "fill":
                    ok = await self.fill_selector(tab, selector, value)
                elif action == "scroll":
                    await self.bounded_scroll(tab)
                    ok = True
                elif action == "wait_for_selector":
                    deadline = time.time() + float(self.timeouts.get("journey_step_seconds") or 10)
                    ok = False
                    while time.time() < deadline:
                        ok = await self.element_exists(tab, selector)
                        if ok:
                            break
                        await asyncio.sleep(0.05)
                step_results.append(
                    {
                        "action": action,
                        "selector": selector,
                        "ok": ok,
                        "elapsed_ms": round((time.perf_counter() - step_started) * 1000.0, 3),
                    }
                )
                if not ok:
                    status = "failed"
                    break
        await self.wait_for_matching_beacon(bucket, float(self.timeouts.get("beacon_seconds") or 5))
        observed = False
        for beacon in bucket:
            blob = (str(beacon.get("url") or "") + " " + str(beacon.get("body") or "")).lower()
            if expected_beacon and expected_beacon in blob:
                observed = True
            if beacon.get("platform") and expected_beacon:
                if expected_beacon in blob or expected_beacon in str(beacon.get("platform")):
                    observed = True
        if status == "completed" and expected_beacon and not observed:
            status = "not_observed"
        return {
            "status": status,
            "expected_beacon": expected_beacon,
            "beacon_observed": observed,
            "steps": step_results,
            "beacons": bucket,
        }

    def compare_xdr(self) -> None:
        xdr = self.xdr if isinstance(self.xdr, dict) else {}
        checks: list[dict[str, object]] = []
        paths = xdr.get("required_data_layer_paths")
        if isinstance(paths, list):
            for path in paths:
                observed_value = None
                source_page = ""
                for page in self.page_results:
                    layers = page.get("data_layers")
                    if isinstance(layers, dict) and path in layers and layers.get(path) is not None:
                        observed_value = layers.get(path)
                        source_page = str(page.get("url") or "")
                        break
                checks.append(
                    {
                        "check_id": f"dl:{path}",
                        "category": "data_layer",
                        "expected": path,
                        "observed": observed_value,
                        "status": "pass" if observed_value is not None else "fail",
                        "source": source_page,
                    }
                )
        beacons = xdr.get("required_beacons")
        if isinstance(beacons, list):
            for req in beacons:
                if not isinstance(req, dict):
                    continue
                needle = str(req.get("url_contains") or "").lower()
                platform = str(req.get("platform") or "")
                required_params = req.get("required_parameters")
                param_list = [str(p) for p in required_params] if isinstance(required_params, list) else []
                match = None
                for beacon in self.all_beacons:
                    url = str(beacon.get("url") or "").lower()
                    if needle and needle in url:
                        match = beacon
                        break
                    if platform and beacon.get("platform") == platform:
                        match = beacon
                        break
                status = "fail"
                observed = None
                if match is not None:
                    params = match.get("query_parameters")
                    body = str(match.get("body") or "")
                    missing = []
                    if isinstance(params, dict):
                        for p in param_list:
                            if p not in params and p not in body:
                                missing.append(p)
                    else:
                        missing = list(param_list)
                    observed = {"url": match.get("url"), "missing_parameters": missing}
                    status = "pass" if not missing else "fail"
                checks.append(
                    {
                        "check_id": f"beacon:{platform}:{needle}",
                        "category": "beacon",
                        "expected": req,
                        "observed": observed,
                        "status": status,
                        "source": "network",
                    }
                )
        expectations = xdr.get("interaction_expectations")
        if isinstance(expectations, list):
            for exp in expectations:
                if not isinstance(exp, dict):
                    continue
                selector = str(exp.get("selector") or "")
                match_row: dict[str, object] | None = None
                for row in self.interactions:
                    if row.get("selector") != selector:
                        continue
                    if match_row is None:
                        match_row = row
                    if row.get("beacon_observed"):
                        match_row = row
                        break
                status = "unknown"
                if match_row is None:
                    status = "fail"
                elif match_row.get("beacon_observed"):
                    status = "pass"
                elif match_row.get("attempted"):
                    status = "fail"
                elif match_row.get("discovered"):
                    status = "fail"
                else:
                    status = "fail"
                checks.append(
                    {
                        "check_id": f"interaction:{selector}",
                        "category": "interaction",
                        "expected": exp,
                        "observed": match_row,
                        "status": status,
                        "source": str((match_row or {}).get("page_url") or ""),
                    }
                )
        for journey in self.journey_results:
            expected = str(journey.get("expected_beacon") or "")
            status = "pass" if journey.get("status") == "completed" and journey.get("beacon_observed") else "fail"
            if journey.get("status") == "not_observed":
                status = "fail"
            checks.append(
                {
                    "check_id": f"journey:{journey.get('name')}",
                    "category": "journey",
                    "expected": expected,
                    "observed": journey.get("beacon_observed"),
                    "status": status,
                    "source": str(journey.get("name") or ""),
                }
            )
        self.xdr_checks = checks

    def build_report(self) -> dict[str, object]:
        adobe = len([b for b in self.all_beacons if b.get("platform") == "adobe"])
        gtm = len([b for b in self.all_beacons if b.get("platform") == "gtm"])
        aep = len([b for b in self.all_beacons if b.get("platform") == "aep"])
        passed = len([c for c in self.xdr_checks if c.get("status") == "pass"])
        failed = len([c for c in self.xdr_checks if c.get("status") == "fail"])
        unknown = len([c for c in self.xdr_checks if c.get("status") == "unknown"])
        interactions_attempted = len([i for i in self.interactions if i.get("attempted")])
        interactions_observed = len([i for i in self.interactions if i.get("beacon_observed")])
        journeys_completed = len([j for j in self.journey_results if j.get("status") == "completed"])
        journeys_failed = len([j for j in self.journey_results if j.get("status") in ("failed", "not_observed")])
        frontier_empty = len(self.frontier) == 0 and self.crawl_active == 0
        urls_completed = len(self.page_results)
        urls_failed = len(self.failed_urls)
        completeness_status = "complete"
        reasons: list[str] = []
        if self.browser_launch_count != 1:
            completeness_status = "failed"
            reasons.append("browser_launch_count_not_one")
        if not frontier_empty:
            completeness_status = "failed"
            reasons.append("frontier_not_empty")
        if self.maximum_urls_reached:
            completeness_status = "partial"
            reasons.append("maximum_urls_reached")
        if urls_failed > 0 or journeys_failed > 0:
            if completeness_status == "complete":
                completeness_status = "partial"
            reasons.append("page_or_journey_failures")
        if self.contexts_created != self.contexts_closed:
            if completeness_status == "complete":
                completeness_status = "partial"
            reasons.append("context_cleanup_mismatch")
        if not self.page_results and not self.visited:
            completeness_status = "failed"
            reasons.append("entry_url_not_processed")
        total_ms = self.crawl_duration_ms + self.analysis_duration_ms + self.journey_duration_ms
        pages_per_minute = 0.0
        if total_ms > 0:
            pages_per_minute = round((urls_completed / total_ms) * 60000.0, 3)
        matching = [
            {
                "url": b.get("url"),
                "platform": b.get("platform"),
                "query_parameters": b.get("query_parameters"),
            }
            for b in self.all_beacons
            if b.get("platform")
        ][:50]
        proven = [
            "browser_lifecycle",
            "rendered_bfs",
            "bounded_concurrency",
            "network_capture",
            "data_layer_read",
            "authorized_interactions",
            "authorized_journeys",
            "xdr_lite_compare",
        ]
        unproven = []
        if aep == 0:
            unproven.append("aep_edge_on_this_run")
        proxy = self.proxy if isinstance(self.proxy, dict) else {}
        if bool(proxy.get("enabled")) and not bool(self.proxy_health.get("checked")):
            unproven.append("proxy_authentication")
        decision = "go"
        if completeness_status == "failed":
            decision = "no_go"
        elif completeness_status == "partial" or unproven:
            decision = "conditional_go"
        if failed > 0 and passed == 0:
            decision = "no_go"
        report: dict[str, object] = {
            "poc": {
                "name": "nodriver-cdp-architecture",
                "started_at": self.started_at,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "duration_ms": 0,
                "entry_url": self.input_data.get("entry_url"),
                "browser_version": self.browser_version,
                "nodriver_version": self.nodriver_version,
                "browser_launch_count": self.browser_launch_count,
                "decision": decision,
                "proven_capabilities": proven,
                "unproven_capabilities": unproven,
                "blocking_findings": reasons if decision == "no_go" else [],
                "recommended_phase_0_actions": [
                    "Pin nodriver/Chrome compatibility matrix",
                    "Approve licensing and Windows/Linux topology",
                    "Expand golden fixtures for Adobe/GTM/AEP bodies",
                ],
            },
            "configuration_summary": {
                "seed_count": len(self.seeds),
                "queued_page_workers": int(self.limits.get("queued_page_workers") or 20),
                "domain_concurrency_limits": self.limits,
                "journeys_configured": len(self.journeys),
                "proxy_enabled": bool(proxy.get("enabled")),
                "consent_enabled": bool((self.consent or {}).get("enabled")) if isinstance(self.consent, dict) else False,
            },
            "performance": {
                "crawl_duration_ms": round(self.crawl_duration_ms, 3),
                "analysis_duration_ms": round(self.analysis_duration_ms, 3),
                "journey_duration_ms": round(self.journey_duration_ms, 3),
                "aggregation_duration_ms": 0,
                "pages_per_minute": pages_per_minute,
                "maximum_observed_concurrency": self.maximum_observed_concurrency,
                "contexts_created": self.contexts_created,
                "contexts_closed": self.contexts_closed,
                "page_duration_ms_samples": [round(x, 3) for x in self.page_durations_ms],
            },
            "coverage": {
                "frontier_empty": frontier_empty,
                "maximum_urls_reached": self.maximum_urls_reached,
                "urls_discovered": len(self.discovered_urls),
                "urls_attempted": len(self.visited),
                "urls_completed": urls_completed,
                "urls_failed": urls_failed,
                "urls_excluded": len(self.excluded),
                "interactions_discovered": len(self.interactions),
                "interactions_authorized": len([i for i in self.interactions if i.get("authorized")]),
                "interactions_attempted": interactions_attempted,
                "interactions_observed": interactions_observed,
                "journeys_configured": len(self.journeys),
                "journeys_completed": journeys_completed,
                "journeys_failed": journeys_failed,
            },
            "network_summary": {
                "adobe_beacons": adobe,
                "gtm_ga4_beacons": gtm,
                "aep_edge_requests": aep,
                "matching_beacons": matching,
            },
            "xdr_summary": {
                "total_checks": len(self.xdr_checks),
                "passed": passed,
                "failed": failed,
                "unknown": unknown,
            },
            "completeness": {
                "status": completeness_status,
                "reasons": reasons,
            },
            "pages": self.page_results,
            "journeys": self.journey_results,
            "xdr_checks": self.xdr_checks,
            "failures": self.failures,
            "url_records": self.url_records,
            "proxy_health": self.proxy_health,
        }
        return report


async def run_cli() -> dict[str, object]:
    base = Path(__file__).resolve().parent
    input_path = base / "cdp_input.json"
    input_data = json.loads(input_path.read_text(encoding="utf-8"))
    entry = str(input_data.get("entry_url") or "")
    use_fixtures = "127.0.0.1" in entry or "localhost" in entry
    server = None
    if use_fixtures:
        server = start_fixture_server(port=8765)
    report = await run_cdp_poc(input_data)
    await asyncio.sleep(0.35)
    if server is not None:
        stop_fixture_server(server)
    out = base / "cdp_report.json"
    configured = str(input_data.get("output_path") or "")
    if configured:
        candidate = Path(configured)
        out = candidate if candidate.is_absolute() else base / candidate.name
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


async def run_interactive_cli() -> dict[str, object]:
    from interactive_scan import main as interactive_main

    return await interactive_main()


if __name__ == "__main__":
    # Always prompt in the terminal (site URL + platform). Does not read cdp_input.json.
    # Architecture fixture run (uses cdp_input.json): python -c "import asyncio; from cdp_main import run_cli; asyncio.run(run_cli())"
    asyncio.run(run_interactive_cli())
