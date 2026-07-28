"""Interactive site scan PoC.

Prompts for site URL and analytics platform (GTM / Adobe / AEP / All),
crawls in-domain pages, then checks page_view, every button, and scroll.

Usage:
  cd backend/experiments/cdp-arch
  python interactive_scan.py
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse, urlunparse

import nodriver as uc
from nodriver import cdp

BASE_DIR = Path(__file__).resolve().parent
OUT_PATH = BASE_DIR / "scan_report.json"
STAMP_ATTR = "data-scan-btn"
MAX_PAGES = 40
MAX_BUTTONS_PER_PAGE = 30
NAV_TIMEOUT_S = 45.0
BEACON_WAIT_S = 5.0
CONSENT_SELECTORS = [
    "#onetrust-accept-btn-handler",
    "button[data-consent=accept]",
    "button#accept-cookies",
    ".cookie-accept",
]

PLATFORM_CHOICES = {
    "1": ("gtm", ["gtm"]),
    "2": ("adobe", ["adobe"]),
    "3": ("aep", ["aep"]),
    "4": ("all", ["gtm", "adobe", "aep"]),
    "gtm": ("gtm", ["gtm"]),
    "adobe": ("adobe", ["adobe"]),
    "aep": ("aep", ["aep"]),
    "all": ("all", ["gtm", "adobe", "aep"]),
}

SENDBEACON_HOOK = r"""
(() => {
  if (window.__scanBeaconPatched) return true;
  window.__scanBeaconPatched = true;
  window.__scanBeaconCapture = window.__scanBeaconCapture || [];
  if (!navigator.sendBeacon) return true;
  var orig = navigator.sendBeacon.bind(navigator);
  navigator.sendBeacon = function(url, data) {
    var entry = { url: String(url || ""), body: "", t: Date.now() };
    window.__scanBeaconCapture.push(entry);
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
  if (window.__scanFetchPatched) return true;
  window.__scanFetchPatched = true;
  window.__scanBeaconCapture = window.__scanBeaconCapture || [];
  if (!window.fetch) return true;
  var origFetch = window.fetch.bind(window);
  window.fetch = function(input, init) {
    var url = (typeof input === "string") ? input : ((input && input.url) || "");
    var body = init && init.body;
    if (typeof body === "string") {
      window.__scanBeaconCapture.push({ url: String(url), body: body, t: Date.now() });
    }
    return origFetch(input, init);
  };
  return true;
})();
"""

DISCOVER_BUTTONS_JS = f"""
(() => {{
  const ATTR = {json.dumps(STAMP_ATTR)};
  document.querySelectorAll('[' + ATTR + ']').forEach((el) => el.removeAttribute(ATTR));
  document.querySelectorAll('.animate-on-scroll:not(.visible)').forEach((el) => {{
    el.classList.add('visible');
  }});
  const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
  const sel = [
    'button:not([disabled])',
    'input[type="button"]:not([disabled])',
    'input[type="submit"]:not([disabled])',
    'a[role="button"]',
    '[role="button"]',
    'a.btn',
    'a.button',
    'a.btn-primary',
    '.btn:not(div):not(section)',
    '.team-card',
    '[data-leader-id]',
  ].join(',');
  const nodes = Array.from(document.querySelectorAll(sel));
  const seen = new Set();
  const out = [];
  const isVisible = (el) => {{
    const st = window.getComputedStyle(el);
    if (!st || st.display === 'none' || st.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    return r.width > 2 && r.height > 2;
  }};
  for (const el of nodes) {{
    if (!isVisible(el)) continue;
    const interactiveParent = el.closest('[role="button"], button, a, .team-card, [data-leader-id]');
    const target = interactiveParent || el;
    if (seen.has(target)) continue;
    seen.add(target);
    const idx = out.length + 1;
    target.setAttribute(ATTR, String(idx));
    const text = clean(
      target.getAttribute('aria-label')
      || target.innerText
      || target.textContent
      || target.getAttribute('value')
      || target.getAttribute('title')
      || target.tagName
    ).slice(0, 120);
    const section = target.closest('section, article, .card, .team-card, li, header');
    const headingEl = section
      ? section.querySelector('h1,h2,h3,h4,.title,.card-title,.heading')
      : null;
    const heading = clean(
      (headingEl && headingEl.innerText)
      || target.getAttribute('aria-label')
      || target.getAttribute('title')
      || ''
    ).slice(0, 120);
    out.push({{
      index: idx,
      tag: (target.tagName || '').toLowerCase(),
      text: text || ('control-' + idx),
      heading: heading,
      href: clean(target.getAttribute('href') || target.href || ''),
      selector: '[' + ATTR + '=\"' + idx + '\"]',
    }});
  }}
  return JSON.stringify(out);
}})()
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

SCROLL_JS = r"""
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


def safe_print(msg: str) -> None:
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        print(msg.encode("ascii", "replace").decode("ascii"), flush=True)


def prompt_site_and_platform() -> tuple[str, str, list[str]]:
    safe_print("")
    safe_print("=== Analytics Site Scan ===")
    safe_print("")
    raw = input("Enter site URL (e.g. https://example.com/): ").strip()
    if not raw:
        raise SystemExit("No URL entered.")
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    safe_print("")
    safe_print("Select analytics platform to check:")
    safe_print("  1) GTM")
    safe_print("  2) Adobe Analytics")
    safe_print("  3) AEP")
    safe_print("  4) All (GTM + Adobe + AEP)")
    choice = input("Enter option [1-4]: ").strip().lower()
    if choice not in PLATFORM_CHOICES:
        raise SystemExit("Invalid platform option.")
    label, platforms = PLATFORM_CHOICES[choice]
    return raw, label, platforms


def normalize_url(raw: str, allowed_host: str) -> str:
    parsed = urlparse(str(raw or "").strip())
    if parsed.scheme not in ("http", "https"):
        return ""
    host = (parsed.hostname or "").lower()
    if host != allowed_host and not host.endswith("." + allowed_host):
        return ""
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    netloc = host
    if parsed.port:
        netloc = f"{host}:{parsed.port}"
    return urlunparse((parsed.scheme.lower(), netloc, path, "", "", ""))


def classify_platform(url: str) -> str:
    lower = url.lower()
    if "/b/ss/" in lower:
        return "adobe"
    if "g/collect" in lower or "/collect?" in lower or lower.endswith("/collect"):
        return "gtm"
    if "/ee/" in lower and ("/interact" in lower or "/collect" in lower):
        return "aep"
    return ""


def extract_payload_detail(platform: str, url: str, body: str) -> dict[str, Any]:
    detail: dict[str, Any] = {"platform": platform}
    params = parse_qs(urlparse(url).query)
    if platform == "gtm":
        en = (params.get("en") or [""])[0]
        dl = (params.get("dl") or [""])[0]
        dt = (params.get("dt") or [""])[0]
        tid = (params.get("tid") or [""])[0]
        if en:
            detail["event"] = en
        if tid:
            detail["measurement_id"] = tid
        if dl:
            detail["page_url"] = dl
        if dt:
            detail["page_title"] = dt
        return detail
    if platform == "adobe":
        for key in ("events", "pageName", "pev2", "pe", "c.", "v."):
            if key in params:
                detail[key.rstrip(".")] = (params.get(key) or [""])[0]
        page_name = (params.get("pageName") or params.get("pageName".lower()) or [""])[0]
        if page_name:
            detail["page_name"] = page_name
        pev2 = (params.get("pev2") or [""])[0]
        if pev2:
            detail["link_name"] = pev2
        events = (params.get("events") or [""])[0]
        if events:
            detail["events"] = events
        return detail
    if platform == "aep":
        detail["endpoint"] = url.split("?")[0]
        if body:
            try:
                parsed = json.loads(body)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                events = parsed.get("events")
                if isinstance(events, list) and events:
                    xdm = events[0].get("xdm") if isinstance(events[0], dict) else None
                    if isinstance(xdm, dict):
                        event_type = xdm.get("eventType")
                        if event_type:
                            detail["event_type"] = event_type
                        web = xdm.get("web")
                        if isinstance(web, dict):
                            page = web.get("webPageDetails")
                            if isinstance(page, dict):
                                if page.get("URL"):
                                    detail["page_url"] = page.get("URL")
                                if page.get("name"):
                                    detail["page_name"] = page.get("name")
                            interaction = web.get("webInteraction")
                            if isinstance(interaction, dict):
                                if interaction.get("name"):
                                    detail["interaction_name"] = interaction.get("name")
                                if interaction.get("type"):
                                    detail["interaction_type"] = interaction.get("type")
                        heal = None
                        for key, value in xdm.items():
                            if isinstance(value, dict) and "healCorrelationId" in value:
                                heal = value.get("healCorrelationId")
                                break
                        if heal:
                            detail["heal_correlation_id"] = heal
        return detail
    return detail


def match_beacons(
    beacons: list[dict[str, Any]],
    platforms: list[str],
    since: int,
) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    for item in beacons[since:]:
        platform = str(item.get("platform") or "")
        if platform and platform in platforms:
            matched.append(item)
    return matched


class SiteScanner:
    def __init__(self, entry_url: str, platform_label: str, platforms: list[str]) -> None:
        self.entry_url = entry_url
        self.platform_label = platform_label
        self.platforms = platforms
        self.allowed_host = (urlparse(entry_url).hostname or "").lower()
        self.browser: Any = None
        self.results: list[dict[str, Any]] = []
        self.pages_scanned: list[str] = []
        self.failed_pages: list[str] = []

    async def run(self) -> dict[str, Any]:
        started = time.perf_counter()
        started_at = datetime.now(timezone.utc).isoformat()
        self.browser = await uc.start(headless=True)
        urls = await self.crawl_urls()
        safe_print(f"Discovered {len(urls)} page(s). Scanning...")
        for index, url in enumerate(urls, start=1):
            safe_print(f"  [{index}/{len(urls)}] {url}")
            outcomes = await asyncio.gather(self.scan_page(url), return_exceptions=True)
            page_rows = outcomes[0]
            if isinstance(page_rows, BaseException):
                self.failed_pages.append(url)
                self.results.append(
                    {
                        "page": url,
                        "interaction": "page_scan",
                        "name": "page_scan",
                        "result": "fail",
                        "reason": str(page_rows),
                    }
                )
                continue
            if isinstance(page_rows, list):
                self.results.extend(page_rows)
                self.pages_scanned.append(url)
        if self.browser is not None:
            await asyncio.gather(self.browser.aclose(), return_exceptions=True)
            process = getattr(self.browser, "_process", None)
            if process is not None and getattr(process, "returncode", None) is None:
                process.terminate()
            self.browser = None
        duration_s = round(time.perf_counter() - started, 3)
        report = self.build_report(started_at, duration_s)
        OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
        self.print_summary(report)
        safe_print(f"\nReport saved: {OUT_PATH}")
        return report

    async def crawl_urls(self) -> list[str]:
        start = normalize_url(self.entry_url, self.allowed_host) or self.entry_url
        frontier: deque[str] = deque([start])
        seen: set[str] = {start}
        ordered: list[str] = []
        tab = await self.browser.get("about:blank")
        await self.install_hooks(tab)
        while frontier and len(ordered) < MAX_PAGES:
            url = frontier.popleft()
            ordered.append(url)
            links = await self.collect_links(tab, url)
            for link in links:
                normalized = normalize_url(link, self.allowed_host)
                if not normalized or normalized in seen:
                    continue
                seen.add(normalized)
                frontier.append(normalized)
                if len(seen) >= MAX_PAGES:
                    break
        await asyncio.gather(tab.close(), return_exceptions=True)
        return ordered

    async def collect_links(self, tab: Any, url: str) -> list[str]:
        await tab.get(url)
        await asyncio.sleep(1.2)
        await self.apply_consent(tab)
        await self.bounded_scroll(tab)
        raw = await tab.evaluate(EXTRACT_LINKS_JS)
        if not isinstance(raw, str):
            return []
        data = json.loads(raw)
        if not isinstance(data, list):
            return []
        return [str(x) for x in data if x]

    async def scan_page(self, url: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        tab = await self.browser.get("about:blank", new_tab=True)
        bucket: list[dict[str, Any]] = []
        await self.attach_network(tab, bucket)
        await self.install_hooks(tab)
        await tab.get(url)
        await asyncio.sleep(1.5)
        await self.apply_consent(tab)
        await self.wait_for_platform_beacon(bucket, BEACON_WAIT_S)
        await self.drain_hooks(tab, bucket, url)

        page_view_row = self.make_row(
            page_url=url,
            interaction="page_view",
            name="page_view",
            metadata="",
            beacons=match_beacons(bucket, self.platforms, 0),
        )
        rows.append(page_view_row)

        buttons = await self.discover_buttons(tab)
        for button in buttons[:MAX_BUTTONS_PER_PAGE]:
            before = len(bucket)
            selector = str(button.get("selector") or "")
            clicked = await self.click_selector(tab, selector)
            if not clicked:
                rows.append(
                    {
                        "page": url,
                        "interaction": "button_click",
                        "name": str(button.get("text") or selector),
                        "metadata": str(button.get("heading") or ""),
                        "result": "fail",
                        "reason": "click_failed",
                    }
                )
                continue
            await self.wait_for_platform_beacon(bucket[before:], BEACON_WAIT_S)
            await self.drain_hooks(tab, bucket, url)
            matched = match_beacons(bucket, self.platforms, before)
            rows.append(
                self.make_row(
                    page_url=url,
                    interaction="button_click",
                    name=str(button.get("text") or selector),
                    metadata=str(button.get("heading") or ""),
                    beacons=matched,
                )
            )
            current = await tab.evaluate("location.href")
            if isinstance(current, str) and normalize_url(current, self.allowed_host) not in ("", url):
                await tab.get(url)
                await asyncio.sleep(1.0)
                await self.discover_buttons(tab)

        before_scroll = len(bucket)
        await self.bounded_scroll(tab)
        await self.wait_for_platform_beacon(bucket[before_scroll:], BEACON_WAIT_S)
        await self.drain_hooks(tab, bucket, url)
        scroll_matched = match_beacons(bucket, self.platforms, before_scroll)
        rows.append(
            self.make_row(
                page_url=url,
                interaction="scroll",
                name="scroll",
                metadata="",
                beacons=scroll_matched,
            )
        )
        await asyncio.gather(tab.close(), return_exceptions=True)
        return rows

    def make_row(
        self,
        page_url: str,
        interaction: str,
        name: str,
        metadata: str,
        beacons: list[dict[str, Any]],
    ) -> dict[str, Any]:
        if not beacons:
            row: dict[str, Any] = {
                "page": page_url,
                "interaction": interaction,
                "name": name,
                "result": "fail",
            }
            if interaction == "button_click":
                row["metadata"] = metadata
            return row
        best = beacons[0]
        detail = extract_payload_detail(
            str(best.get("platform") or ""),
            str(best.get("url") or ""),
            str(best.get("body") or ""),
        )
        row = {
            "page": page_url,
            "interaction": interaction,
            "name": name,
            "result": "pass",
            "payload": detail,
        }
        if interaction == "button_click":
            row["metadata"] = metadata
        return row

    async def install_hooks(self, tab: Any) -> None:
        await tab.send(
            cdp.page.add_script_to_evaluate_on_new_document(source=SENDBEACON_HOOK + "\n" + FETCH_HOOK)
        )
        await tab.evaluate(SENDBEACON_HOOK)
        await tab.evaluate(FETCH_HOOK)

    async def attach_network(self, tab: Any, bucket: list[dict[str, Any]]) -> None:
        await tab.send(cdp.network.enable())

        def on_request(event: Any) -> None:
            request = event.request
            url = str(getattr(request, "url", "") or "")
            body = str(getattr(request, "post_data", "") or "")
            platform = classify_platform(url)
            item = {"url": url, "body": body, "platform": platform, "source": "cdp"}
            bucket.append(item)

        tab.add_handler(cdp.network.RequestWillBeSent, on_request)

    async def drain_hooks(self, tab: Any, bucket: list[dict[str, Any]], page_url: str) -> None:
        raw = await tab.evaluate("JSON.stringify(window.__scanBeaconCapture || [])")
        if not isinstance(raw, str):
            return
        items = json.loads(raw)
        if not isinstance(items, list):
            return
        for item in items:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "")
            body = str(item.get("body") or "")
            platform = classify_platform(url)
            if not platform:
                continue
            bucket.append(
                {
                    "url": url,
                    "body": body,
                    "platform": platform,
                    "source": "hook",
                    "page_url": page_url,
                }
            )
        await tab.evaluate("window.__scanBeaconCapture = []; true;")

    async def wait_for_platform_beacon(self, bucket: list[dict[str, Any]], timeout_s: float) -> bool:
        deadline = time.time() + max(0.2, timeout_s)
        while time.time() < deadline:
            for item in bucket:
                if item.get("platform") in self.platforms:
                    return True
            await asyncio.sleep(0.05)
        return False

    async def apply_consent(self, tab: Any) -> None:
        for selector in CONSENT_SELECTORS:
            exists = await tab.evaluate(
                f"!!document.querySelector({json.dumps(selector)})"
            )
            if exists:
                await self.click_selector(tab, selector)
                await asyncio.sleep(0.4)
                return

    async def click_selector(self, tab: Any, selector: str) -> bool:
        script = f"""
        (() => {{
          const el = document.querySelector({json.dumps(selector)});
          if (!el) return false;
          el.scrollIntoView({{block: 'center', inline: 'nearest'}});
          el.click();
          return true;
        }})()
        """
        result = await tab.evaluate(script)
        return bool(result)

    async def discover_buttons(self, tab: Any) -> list[dict[str, Any]]:
        await tab.evaluate(
            """
            (() => {
              document.querySelectorAll('.animate-on-scroll:not(.visible)').forEach((el) => {
                el.classList.add('visible');
              });
              window.scrollTo(0, Math.min(800, document.body.scrollHeight || 800));
              return true;
            })()
            """
        )
        await asyncio.sleep(0.4)
        await tab.evaluate("window.scrollTo(0, 0); true;")
        await asyncio.sleep(0.2)
        raw = await tab.evaluate(DISCOVER_BUTTONS_JS)
        if isinstance(raw, str):
            data = json.loads(raw)
            if isinstance(data, list):
                return [x for x in data if isinstance(x, dict)]
        return []

    async def bounded_scroll(self, tab: Any) -> None:
        last_height = -1
        stable = 0
        for _ in range(8):
            raw = await tab.evaluate(SCROLL_JS)
            height = 0
            if isinstance(raw, str):
                meta = json.loads(raw)
                if isinstance(meta, dict):
                    height = int(meta.get("height") or 0)
            await asyncio.sleep(0.25)
            if height == last_height:
                stable += 1
            else:
                stable = 0
            last_height = height
            if stable >= 2:
                break

    def build_report(self, started_at: str, duration_s: float) -> dict[str, Any]:
        passed = [r for r in self.results if r.get("result") == "pass"]
        failed = [r for r in self.results if r.get("result") == "fail"]
        by_page: dict[str, list[dict[str, Any]]] = {}
        for row in self.results:
            page = str(row.get("page") or "")
            by_page.setdefault(page, []).append(row)
        pages_out = []
        for page, rows in by_page.items():
            pages_out.append(
                {
                    "url": page,
                    "checks": rows,
                    "summary": {
                        "total": len(rows),
                        "pass": len([r for r in rows if r.get("result") == "pass"]),
                        "fail": len([r for r in rows if r.get("result") == "fail"]),
                    },
                }
            )
        return {
            "site": self.entry_url,
            "platform": self.platform_label,
            "started_at": started_at,
            "duration_seconds": duration_s,
            "pages_crawled": len(self.pages_scanned),
            "pages_failed": self.failed_pages,
            "summary": {
                "total_checks": len(self.results),
                "pass": len(passed),
                "fail": len(failed),
            },
            "pages": pages_out,
        }

    def print_summary(self, report: dict[str, Any]) -> None:
        safe_print("")
        safe_print("=== Scan Summary ===")
        safe_print(f"Site: {report.get('site')}")
        safe_print(f"Platform: {report.get('platform')}")
        safe_print(f"Pages crawled: {report.get('pages_crawled')}")
        summary = report.get("summary") if isinstance(report.get("summary"), dict) else {}
        safe_print(
            f"Checks: {summary.get('total_checks')} | "
            f"Pass: {summary.get('pass')} | Fail: {summary.get('fail')}"
        )
        safe_print("")
        for page in report.get("pages") if isinstance(report.get("pages"), list) else []:
            if not isinstance(page, dict):
                continue
            safe_print(f"Page: {page.get('url')}")
            checks = page.get("checks") if isinstance(page.get("checks"), list) else []
            for check in checks:
                if not isinstance(check, dict):
                    continue
                name = str(check.get("name") or "")
                result = str(check.get("result") or "").upper()
                interaction = str(check.get("interaction") or "")
                meta = str(check.get("metadata") or "")
                line = f"  - [{result}] {interaction}: {name}"
                if meta:
                    line += f" | metadata: {meta}"
                safe_print(line)
                if result == "PASS" and isinstance(check.get("payload"), dict):
                    payload = check["payload"]
                    bits = [f"{k}={v}" for k, v in payload.items() if v not in ("", None)]
                    if bits:
                        safe_print("      " + "; ".join(bits[:8]))
            safe_print("")


async def main() -> dict[str, Any]:
    entry_url, platform_label, platforms = prompt_site_and_platform()
    safe_print("")
    safe_print(f"Starting scan for {entry_url}")
    safe_print(f"Checking platform(s): {', '.join(platforms)}")
    safe_print("")
    scanner = SiteScanner(entry_url, platform_label, platforms)
    return await scanner.run()


if __name__ == "__main__":
    asyncio.run(main())
