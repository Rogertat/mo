"""Low-level nodriver/CDP helpers for the audit interaction slice."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Dict, List, Optional

from core.audit.cdp_slice.beacon import classify_platform

STAMP_ATTR = "data-cdp-audit-btn"

SENDBEACON_HOOK = r"""
(() => {
  if (window.__cdpAuditBeaconPatched) return true;
  window.__cdpAuditBeaconPatched = true;
  window.__cdpAuditBeaconCapture = window.__cdpAuditBeaconCapture || [];
  if (!navigator.sendBeacon) return true;
  var orig = navigator.sendBeacon.bind(navigator);
  navigator.sendBeacon = function(url, data) {
    var entry = { url: String(url || ""), body: "", t: Date.now() };
    window.__cdpAuditBeaconCapture.push(entry);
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
  if (window.__cdpAuditFetchPatched) return true;
  window.__cdpAuditFetchPatched = true;
  window.__cdpAuditBeaconCapture = window.__cdpAuditBeaconCapture || [];
  if (!window.fetch) return true;
  var origFetch = window.fetch.bind(window);
  window.fetch = function(input, init) {
    var url = (typeof input === "string") ? input : ((input && input.url) || "");
    var body = init && init.body;
    if (typeof body === "string") {
      window.__cdpAuditBeaconCapture.push({ url: String(url), body: body, t: Date.now() });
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

CONSENT_SELECTORS = [
    "#onetrust-accept-btn-handler",
    "button[data-consent=accept]",
    "button#accept-cookies",
    ".cookie-accept",
]


async def install_hooks(tab: Any) -> None:
    from nodriver import cdp

    await tab.send(
        cdp.page.add_script_to_evaluate_on_new_document(source=SENDBEACON_HOOK + "\n" + FETCH_HOOK)
    )
    await tab.evaluate(SENDBEACON_HOOK)
    await tab.evaluate(FETCH_HOOK)


async def attach_network(tab: Any, bucket: List[Dict[str, Any]]) -> None:
    from nodriver import cdp

    await tab.send(cdp.network.enable())

    def on_request(event: Any) -> None:
        request = event.request
        url = str(getattr(request, "url", "") or "")
        body = str(getattr(request, "post_data", "") or "")
        platform = classify_platform(url)
        bucket.append(
            {
                "url": url,
                "body": body,
                "platform": platform,
                "source": "cdp",
                "t": time.time(),
            }
        )

    tab.add_handler(cdp.network.RequestWillBeSent, on_request)


async def drain_hooks(tab: Any, bucket: List[Dict[str, Any]]) -> None:
    raw = await tab.evaluate("JSON.stringify(window.__cdpAuditBeaconCapture || [])")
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
                "t": time.time(),
            }
        )
    await tab.evaluate("window.__cdpAuditBeaconCapture = []; true;")


async def wait_for_platform_beacon(
    bucket: List[Dict[str, Any]],
    platform_id: str,
    timeout_s: float,
    *,
    since: int = 0,
) -> bool:
    deadline = time.time() + max(0.2, timeout_s)
    while time.time() < deadline:
        for item in bucket[since:]:
            if item.get("platform") == platform_id:
                return True
        await asyncio.sleep(0.05)
    return False


async def apply_consent(tab: Any) -> None:
    for selector in CONSENT_SELECTORS:
        exists = await tab.evaluate(f"!!document.querySelector({json.dumps(selector)})")
        if exists:
            await click_selector(tab, selector)
            await asyncio.sleep(0.4)
            return


async def click_selector(tab: Any, selector: str) -> bool:
    script = f"""
    (() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return false;
      el.scrollIntoView({{block: 'center', inline: 'nearest'}});
      el.click();
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def discover_buttons(tab: Any) -> List[Dict[str, Any]]:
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
    await asyncio.sleep(0.35)
    await tab.evaluate("window.scrollTo(0, 0); true;")
    await asyncio.sleep(0.2)
    raw = await tab.evaluate(DISCOVER_BUTTONS_JS)
    if isinstance(raw, str):
        data = json.loads(raw)
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
    return []


async def bounded_scroll(tab: Any, steps: int = 8) -> None:
    last_height = -1
    stable = 0
    for _ in range(steps):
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
