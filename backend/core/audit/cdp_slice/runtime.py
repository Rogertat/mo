"""Low-level nodriver/CDP helpers for the audit interaction slice."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional

from core.audit.cdp_slice.beacon import classify_platform
from core.audit.cdp_slice.stay_on_page import restore_timeout_s
from core.audit.cdp_slice.waits import bounded
from core.audit.sendbeacon_hook import FETCH_HOOK, SENDBEACON_HOOK
from core.constants.discovery import SITE_CTA_BUTTON_SELECTOR


PLACEHOLDER_SELECTOR = "%SELECTOR%"

logger = logging.getLogger(__name__)

STAMP_ATTR = "data-cdp-audit-btn"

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
    "#cmp-accept",
    "button#cmp-accept",
    "button[data-consent=accept]",
    "button#accept-cookies",
    ".cookie-accept",
    "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll",
    "#truste-consent-button",
    "button.uc-accept-button",
    "#didomi-notice-agree-button",
    # CMS / WordPress plugin banners
    "#cky-btn-accept",
    ".cky-btn-accept",
    "#cookie_action_close_header",
    "#cn-accept-cookie",
    ".cn-accept-cookie",
    "a.cli-plugin-main-button",
    ".cli-plugin-main-button",
    ".cmplz-accept",
    "button.cmplz-accept",
    "#BorlabsCookieBox button[data-cookie-accept]",
    "button.fc-cta-consent",
]

# Probe script: top document + same-origin iframes.
_DETECT_CMP_JS = r"""
(() => {
  const ACCEPT_SELECTORS = %ACCEPT_SELECTORS%;
  const VENDORS = [
    { name: "OneTrust", globals: ["OneTrust"], banners: ["#onetrust-banner-sdk", "#onetrust-consent-sdk"] },
    { name: "Cookiebot", globals: ["Cookiebot"], banners: ["#CybotCookiebotDialog"] },
    { name: "TrustArc", globals: ["truste", "TrustArc"], banners: ["#truste-consent-track", ".truste_box_overlay"] },
    { name: "Didomi", globals: ["Didomi"], banners: ["#didomi-host", "#didomi-notice"] },
    { name: "Usercentrics", globals: ["UC_UI", "usercentrics"], banners: ["#usercentrics-root", "[data-testid='uc-accept-all-button']"] },
    { name: "CookieYes", globals: ["cookieyes", "cli_cookiebar_settings"], banners: ["#cky-consent", ".cky-consent-container", "#cookie-law-info-bar"] },
    { name: "Complianz", globals: ["complianz", "cmplz_accepted"], banners: ["#cmplz-cookiebanner-container", ".cmplz-cookiebanner"] },
    { name: "CookieNotice", globals: ["cnArgs"], banners: ["#cookie-notice", ".cookie-notice-container"] }
  ];

  function findAccept(doc) {
    for (const sel of ACCEPT_SELECTORS) {
      try {
        const el = doc.querySelector(sel);
        if (el) return sel;
      } catch (e) {}
    }
    return "";
  }

  function probeDoc(doc, frame) {
    if (!doc) return null;
    let vendor = "";
    let banner = false;
    for (const v of VENDORS) {
      let globalHit = false;
      try {
        const win = doc.defaultView || window;
        for (const g of v.globals) {
          if (win && win[g]) { globalHit = true; break; }
        }
      } catch (e) {}
      let bannerHit = false;
      for (const sel of v.banners) {
        try {
          if (doc.querySelector(sel)) { bannerHit = true; break; }
        } catch (e) {}
      }
      if (globalHit || bannerHit) {
        vendor = v.name;
        banner = banner || bannerHit || globalHit;
        break;
      }
    }
    const acceptSelector = findAccept(doc);
    const genericBanner = !!(
      doc.querySelector("#cmp-banner") ||
      doc.querySelector("#cky-consent") ||
      doc.querySelector(".cky-consent-container") ||
      doc.querySelector("#cookie-law-info-bar") ||
      doc.querySelector("#cookie-notice") ||
      doc.querySelector("#cmplz-cookiebanner-container") ||
      doc.querySelector("[aria-label='Cookie consent']") ||
      doc.querySelector("[aria-label='Iframe cookie consent']")
    );
    if (!vendor && (acceptSelector || genericBanner)) {
      vendor = "generic";
      banner = true;
    }
    if (!vendor && !acceptSelector && !banner) return null;
    return {
      cmp_detected: true,
      vendor: vendor || "generic",
      consent_interactable: !!acceptSelector,
      accept_selector: acceptSelector || "",
      frame: frame,
      banner_visible: !!(banner || acceptSelector)
    };
  }

  const topHit = probeDoc(document, "top");
  if (topHit && topHit.consent_interactable) return JSON.stringify(topHit);

  const frames = Array.from(document.querySelectorAll("iframe"));
  for (let i = 0; i < frames.length; i++) {
    try {
      const doc = frames[i].contentDocument;
      if (!doc) continue;
      const hit = probeDoc(doc, "iframe:" + i);
      if (hit) {
        if (topHit && !hit.consent_interactable) continue;
        return JSON.stringify(hit);
      }
    } catch (e) {
      // cross-origin iframe — not interactable from here
    }
  }

  if (topHit) return JSON.stringify(topHit);

  // Cross-origin CMP hint via known globals only on top window
  for (const v of VENDORS) {
    for (const g of v.globals) {
      try {
        if (window[g]) {
          return JSON.stringify({
            cmp_detected: true,
            vendor: v.name,
            consent_interactable: false,
            accept_selector: "",
            frame: "top",
            banner_visible: true,
            blocked_reason: "cross_origin_or_opaque"
          });
        }
      } catch (e) {}
    }
  }
  return JSON.stringify({
    cmp_detected: false,
    vendor: "",
    consent_interactable: false,
    accept_selector: "",
    frame: "top",
    banner_visible: false
  });
})()
"""

_CLICK_ACCEPT_JS = r"""
((selector) => {
  const tryClick = (doc) => {
    if (!doc || !selector) return false;
    const el = doc.querySelector(selector);
    if (!el) return false;
    try {
      el.scrollIntoView({ block: "center", inline: "nearest" });
      el.click();
      return true;
    } catch (e) {
      return false;
    }
  };
  if (tryClick(document)) return "top";
  const frames = Array.from(document.querySelectorAll("iframe"));
  for (let i = 0; i < frames.length; i++) {
    try {
      if (tryClick(frames[i].contentDocument)) return "iframe:" + i;
    } catch (e) {}
  }
  return "";
})(%SELECTOR%)
"""

_BANNER_GONE_JS = r"""
((selector) => {
  const visible = (el) => {
    if (!el) return false;
    if (el.hidden) return false;
    const st = window.getComputedStyle(el);
    if (st && (st.display === "none" || st.visibility === "hidden")) return false;
    return true;
  };
  const check = (doc) => {
    if (!doc) return false;
    if (selector) {
      const el = doc.querySelector(selector);
      if (el && visible(el)) return true;
    }
    const banner = doc.querySelector(
      "#cmp-banner, #onetrust-banner-sdk, #CybotCookiebotDialog, #cky-consent, .cky-consent-container, #cookie-law-info-bar, #cmplz-cookiebanner-container, #cookie-notice"
    );
    return !!(banner && visible(banner));
  };
  if (check(document)) return true;
  for (const f of Array.from(document.querySelectorAll("iframe"))) {
    try {
      if (check(f.contentDocument)) return true;
    } catch (e) {}
  }
  return false;
})(%SELECTOR%)
"""

HISTORY_HOOK = r"""
(() => {
  if (window.__cdpAuditHistoryPatched) return true;
  window.__cdpAuditHistoryPatched = true;
  window.__cdpAuditRouteChanges = window.__cdpAuditRouteChanges || [];
  function record(type) {
    try {
      window.__cdpAuditRouteChanges.push({
        type: String(type || ""),
        path: String((location && (location.pathname + (location.search || ""))) || ""),
        href: String((location && location.href) || ""),
        t: Date.now()
      });
    } catch (e) {}
  }
  try {
    var _push = history.pushState.bind(history);
    history.pushState = function() {
      var ret = _push.apply(history, arguments);
      record("pushState");
      return ret;
    };
  } catch (e) {}
  try {
    var _replace = history.replaceState.bind(history);
    history.replaceState = function() {
      var ret = _replace.apply(history, arguments);
      record("replaceState");
      return ret;
    };
  } catch (e) {}
  try {
    window.addEventListener("popstate", function() { record("popstate"); });
  } catch (e) {}
  return true;
})();
"""

_READINESS_PROBE_JS = r"""
(() => {
  return JSON.stringify({
    readyState: String(document.readyState || ""),
    satellite: !!(window._satellite),
    dataLayer: Array.isArray(window.dataLayer),
    alloy: (typeof window.alloy === "function") || !!window.alloy
  });
})()
"""


def empty_consent_result() -> Dict[str, Any]:
    return {
        "cmp_detected": False,
        "accepted": False,
        "vendor": "",
        "consent_interactable": False,
        "accept_selector": "",
        "frame": "top",
        "recollected": False,
        "reloaded": False,
    }


async def detect_cmp(tab: Any) -> Dict[str, Any]:
    """Probe known CMP globals/containers in top document and same-origin iframes."""
    script = _DETECT_CMP_JS.replace(
        "%ACCEPT_SELECTORS%",
        json.dumps(CONSENT_SELECTORS),
    )
    try:
        raw = await tab.evaluate(script)
    except Exception:
        return empty_consent_result()
    if isinstance(raw, dict):
        data = raw
    else:
        try:
            data = json.loads(str(raw or "{}"))
        except json.JSONDecodeError:
            return empty_consent_result()
    if not isinstance(data, dict):
        return empty_consent_result()
    result = empty_consent_result()
    result.update(
        {
            "cmp_detected": bool(data.get("cmp_detected")),
            "vendor": str(data.get("vendor") or ""),
            "consent_interactable": bool(data.get("consent_interactable")),
            "accept_selector": str(data.get("accept_selector") or ""),
            "frame": str(data.get("frame") or "top"),
            "banner_visible": bool(data.get("banner_visible")),
        }
    )
    if data.get("blocked_reason"):
        result["blocked_reason"] = str(data.get("blocked_reason"))
    return result


async def apply_consent(
    tab: Any,
    *,
    skip_accept: bool = False,
    dismiss_timeout_s: Optional[float] = None,
) -> Dict[str, Any]:
    """Detect CMP and click accept when interactable. Returns structured consent state."""
    if dismiss_timeout_s is None:
        try:
            from env_defaults import env_audit_consent_dismiss_timeout_s

            dismiss_timeout_s = float(env_audit_consent_dismiss_timeout_s())
        except Exception:
            dismiss_timeout_s = 3.0
    info = await detect_cmp(tab)
    result = empty_consent_result()
    result.update(
        {
            "cmp_detected": bool(info.get("cmp_detected")),
            "vendor": str(info.get("vendor") or ""),
            "consent_interactable": bool(info.get("consent_interactable")),
            "accept_selector": str(info.get("accept_selector") or ""),
            "frame": str(info.get("frame") or "top"),
        }
    )
    if skip_accept or not result["cmp_detected"]:
        return result
    if not result["consent_interactable"] or not result["accept_selector"]:
        result["accepted"] = False
        result["blocked_reason"] = str(
            info.get("blocked_reason") or "consent_not_interactable"
        )
        return result

    selector = result["accept_selector"]
    click_js = _CLICK_ACCEPT_JS.replace(PLACEHOLDER_SELECTOR, json.dumps(selector))
    try:
        clicked = await tab.evaluate(click_js)
    except Exception:
        clicked = ""
    if not clicked:
        # Fallback: try each known selector from top/iframes.
        for sel in CONSENT_SELECTORS:
            click_js = _CLICK_ACCEPT_JS.replace(PLACEHOLDER_SELECTOR, json.dumps(sel))
            try:
                clicked = await tab.evaluate(click_js)
            except Exception:
                clicked = ""
            if clicked:
                selector = sel
                result["accept_selector"] = sel
                break

    if not clicked:
        result["accepted"] = False
        result["blocked_reason"] = "accept_click_failed"
        return result

    result["accepted"] = True
    result["accepted_frame"] = str(clicked)
    # Bounded wait for banner dismissal (≤ dismiss_timeout_s).
    deadline = time.time() + max(0.2, float(dismiss_timeout_s))
    gone_js = _BANNER_GONE_JS.replace(PLACEHOLDER_SELECTOR, json.dumps(selector))
    while time.time() < deadline:
        try:
            still_visible = await tab.evaluate(gone_js)
        except Exception:
            break
        if not still_visible:
            break
        await asyncio.sleep(0.1)
    return result


async def wait_for_page_readiness(
    tab: Any,
    *,
    max_s: Optional[float] = None,
    fallback_sleep_s: float = 1.5,
) -> Dict[str, Any]:
    """Bounded readiness: readyState complete AND (platform lib OR elapsed quiet)."""
    if max_s is None:
        try:
            from env_defaults import env_audit_page_readiness_max_s

            max_s = float(env_audit_page_readiness_max_s())
        except Exception:
            max_s = 5.0
    started = time.time()
    deadline = started + max(0.5, float(max_s))
    last_probe: Dict[str, Any] = {}
    try:
        while time.time() < deadline:
            raw = await tab.evaluate(_READINESS_PROBE_JS)
            if isinstance(raw, dict):
                probe = raw
            else:
                try:
                    probe = json.loads(str(raw or "{}"))
                except json.JSONDecodeError:
                    probe = {}
            last_probe = probe if isinstance(probe, dict) else {}
            ready = str(last_probe.get("readyState") or "").lower() == "complete"
            has_lib = bool(
                last_probe.get("satellite")
                or last_probe.get("dataLayer")
                or last_probe.get("alloy")
            )
            elapsed = time.time() - started
            # Network-quiet stand-in: after 0.5s with complete document, accept;
            # or platform library present.
            if ready and (has_lib or elapsed >= 0.5):
                return {
                    "ready": True,
                    "elapsed_s": elapsed,
                    "fallback": False,
                    **last_probe,
                }
            await asyncio.sleep(0.1)
        return {
            "ready": bool(str(last_probe.get("readyState") or "").lower() == "complete"),
            "elapsed_s": time.time() - started,
            "fallback": False,
            **last_probe,
        }
    except Exception:
        await asyncio.sleep(max(0.0, float(fallback_sleep_s)))
        return {
            "ready": False,
            "elapsed_s": time.time() - started,
            "fallback": True,
            **last_probe,
        }


def _tracking_collector_hooks() -> List[str]:
    """Data-layer push wrap + optional alloy call-site wrap (Tracking Collector Phase 1)."""
    scripts: List[str] = []
    try:
        from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT

        scripts.append(AUDIT_DATA_LAYER_HOOK_SCRIPT)
    except Exception:
        pass
    try:
        from env_defaults import env_audit_alloy_hook_enabled

        if env_audit_alloy_hook_enabled():
            from core.audit.alloy_hook import ALLOY_HOOK_SCRIPT

            scripts.append(ALLOY_HOOK_SCRIPT)
    except Exception:
        pass
    return scripts


def _event_collector_hooks() -> List[str]:
    """Passive DOM Event Collector (Phase 2)."""
    scripts: List[str] = []
    try:
        from env_defaults import env_audit_event_collector_enabled

        if not env_audit_event_collector_enabled():
            return scripts
        from core.audit.event_hook import EVENT_COLLECTOR_HOOK_SCRIPT

        scripts.append(EVENT_COLLECTOR_HOOK_SCRIPT)
    except Exception:
        pass
    return scripts


async def install_hooks(tab: Any) -> None:
    from nodriver import cdp

    tracking_hooks = _tracking_collector_hooks()
    event_hooks = _event_collector_hooks()
    bundle = "\n".join(
        [SENDBEACON_HOOK, FETCH_HOOK, HISTORY_HOOK, *tracking_hooks, *event_hooks]
    )
    await tab.send(
        cdp.page.add_script_to_evaluate_on_new_document(source=bundle)
    )
    await tab.evaluate(SENDBEACON_HOOK)
    await tab.evaluate(FETCH_HOOK)
    await tab.evaluate(HISTORY_HOOK)
    for script in [*tracking_hooks, *event_hooks]:
        try:
            await tab.evaluate(script)
        except Exception:
            continue
    logger.info(
        "CDP collector hooks installed tracking=%s event=%s "
        "(sendBeacon/fetch/history + Tracking/Event collectors)",
        len(tracking_hooks),
        len(event_hooks),
    )


async def drain_tracking_capture(
    tab: Any,
    mark: Any = None,
) -> Dict[str, Any]:
    """Drain Tracking Collector deltas since ``mark`` into an evidence-safe dict."""
    from core.audit.collectors.tracking_collector import (
        TrackingCollector,
        TrackingWindowMark,
    )

    cursor = mark if isinstance(mark, TrackingWindowMark) else TrackingWindowMark.from_mapping(mark)
    capture = await TrackingCollector.drain_cdp(tab, cursor)
    evidence = capture.to_evidence_dict()
    logger.debug(
        "CDP Tracking Collector drain pushes=%s satellite=%s alloy=%s",
        evidence.get("push_count"),
        evidence.get("satellite_track_count"),
        evidence.get("alloy_call_count"),
    )
    return evidence


async def drain_event_capture(
    tab: Any,
    mark: Any = None,
    *,
    filter_key: str = "",
    category: str = "",
    target_audit_uid: str = "",
    action_succeeded: Optional[bool] = None,
) -> Dict[str, Any]:
    """Drain Event Collector deltas since ``mark`` into an evidence-safe dict."""
    from core.audit.collectors.event_collector import (
        EventCollector,
        EventWindowMark,
    )

    cursor = mark if isinstance(mark, EventWindowMark) else EventWindowMark.from_mapping(mark)
    capture = await EventCollector.drain_cdp(
        tab,
        cursor,
        filter_key=filter_key,
        category=category,
        target_audit_uid=target_audit_uid,
        action_succeeded=action_succeeded,
    )
    evidence = capture.to_evidence_dict()
    logger.debug(
        "CDP Event Collector drain key=%s events=%s matched=%s miss=%s",
        filter_key or "-",
        evidence.get("event_count"),
        evidence.get("matched_expected"),
        evidence.get("miss_reason") or "-",
    )
    return evidence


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


async def drain_route_changes(tab: Any) -> List[Dict[str, Any]]:
    """Drain SPA history transitions recorded by HISTORY_HOOK."""
    try:
        raw = await tab.evaluate(
            "JSON.stringify(window.__cdpAuditRouteChanges || [])"
        )
    except Exception:
        return []
    if isinstance(raw, list):
        items = raw
    else:
        try:
            items = json.loads(str(raw or "[]"))
        except json.JSONDecodeError:
            return []
    if not isinstance(items, list):
        return []
    out: List[Dict[str, Any]] = []
    for item in items:
        if isinstance(item, dict):
            out.append(
                {
                    "type": str(item.get("type") or ""),
                    "path": str(item.get("path") or ""),
                    "href": str(item.get("href") or ""),
                    "t": item.get("t"),
                }
            )
    try:
        await tab.evaluate("window.__cdpAuditRouteChanges = []; true;")
    except Exception:
        pass
    return out


async def wait_for_platform_beacon(
    bucket: List[Dict[str, Any]],
    platform_id: str,
    timeout_s: float,
    *,
    since: int = 0,
) -> bool:
    """Wait for any platform beacon (page-load / unconstrained collection)."""
    deadline = time.time() + max(0.2, timeout_s)
    while time.time() < deadline:
        for item in bucket[since:]:
            if item.get("platform") == platform_id and not item.get("is_duplicate"):
                return True
        await asyncio.sleep(0.05)
    return False


def _beacon_matches_kind(
    platform_id: str,
    item: Dict[str, Any],
    kind: str,
) -> bool:
    from core.audit.cdp_slice.beacon import (
        is_click_beacon,
        is_page_view_beacon,
        is_scroll_beacon,
    )

    if item.get("platform") != platform_id:
        return False
    if item.get("is_duplicate"):
        return False
    if kind in ("", "any"):
        return True
    url = str(item.get("url") or "")
    body = str(item.get("body") or "")
    if kind == "click":
        return is_click_beacon(platform_id, url, body)
    if kind == "page_view":
        return is_page_view_beacon(platform_id, url, body)
    if kind == "scroll":
        return is_scroll_beacon(platform_id, url, body)
    return True


async def wait_for_expected_beacon(
    bucket: List[Dict[str, Any]],
    platform_id: str,
    timeout_s: float,
    *,
    kind: str = "any",
    since: int = 0,
    grace_after_match_s: float = 0.75,
    miss_timeout_s: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """Wait for a platform beacon of the expected kind, then grace-collect companions.

    Returns the first matching beacon, or None when only wrong-kind / no traffic
    arrived before timeout. Callers should record observed other kinds in evidence.

    When ``miss_timeout_s`` is set and *no* platform traffic appears by that
    deadline, exit early (dead interaction probes). If any platform beacon
    arrives (even wrong kind), keep waiting until ``timeout_s``.
    """
    if miss_timeout_s is None:
        try:
            from env_defaults import env_audit_cdp_beacon_miss_seconds

            miss_timeout_s = float(env_audit_cdp_beacon_miss_seconds())
        except Exception:
            miss_timeout_s = 0.0
    try:
        from core.audit.cdp_slice.fast_probes import effective_miss_s

        miss_timeout_s = effective_miss_s(float(miss_timeout_s or 0.0))
    except Exception:
        pass
    full_timeout = max(0.2, float(timeout_s))
    deadline = time.time() + full_timeout
    miss_deadline: Optional[float] = None
    if miss_timeout_s and float(miss_timeout_s) > 0:
        miss_deadline = time.time() + min(float(miss_timeout_s), full_timeout)
    matched: Optional[Dict[str, Any]] = None
    while time.time() < deadline:
        saw_platform = False
        for item in bucket[since:]:
            if item.get("platform") == platform_id and not item.get("is_duplicate"):
                saw_platform = True
            if _beacon_matches_kind(platform_id, item, kind):
                matched = item
                break
        if matched is not None:
            break
        if (
            miss_deadline is not None
            and time.time() >= miss_deadline
            and not saw_platform
        ):
            return None
        await asyncio.sleep(0.05)

    if matched is None:
        return None

    grace = max(0.0, float(grace_after_match_s))
    if grace > 0:
        grace_deadline = time.time() + grace
        while time.time() < grace_deadline:
            await asyncio.sleep(0.05)
    return matched


async def click_selector(
    tab: Any, selector: str, *, prevent_navigation: bool = False
) -> bool:
    script = f"""
    (() => {{
      let nodes = [];
      try {{ nodes = Array.from(document.querySelectorAll({json.dumps(selector)})); }}
      catch (e) {{ return false; }}
      const visible = nodes.find((el) => {{
        const r = el.getBoundingClientRect();
        const st = window.getComputedStyle(el);
        return r.width > 0 && r.height > 0 && st.display !== 'none' && st.visibility !== 'hidden';
      }});
      const el = visible || nodes[0];
      if (!el) return false;
      el.scrollIntoView({{block: 'center', inline: 'nearest'}});
      if ({json.dumps(bool(prevent_navigation))} && el.tagName === 'A') {{
        el.addEventListener('click', (evt) => {{ evt.preventDefault(); }}, {{ capture: true, once: true }});
      }}
      el.click();
      return true;
    }})()
    """
    return bool(await tab.evaluate(script))


async def hover_selector(tab: Any, selector: str, *, prefer_label: str = "") -> bool:
    """Hover with CDP ``Input.dispatchMouseEvent`` so Launch Core Hover sees isTrusted.

    Synthetic ``dispatchEvent(MouseEvent)`` sets ``isTrusted=false`` and does **not**
    fire Adobe Launch ``core::events::hover`` (delay>=1). Real mouseMoved events plus a
    short dwell match the Core Hover delay (heal rules use delay=100ms).

    When ``prefer_label`` is set (e.g. ``Products``), pick the matching visible node
    instead of the first ``[aria-haspopup]`` on the page — otherwise dropdown proof
    often misses the healed control and reports ``network_beacon: False``.
    """
    from nodriver import cdp

    label_js = json.dumps(str(prefer_label or "").strip())
    script = f"""
    (() => {{
      const needle = {label_js};
      const norm = (t) => String(t || '').replace(/\\s+/g, ' ').trim().toLowerCase();
      const want = norm(needle);
      const isVisible = (el) => {{
        const r = el.getBoundingClientRect();
        const st = window.getComputedStyle(el);
        return r.width > 0 && r.height > 0 && st.display !== 'none' && st.visibility !== 'hidden';
      }};
      const stamped = document.querySelector('[data-xdr-heal-hover-target="1"]');
      let nodes = [];
      try {{ nodes = Array.from(document.querySelectorAll({json.dumps(selector)})); }}
      catch (e) {{ return null; }}
      let el = null;
      if (stamped && isVisible(stamped)) {{
        el = stamped;
      }} else if (want) {{
        el = nodes.find((node) => {{
          if (!isVisible(node)) return false;
          const blob = norm(
            (node.getAttribute('aria-label') || '') + ' ' +
            (node.getAttribute('title') || '') + ' ' +
            (node.textContent || '')
          );
          return blob.includes(want);
        }}) || null;
      }}
      if (!el) {{
        el = nodes.find(isVisible) || nodes[0] || null;
      }}
      if (!el) return null;
      el.scrollIntoView({{block: 'center', inline: 'nearest'}});
      const r = el.getBoundingClientRect();
      return JSON.stringify({{
        x: r.left + (r.width / 2),
        y: r.top + (r.height / 2)
      }});
    }})()
    """
    raw = await tab.evaluate(script)
    if isinstance(raw, str):
        try:
            coords = json.loads(raw)
        except json.JSONDecodeError:
            coords = None
    elif isinstance(raw, dict):
        coords = raw
    else:
        coords = None
    if not isinstance(coords, dict):
        return False
    try:
        x = float(coords.get("x"))
        y = float(coords.get("y"))
    except (TypeError, ValueError):
        return False

    async def _move(px: float, py: float) -> None:
        await tab.send(
            cdp.input_.dispatch_mouse_event(
                type_="mouseMoved",
                x=float(px),
                y=float(py),
            )
        )

    # Approach from outside the target so mouseenter/mouseover actually transition.
    await _move(max(0.0, x - 48.0), max(0.0, y - 48.0))
    await asyncio.sleep(0.05)
    await _move(x, y)
    # Core Hover delay is 100ms on Launch heal rules; dwell past that + small wiggle.
    await asyncio.sleep(0.25)
    await _move(x + 2.0, y + 1.0)
    await asyncio.sleep(0.15)
    return True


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
            f"{SITE_CTA_BUTTON_SELECTOR}, "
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
        await bounded(
            tab.get(url),
            restore_timeout_s(),
            label="restore_url",
            on_timeout="none",
        )
        await asyncio.sleep(0.8)
