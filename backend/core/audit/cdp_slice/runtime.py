"""Low-level nodriver/CDP helpers for the audit interaction slice."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Dict, List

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

DISCOVER_GENERIC_JS = r"""
(() => {
  const ATTR = %ATTR%;
  const SEL = %SEL%;
  const PREFIX = %PREFIX%;
  const MAX = %MAX%;
  const VISIBLE_ONLY = %VISIBLE_ONLY%;
  document.querySelectorAll('[' + ATTR + ']').forEach((el) => {
    if (String(el.getAttribute(ATTR) || '').startsWith(PREFIX + ':')) el.removeAttribute(ATTR);
  });
  document.querySelectorAll('.animate-on-scroll:not(.visible)').forEach((el) => {
    el.classList.add('visible');
  });
  const clean = (t) => String(t || '').replace(/\s+/g, ' ').trim();
  const classBlob = (el) => clean((typeof el.className === 'string' ? el.className : (el.getAttribute('class') || '')) || '').slice(0, 240);
  const stableUid = (el) => {
    const ATTR_UID = 'data-cdp-audit-uid';
    let uid = clean(el.getAttribute(ATTR_UID) || '');
    if (uid) return uid;
    window.__cdpAuditUidSeq = (window.__cdpAuditUidSeq || 0) + 1;
    uid = 'u' + String(window.__cdpAuditUidSeq);
    el.setAttribute(ATTR_UID, uid);
    return uid;
  };
  const placementIdFor = (el) => {
    if (el.closest('.hero, [class*="hero"], [class*="banner"], .hero-cta, .banner-cta')) return 'hero_banner';
    if (el.closest('.team-card, .card, a.card, [class*="card"], [data-leader-id]')) return 'card_listing';
    if (el.closest('footer, .footer, [class*="footer"]')) return 'footer';
    if (el.closest('header, nav, [role="navigation"]')) return 'header_nav';
    if (el.closest('aside, .sidebar, [class*="sidebar"]')) return 'sidebar';
    if (el.closest('.swiper, .slick-slider, [class*="carousel"], [class*="slider"]')) return 'carousel';
    if (el.closest('[role="dialog"], [aria-modal="true"], .modal, .drawer, .offcanvas, .overlay')) return 'popup_overlay';
    return '';
  };
  const navRoleFor = (el) => {
    if (el.closest('a.logo, .logo a, .logo, .navbar-brand, [class*="logo"], [aria-label*="home" i], [aria-label*="logo" i]')) {
      return 'logo_home';
    }
    return '';
  };
  const shadowPathFor = (el) => {
    const parts = [];
    let cur = el;
    while (cur) {
      const root = cur.getRootNode && cur.getRootNode();
      if (root && root !== document && root.host) {
        const host = root.host;
        const tag = (host.tagName || 'host').toLowerCase();
        const id = host.id ? ('#' + host.id) : '';
        parts.unshift(tag + id);
        cur = host;
        continue;
      }
      break;
    }
    return parts.join('>>');
  };
  const queryAllDeep = (root, sel) => {
    const found = [];
    const visit = (node) => {
      if (!node || !node.querySelectorAll) return;
      try {
        found.push(...Array.from(node.querySelectorAll(sel)));
      } catch (e) {}
      let all = [];
      try {
        all = Array.from(node.querySelectorAll('*'));
      } catch (e) {}
      for (const el of all) {
        // Pierce open shadow roots only; closed roots are recorded via frame/CDP limitations.
        if (el.shadowRoot) {
          visit(el.shadowRoot);
        }
      }
    };
    visit(root);
    return found;
  };
  let nodes = [];
  try {
    nodes = queryAllDeep(document, SEL);
  } catch (e) {
    return JSON.stringify([]);
  }
  const isInteractive = (el) => {
    const t = (el.tagName || '').toLowerCase();
    if (t === 'a' || t === 'button' || t === 'input' || t === 'summary' || t === 'select' || t === 'textarea') return true;
    const role = String(el.getAttribute('role') || '').toLowerCase();
    return role === 'button' || role === 'link' || role === 'tab' || role === 'menuitem';
  };
  // Prefer real controls over wrapper ancestors matched by broad aria/class selectors.
  if (nodes.some(isInteractive)) {
    nodes = nodes.filter(isInteractive);
  }
  nodes = nodes.filter((el) => !nodes.some((other) => other !== el && el.contains(other)));
  const seen = new Set();
  const out = [];
  const isVisible = (el) => {
    const st = window.getComputedStyle(el);
    if (!st || st.display === 'none' || st.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };
  for (const el of nodes) {
    if (MAX > 0 && out.length >= MAX) break;
    if (VISIBLE_ONLY && !isVisible(el)) continue;
    if (seen.has(el)) continue;
    seen.add(el);
    const idx = out.length + 1;
    const stamp = PREFIX + ':' + idx;
    el.setAttribute(ATTR, stamp);
    const text = clean(
      el.getAttribute('aria-label')
      || el.innerText
      || el.textContent
      || el.getAttribute('value')
      || el.getAttribute('title')
      || el.tagName
    ).slice(0, 120);
    const section = el.closest('section, article, .card, .team-card, li, header, form, nav');
    const headingEl = section
      ? section.querySelector('h1,h2,h3,h4,.title,.card-title,.heading,legend')
      : null;
    const heading = clean(
      (headingEl && headingEl.innerText)
      || el.getAttribute('aria-label')
      || el.getAttribute('title')
      || ''
    ).slice(0, 120);
    const shadowPath = shadowPathFor(el);
    out.push({
      index: idx,
      tag: (el.tagName || '').toLowerCase(),
      text: text || (PREFIX + '-' + idx),
      heading: heading,
      href: clean(el.getAttribute('href') || el.href || ''),
      id: clean(el.id || ''),
      name: clean(el.getAttribute('name') || ''),
      title: clean(el.getAttribute('title') || ''),
      placeholder: clean(el.getAttribute('placeholder') || ''),
      class_name: classBlob(el),
      role: clean(el.getAttribute('role') || '').toLowerCase(),
      aria_label: clean(el.getAttribute('aria-label') || ''),
      aria_haspopup: clean(el.getAttribute('aria-haspopup') || '').toLowerCase(),
      input_type: clean(el.getAttribute('type') || '').toLowerCase(),
      parent_container: (() => {
        const parent = el.closest('header, footer, nav, aside, section, article, form, .card, .team-card, .hero, .banner, [role="dialog"]');
        return parent ? (parent.tagName || '').toLowerCase() : '';
      })(),
      placement_id: placementIdFor(el),
      audit_uid: stableUid(el),
      nav_role: navRoleFor(el),
      has_image: !!(el.querySelector && el.querySelector('img')),
      selector: '[' + ATTR + '="' + stamp + '"]',
      shadow_path: shadowPath,
      in_open_shadow: !!shadowPath,
      closed_shadow_root: false,
    });
  }
  return JSON.stringify(out);
})()
"""

COLLECT_FRAME_TREE_JS = r"""
(() => {
  const frames = [];
  const list = Array.from(document.querySelectorAll('iframe'));
  list.forEach((iframe, i) => {
    const item = {
      frame_id: 'iframe-' + i,
      url: String(iframe.src || ''),
      path: ['iframe', String(i)],
      accessible: false,
      reason: '',
    };
    try {
      const doc = iframe.contentDocument;
      if (doc) {
        item.accessible = true;
        try {
          item.url = String((iframe.contentWindow && iframe.contentWindow.location && iframe.contentWindow.location.href) || item.url);
        } catch (e) {}
      } else {
        item.reason = 'inaccessible_frame';
      }
    } catch (e) {
      item.reason = 'cross_origin';
    }
    frames.push(item);
  });
  return JSON.stringify(frames);
})()
"""

# Last discovery limitations from frame/shadow passes (API-compatible list return).
_LAST_DISCOVERY_LIMITATIONS: List[Dict[str, Any]] = []


def get_last_discovery_limitations() -> List[Dict[str, Any]]:
    return list(_LAST_DISCOVERY_LIMITATIONS)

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


async def hover_selector(tab: Any, selector: str) -> bool:
    script = f"""
    (() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return false;
      el.scrollIntoView({{block: 'center', inline: 'nearest'}});
      const rect = el.getBoundingClientRect();
      const x = rect.left + rect.width / 2;
      const y = rect.top + rect.height / 2;
      el.dispatchEvent(new MouseEvent('mouseover', {{ bubbles: true, clientX: x, clientY: y }}));
      el.dispatchEvent(new MouseEvent('mouseenter', {{ bubbles: true, clientX: x, clientY: y }}));
      el.dispatchEvent(new MouseEvent('mousemove', {{ bubbles: true, clientX: x, clientY: y }}));
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def fill_selector(tab: Any, selector: str, value: str) -> bool:
    script = f"""
    (() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return false;
      el.scrollIntoView({{block: 'center', inline: 'nearest'}});
      el.focus();
      el.value = {json.dumps(value)};
      el.dispatchEvent(new Event('input', {{ bubbles: true }}));
      el.dispatchEvent(new Event('change', {{ bubbles: true }}));
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def fill_and_submit(tab: Any, selector: str, value: str) -> bool:
    ok = await fill_selector(tab, selector, value)
    if not ok:
        return False
    script = f"""
    (() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return false;
      el.dispatchEvent(new KeyboardEvent('keydown', {{ key: 'Enter', bubbles: true }}));
      const form = el.closest('form');
      if (form) {{
        const btn = form.querySelector('button[type="submit"], input[type="submit"]');
        if (btn) btn.click();
      }}
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def form_engage(tab: Any, selector: str) -> bool:
    script = f"""
    (() => {{
      const form = document.querySelector({json.dumps(selector)});
      if (!form) return false;
      form.scrollIntoView({{block: 'center', inline: 'nearest'}});
      const field = form.querySelector(
        'input:not([type="hidden"]):not([type="submit"]):not([type="button"]), textarea, select'
      );
      if (field) {{
        field.focus();
        if (field.tagName === 'SELECT') {{
          if (field.options && field.options.length > 1) field.selectedIndex = 1;
        }} else if (field.type === 'checkbox' || field.type === 'radio') {{
          field.click();
        }} else {{
          field.value = field.type === 'email' ? 'audit@example.com' : 'audit-test';
          field.dispatchEvent(new Event('input', {{ bubbles: true }}));
          field.dispatchEvent(new Event('change', {{ bubbles: true }}));
        }}
      }}
      const submit = form.querySelector('button[type="submit"], input[type="submit"], button:not([type])');
      if (submit) submit.click();
      else if (form.requestSubmit) form.requestSubmit();
      else form.submit();
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def observe_selector(tab: Any, selector: str) -> bool:
    script = f"""
    (() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return false;
      el.scrollIntoView({{block: 'center', inline: 'nearest'}});
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def video_play(tab: Any, selector: str) -> bool:
    script = f"""
    (() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return false;
      el.scrollIntoView({{block: 'center', inline: 'nearest'}});
      if (el.tagName === 'VIDEO') {{
        try {{ el.play(); }} catch (e) {{}}
        el.click();
        return true;
      }}
      el.click();
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def horizontal_scroll(tab: Any, selector: str) -> bool:
    script = f"""
    (() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) {{
        window.scrollBy(200, 0);
        return true;
      }}
      el.scrollLeft = (el.scrollLeft || 0) + Math.max(120, Math.floor((el.clientWidth || 200) * 0.6));
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def run_gesture(tab: Any, kind: str, selector: str) -> bool:
    if kind == "gesture_swipe":
        script = f"""
        (() => {{
          const el = document.querySelector({json.dumps(selector)});
          if (!el) return false;
          const rect = el.getBoundingClientRect();
          const cx = rect.left + rect.width / 2;
          const cy = rect.top + rect.height / 2;
          const mk = (type, x) => new TouchEvent(type, {{
            bubbles: true, cancelable: true,
            touches: type === 'touchend' ? [] : [new Touch({{ identifier: 1, target: el, clientX: x, clientY: cy }})],
            changedTouches: [new Touch({{ identifier: 1, target: el, clientX: x, clientY: cy }})]
          }});
          el.dispatchEvent(mk('touchstart', cx));
          el.dispatchEvent(mk('touchmove', cx - 120));
          el.dispatchEvent(mk('touchend', cx - 120));
          return true;
        }})()
        """
        return bool(await tab.evaluate(script))
    if kind == "gesture_longpress":
        ok = bool(
            await tab.evaluate(
                f"""
                (() => {{
                  const el = document.querySelector({json.dumps(selector)});
                  if (!el) return false;
                  const rect = el.getBoundingClientRect();
                  const x = rect.left + rect.width / 2;
                  const y = rect.top + rect.height / 2;
                  el.dispatchEvent(new PointerEvent('pointerdown', {{ bubbles: true, clientX: x, clientY: y }}));
                  el.dispatchEvent(new MouseEvent('mousedown', {{ bubbles: true, clientX: x, clientY: y }}));
                  return true;
                }})()
                """
            )
        )
        await asyncio.sleep(0.7)
        await tab.evaluate(
            f"""
            (() => {{
              const el = document.querySelector({json.dumps(selector)});
              if (!el) return false;
              el.dispatchEvent(new PointerEvent('pointerup', {{ bubbles: true }}));
              el.dispatchEvent(new MouseEvent('mouseup', {{ bubbles: true }}));
              return true;
            }})()
            """
        )
        return ok
    script = f"""
    (() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return false;
      const rect = el.getBoundingClientRect();
      const x = rect.left + rect.width / 2;
      const y = rect.top + rect.height / 2;
      el.dispatchEvent(new PointerEvent('pointerdown', {{ bubbles: true, clientX: x, clientY: y }}));
      el.dispatchEvent(new PointerEvent('pointermove', {{ bubbles: true, clientX: x + 40, clientY: y + 20 }}));
      el.dispatchEvent(new PointerEvent('pointerup', {{ bubbles: true, clientX: x + 40, clientY: y + 20 }}));
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def set_file_input(tab: Any, selector: str, file_path: str) -> bool:
    from nodriver import cdp

    exists = await tab.evaluate(f"!!document.querySelector({json.dumps(selector)})")
    if not exists:
        return False
    try:
        doc = await tab.send(cdp.dom.get_document())
        node = await tab.send(cdp.dom.query_selector(doc.root.node_id, selector))
        if not node:
            return False
        await tab.send(cdp.dom.set_file_input_files(files=[file_path], node_id=node))
        return True
    except Exception:
        return bool(
            await tab.evaluate(
                f"""
                (() => {{
                  const el = document.querySelector({json.dumps(selector)});
                  if (!el) return false;
                  el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                  return true;
                }})()
                """
            )
        )


async def collect_frame_tree(tab: Any) -> List[Dict[str, Any]]:
    """List iframes and whether their documents are accessible from the main page."""
    raw = await tab.evaluate(COLLECT_FRAME_TREE_JS)
    if isinstance(raw, str):
        data = json.loads(raw)
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
    return []


async def _discover_in_accessible_iframe(
    tab: Any,
    *,
    frame_index: int,
    css_selector: str,
    prefix: str,
    max_items: int,
    require_visible: bool,
    frame_meta: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Run the same discovery semantics against one same-origin iframe document."""
    script = f"""
    (() => {{
      const ATTR = {json.dumps(STAMP_ATTR)};
      const SEL = {json.dumps(css_selector)};
      const PREFIX = {json.dumps(prefix + '-f' + str(frame_index))};
      const MAX = {max(0, int(max_items))};
      const VISIBLE_ONLY = {json.dumps(bool(require_visible))};
      const FRAME_PATH = {json.dumps(list(frame_meta.get('path') or ['iframe', str(frame_index)]))};
      const iframes = Array.from(document.querySelectorAll('iframe'));
      const iframe = iframes[{int(frame_index)}];
      if (!iframe) return JSON.stringify([]);
      let doc = null;
      try {{ doc = iframe.contentDocument; }} catch (e) {{ return JSON.stringify([]); }}
      if (!doc) return JSON.stringify([]);
      const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
      const queryAllDeep = (root, sel) => {{
        const found = [];
        const visit = (node) => {{
          if (!node || !node.querySelectorAll) return;
          try {{ found.push(...Array.from(node.querySelectorAll(sel))); }} catch (e) {{}}
          let all = [];
          try {{ all = Array.from(node.querySelectorAll('*')); }} catch (e) {{}}
          for (const el of all) {{
            if (el.shadowRoot) visit(el.shadowRoot);
          }}
        }};
        visit(root);
        return found;
      }};
      let nodes = [];
      try {{ nodes = queryAllDeep(doc, SEL); }} catch (e) {{ return JSON.stringify([]); }}
      const isVisible = (el) => {{
        try {{
          const st = (doc.defaultView || window).getComputedStyle(el);
          if (!st || st.display === 'none' || st.visibility === 'hidden') return false;
          const r = el.getBoundingClientRect();
          return r.width > 1 && r.height > 1;
        }} catch (e) {{ return true; }}
      }};
      const out = [];
      const seen = new Set();
      for (const el of nodes) {{
        if (MAX > 0 && out.length >= MAX) break;
        if (VISIBLE_ONLY && !isVisible(el)) continue;
        if (seen.has(el)) continue;
        seen.add(el);
        const idx = out.length + 1;
        const stamp = PREFIX + ':' + idx;
        try {{ el.setAttribute(ATTR, stamp); }} catch (e) {{}}
        out.push({{
          index: idx,
          tag: (el.tagName || '').toLowerCase(),
          text: clean(el.getAttribute('aria-label') || el.innerText || el.textContent || el.tagName).slice(0, 120),
          href: clean(el.getAttribute('href') || el.href || ''),
          id: clean(el.id || ''),
          name: clean(el.getAttribute('name') || ''),
          title: clean(el.getAttribute('title') || ''),
          placeholder: clean(el.getAttribute('placeholder') || ''),
          class_name: clean((typeof el.className === 'string' ? el.className : (el.getAttribute('class') || '')) || '').slice(0, 240),
          role: clean(el.getAttribute('role') || '').toLowerCase(),
          aria_label: clean(el.getAttribute('aria-label') || ''),
          input_type: clean(el.getAttribute('type') || '').toLowerCase(),
          selector: '[' + ATTR + '="' + stamp + '"]',
          frame_path: FRAME_PATH,
          frame_id: {json.dumps(str(frame_meta.get('frame_id') or ''))},
          inaccessible_frame: false,
        }});
      }}
      return JSON.stringify(out);
    }})()
    """
    raw = await tab.evaluate(script)
    if isinstance(raw, str):
        data = json.loads(raw)
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
    return []


async def discover_by_selector(
    tab: Any,
    *,
    css_selector: str,
    prefix: str,
    max_items: int = 0,
    require_visible: bool = True,
    include_frames: bool = True,
) -> List[Dict[str, Any]]:
    """Discover matching controls. ``max_items <= 0`` means no cap (return all).

    Set ``require_visible=False`` for controls that stay in the DOM while hidden
    until scroll (e.g. ``.back-to-top``).

    When ``include_frames`` is True, also discovers in accessible same-origin
    iframes via ``normalize_frame_tree`` and records inaccessible frames as
    limitations (see ``get_last_discovery_limitations``).
    """
    global _LAST_DISCOVERY_LIMITATIONS
    _LAST_DISCOVERY_LIMITATIONS = []

    script = (
        DISCOVER_GENERIC_JS.replace("%ATTR%", json.dumps(STAMP_ATTR))
        .replace("%SEL%", json.dumps(css_selector))
        .replace("%PREFIX%", json.dumps(prefix))
        .replace("%MAX%", str(max(0, int(max_items))))
        .replace("%VISIBLE_ONLY%", "true" if require_visible else "false")
    )
    raw = await tab.evaluate(script)
    controls: List[Dict[str, Any]] = []
    if isinstance(raw, str):
        data = json.loads(raw)
        if isinstance(data, list):
            controls = [x for x in data if isinstance(x, dict)]

    if not include_frames:
        return controls

    try:
        from core.interaction.cdp.frame_manager import normalize_frame_tree

        frames = await collect_frame_tree(tab)
        tree = normalize_frame_tree(frames)
        _LAST_DISCOVERY_LIMITATIONS = list(tree.get("limitations") or [])
        remaining = 0
        if max_items > 0:
            remaining = max(0, int(max_items) - len(controls))
            if remaining <= 0:
                return controls
        for frame in tree.get("accessible_frames") or []:
            frame_id = str(frame.get("frame_id") or "")
            try:
                idx = int(frame_id.split("-")[-1])
            except ValueError:
                continue
            frame_cap = remaining if max_items > 0 else 0
            extra = await _discover_in_accessible_iframe(
                tab,
                frame_index=idx,
                css_selector=css_selector,
                prefix=prefix,
                max_items=frame_cap,
                require_visible=require_visible,
                frame_meta=frame,
            )
            controls.extend(extra)
            if max_items > 0:
                remaining = max(0, int(max_items) - len(controls))
                if remaining <= 0:
                    break
    except Exception:
        # Frame discovery is best-effort; main-document controls still count.
        pass
    return controls


async def prepare_discovery_for_key(tab: Any, key: str) -> None:
    """Scroll / settle the page so scroll-revealed controls become discoverable."""
    key_norm = str(key or "").strip().lower()
    if key_norm not in {
        "click_to_top",
        "sticky_scroll",
        "side_drawer",
        "popup",
        "modal_interaction",
        "hero_banner",
        "click_whatsapp",
        "click_phone",
    }:
        return
    try:
        await tab.evaluate(
            """(() => {
              const h = Math.max(
                (document.body && document.body.scrollHeight) || 0,
                (document.documentElement && document.documentElement.scrollHeight) || 0
              );
              const target = Math.max(480, Math.floor(h * 0.55));
              window.scrollTo(0, target);
              // Reveal common floating / sticky widgets that sites keep hidden at top.
              document.querySelectorAll(
                ".back-to-top, .backToTop, .scroll-to-top, .scroll-top, [class*='back-to-top'], " +
                "[class*='scroll-top'], [class*='whatsapp'], [class*='floating'], " +
                "[class*='sticky'], [class*='fab'], [class*='chat-widget']"
              ).forEach((el) => {
                el.classList.add("show", "visible", "is-active", "active", "open");
                try {
                  el.style.opacity = "1";
                  el.style.visibility = "visible";
                  el.style.pointerEvents = "auto";
                  if (el.style.display === "none") el.style.display = "flex";
                } catch (e) {}
              });
            })()"""
        )
    except Exception:
        pass
    await asyncio.sleep(0.45)


async def warm_page_for_catalog(tab: Any) -> None:
    """One pass to load lazy sections / sticky bars before catalog discovery."""
    try:
        await bounded_scroll(tab, steps=5)
    except Exception:
        pass
    try:
        await tab.evaluate(
            "window.scrollTo(0, Math.min(600, Math.floor(((document.body&&document.body.scrollHeight)||600) * 0.35)))"
        )
    except Exception:
        pass
    await asyncio.sleep(0.35)


async def discover_buttons(tab: Any) -> List[Dict[str, Any]]:
    return await discover_by_selector(
        tab,
        css_selector=(
            "button:not([disabled]), input[type='button']:not([disabled]), "
            "input[type='submit']:not([disabled]), a[role='button'], [role='button'], "
            "a.btn, a.button, a.btn-primary, .btn:not(div):not(section), "
            ".team-card, [data-leader-id]"
        ),
        prefix="btn",
        max_items=0,
    )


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


async def restore_url_if_needed(tab: Any, url: str) -> None:
    current = await tab.evaluate("location.href")
    if isinstance(current, str) and current.rstrip("/") != url.rstrip("/"):
        await tab.get(url)
        await asyncio.sleep(0.8)
