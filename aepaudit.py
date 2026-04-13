import argparse
import asyncio
import json
import logging
import os
import re
import sys
import time
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from playwright.async_api import BrowserContext, async_playwright, Page


REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.aep_websdk_audit_engine import _request_post_body_str

logger = logging.getLogger(__name__)

# Native controls and button-like links only; plain <a href> (e.g. hashtags, body copy) is excluded.
_CTA_LOCATOR_SELECTOR = (
    "button, "
    "input[type='button'], input[type='submit'], "
    "[role='button'], "
    "a.button, a.btn, a[href]"
)


def _ensure_http(url: str) -> str:
    url = (url or "").strip()
    if not url:
        raise ValueError("URL is required")
    if not url.startswith(("http://", "https://")):
        return "https://" + url
    return url


def _safe_json_loads(maybe_json: Optional[str]) -> Optional[Dict[str, Any]]:
    if not maybe_json:
        return None
    try:
        val = json.loads(maybe_json) if isinstance(maybe_json, str) else maybe_json
    except json.JSONDecodeError:
        return None
    return val if isinstance(val, dict) else None


def _iter_events(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    events = payload.get("events")
    if isinstance(events, list):
        return [e for e in events if isinstance(e, dict)]
    return []


def _extract_xdm_event_type(payload: Dict[str, Any]) -> Optional[str]:
    # Typical AEP Edge payload: { "events": [ { "xdm": { "eventType": ... } } ] }
    for ev in _iter_events(payload):
        xdm = ev.get("xdm")
        if isinstance(xdm, dict) and xdm.get("eventType"):
            return str(xdm["eventType"])
    xdm = payload.get("xdm")
    if isinstance(xdm, dict) and xdm.get("eventType"):
        return str(xdm["eventType"])
    if payload.get("eventType"):
        return str(payload["eventType"])
    return None


def _extract_web_interaction(payload: Dict[str, Any]) -> Tuple[Optional[str], Optional[str], Optional[int]]:
    # Returns (name, url, linkClicks.value)
    for ev in _iter_events(payload):
        xdm = ev.get("xdm")
        if not isinstance(xdm, dict):
            continue
        web = xdm.get("web")
        if not isinstance(web, dict):
            continue
        wi = web.get("webInteraction")
        if not isinstance(wi, dict):
            continue
        name = wi.get("name") or wi.get("linkName")
        url_val = wi.get("URL") or wi.get("linkUrl")
        lc = wi.get("linkClicks")
        lc_value = None
        if isinstance(lc, dict) and isinstance(lc.get("value"), (int, float)):
            lc_value = int(lc["value"])
        return (str(name) if name else None, str(url_val) if url_val else None, lc_value)
    return None, None, None


def _extract_page_url(payload: Dict[str, Any]) -> Optional[str]:
    for ev in _iter_events(payload):
        xdm = ev.get("xdm")
        if not isinstance(xdm, dict):
            continue
        web = xdm.get("web")
        if not isinstance(web, dict):
            continue
        wpd = web.get("webPageDetails")
        if isinstance(wpd, dict) and wpd.get("URL"):
            return str(wpd["URL"])
    return None


def _parse_percent(value: Any) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        v = int(value)
        return v if 0 <= v <= 100 else None
    if isinstance(value, str):
        m = re.search(r"(\d{1,3})\s*%?\s*$", value.strip())
        if not m:
            return None
        v = int(m.group(1))
        return v if 0 <= v <= 100 else None
    return None


def _deep_find_first_key_value(root: Any, *, keys: Tuple[str, ...], max_nodes: int = 20000) -> Tuple[Optional[Any], Optional[str]]:
    """
    Deep-scan dict/list JSON for the first occurrence of any key in `keys`.
    Returns (value, path) where path is a readable JSON-ish pointer.
    Guarded by max_nodes to avoid pathological payloads.
    """
    seen = 0
    stack: List[Tuple[Any, str]] = [(root, "$")]

    while stack and seen < max_nodes:
        cur, path = stack.pop()
        seen += 1

        if isinstance(cur, dict):
            for k, v in cur.items():
                p = f"{path}.{k}"
                if k in keys:
                    return v, p
                if isinstance(v, (dict, list)):
                    stack.append((v, p))
        elif isinstance(cur, list):
            # Only scan reasonably sized lists; still bounded by max_nodes.
            for i, v in enumerate(cur):
                p = f"{path}[{i}]"
                if isinstance(v, (dict, list)):
                    stack.append((v, p))

    return None, None


def _deep_extract_scroll_percent(payload: Dict[str, Any]) -> Tuple[Optional[int], Optional[str]]:
    """
    Fallback: deep-scan the request JSON to find scroll percent keys even when the payload layout differs.

    Looks for common AA keys first (eVar171/prop71) and a few alternates observed alongside scroll tracking.
    Returns (percent, found_at_path).
    """
    # Prioritize the exact keys from your example.
    preferred_keys = ("eVar171", "prop71")
    v, p = _deep_find_first_key_value(payload, keys=preferred_keys)
    pct = _parse_percent(v)
    if pct is not None:
        return pct, p

    # Alternates sometimes used in the same scroll payload.
    alternate_keys = ("eVar27", "prop70", "eVar170")
    v, p = _deep_find_first_key_value(payload, keys=alternate_keys)
    pct = _parse_percent(v)
    if pct is not None:
        return pct, p

    return None, None


def _extract_scroll_percent(payload: Dict[str, Any]) -> Optional[int]:
    """
    Attempts to extract scroll percent from common Adobe Analytics dimensions embedded in AEP Edge payloads.

    Example observed in the wild:
      payload["_experience"]["analytics"]["customDimensions"]["eVars"]["eVar171"] == "75%"
      payload["_experience"]["analytics"]["customDimensions"]["props"]["prop71"] == "75%"
    """
    # Try the most common/expected top-level layout first.
    exp = payload.get("_experience")
    if isinstance(exp, dict):
        analytics = exp.get("analytics")
        if isinstance(analytics, dict):
            cd = analytics.get("customDimensions")
            if isinstance(cd, dict):
                evars = cd.get("eVars")
                if isinstance(evars, dict):
                    v = _parse_percent(evars.get("eVar171"))
                    if v is not None:
                        return v

                props = cd.get("props")
                if isinstance(props, dict):
                    v = _parse_percent(props.get("prop71"))
                    if v is not None:
                        return v

    # Fallback: deep-scan the payload for the keys anywhere (covers nested layouts like events[0].xdm._experience...).
    pct, _found_at = _deep_extract_scroll_percent(payload)
    return pct


def _bucket_scroll_percent(pct: Optional[int]) -> Optional[int]:
    """
    Buckets a scroll percent into 25/75/100 based on thresholds.
    Returns None when below 25% or unknown.
    """
    if pct is None:
        return None
    if pct >= 100:
        return 100
    if pct >= 75:
        return 75
    if pct >= 25:
        return 25
    return None


def _dig(d: Any, keys: List[str]) -> Any:
    cur = d
    for k in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def _expand_scroll_payload(payload: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Return a compact "expanded" snippet of fields relevant to scroll tracking.
    This is intentionally small to keep reports readable.
    """
    if not isinstance(payload, dict):
        return {}

    deep_pct, deep_path = _deep_extract_scroll_percent(payload)

    return {
        "xdm": {
            "eventType": _dig(payload, ["events", 0, "xdm", "eventType"]) if isinstance(payload.get("events"), list) else None,
            "webInteractionName": _dig(payload, ["events", 0, "xdm", "web", "webInteraction", "name"])
            if isinstance(payload.get("events"), list)
            else None,
            "webPageURL": _dig(payload, ["events", 0, "xdm", "web", "webPageDetails", "URL"]) if isinstance(payload.get("events"), list) else None,
        },
        "_experience": {
            "eVars": {
                "eVar169": _dig(payload, ["_experience", "analytics", "customDimensions", "eVars", "eVar169"]),
                "eVar170": _dig(payload, ["_experience", "analytics", "customDimensions", "eVars", "eVar170"]),
                "eVar171": _dig(payload, ["_experience", "analytics", "customDimensions", "eVars", "eVar171"]),
                "eVar27": _dig(payload, ["_experience", "analytics", "customDimensions", "eVars", "eVar27"]),
            },
            "props": {
                "prop69": _dig(payload, ["_experience", "analytics", "customDimensions", "props", "prop69"]),
                "prop70": _dig(payload, ["_experience", "analytics", "customDimensions", "props", "prop70"]),
                "prop71": _dig(payload, ["_experience", "analytics", "customDimensions", "props", "prop71"]),
            },
        },
        "deep_found": {
            "scroll_percent": deep_pct,
            "found_at": deep_path,
        },
    }


async def _scroll_to_percent(page: Page, pct: int) -> None:
    pct = max(0, min(100, int(pct)))
    await page.evaluate(
        """
        (pct) => {
          const doc = document.documentElement;
          const body = document.body;
          const scrollHeight = Math.max(
            doc ? doc.scrollHeight : 0,
            body ? body.scrollHeight : 0
          );
          const viewport = window.innerHeight || (doc ? doc.clientHeight : 0) || 0;
          const maxScrollY = Math.max(0, scrollHeight - viewport);
          const y = Math.round((maxScrollY * pct) / 100);
          window.scrollTo({ top: y, left: 0, behavior: "instant" });
        }
        """,
        pct,
    )


async def _run_scroll_audit(
    page: Page,
    captured: List["CapturedAepRequest"],
    *,
    milestones: List[int],
    after_each_wait_secs: float,
    settle_wait_secs: float,
) -> Dict[str, Any]:
    """
    Scrolls the page to the requested milestones and summarizes captured AEP calls that include scroll data.
    """
    milestones = [int(m) for m in milestones if isinstance(m, int) or str(m).isdigit()]
    milestones = [m for m in milestones if 0 <= m <= 100]
    milestones = sorted(set(milestones))

    # Allow page to settle (some sites attach scroll listeners late)
    if settle_wait_secs > 0:
        await asyncio.sleep(settle_wait_secs)

    observed_buckets: List[int] = []
    observed_percents: List[int] = []
    observed_event_names: List[str] = []
    calls_with_scroll = 0
    calls_with_scroll_like_name = 0
    scroll_events: List[Dict[str, Any]] = []

    for m in milestones:
        before_len = len(captured)
        t0 = time.time()

        await _scroll_to_percent(page, m)
        if after_each_wait_secs > 0:
            await asyncio.sleep(after_each_wait_secs)

        t1 = time.time()
        window_calls = [c for c in captured[before_len:] if t0 <= c.ts <= t1]
        for c in window_calls:
            link_name_l = (c.link_name or "").strip().lower()
            is_scroll_by_name = ("scroll" in link_name_l) if link_name_l else False
            is_scroll_by_value = c.scroll_percent is not None or c.scroll_bucket is not None
            if is_scroll_by_name:
                calls_with_scroll_like_name += 1
            if not (is_scroll_by_name or is_scroll_by_value):
                continue

            if is_scroll_by_value:
                calls_with_scroll += 1
            if isinstance(c.scroll_percent, int):
                observed_percents.append(c.scroll_percent)
            if isinstance(c.scroll_bucket, int):
                observed_buckets.append(c.scroll_bucket)
            if c.link_name:
                observed_event_names.append(c.link_name)

            # Keep at most a few examples to avoid huge reports.
            if len(scroll_events) < 10:
                scroll_events.append(
                    {
                        "milestone": m,
                        "ts": c.ts,
                        "request_url": c.request_url,
                        "event_type": c.event_type,
                        "link_name": c.link_name,
                        "scroll_percent": c.scroll_percent,
                        "scroll_bucket": c.scroll_bucket,
                        "expanded": _expand_scroll_payload(c.raw_payload),
                    }
                )

    return {
        "milestones_requested": milestones,
        "after_each_wait_secs": after_each_wait_secs,
        "settle_wait_secs": settle_wait_secs,
        "calls_with_scroll_data": calls_with_scroll,
        "calls_with_scroll_like_name": calls_with_scroll_like_name,
        "observed_scroll_percents": sorted(set(observed_percents)),
        "observed_scroll_buckets": sorted(set(observed_buckets)),
        "observed_link_names": sorted(set(observed_event_names)),
        "scroll_events": scroll_events,
        "has_25": 25 in set(observed_buckets) or 25 in set(observed_percents),
        "has_75": 75 in set(observed_buckets) or 75 in set(observed_percents),
        "has_100": 100 in set(observed_buckets) or 100 in set(observed_percents),
    }


_FORM_SNAPSHOT_JS = """
() => {
  const isVisible = (el) => {
    if (!el || el.nodeType !== 1) return false;
    const st = window.getComputedStyle(el);
    if (st.display === "none" || st.visibility === "hidden" || Number(st.opacity) === 0) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 2 && r.height < 2) return false;
    const vh = window.innerHeight || 0;
    const vw = window.innerWidth || 0;
    return r.bottom > 0 && r.right > 0 && r.top < vh && r.left < vw;
  };
  const skipTypes = new Set(["hidden", "button", "submit", "reset", "image"]);
  const forms = Array.from(document.querySelectorAll("form"));
  const out = [];
  forms.forEach((f, idx) => {
    const id = (f.id || "").trim();
    const nm = (f.getAttribute("name") || "").trim();
    const key = id ? "id:" + id : nm ? "name:" + nm : "index:" + String(idx);
    const br = f.getBoundingClientRect();
    const viewport_rect = {
      x: Math.round(br.x),
      y: Math.round(br.y),
      width: Math.round(br.width),
      height: Math.round(br.height),
      top: Math.round(br.top),
      left: Math.round(br.left),
      bottom: Math.round(br.bottom),
      right: Math.round(br.right),
    };
    let css_selector = null;
    if (id && window.CSS && typeof CSS.escape === "function") {
      css_selector = "form#" + CSS.escape(id);
    } else if (id) {
      css_selector = "form#" + id;
    }
    const controls = f.querySelectorAll("input, textarea, select");
    let visibleControl = false;
    const typeCounts = {};
    controls.forEach((c) => {
      const tag = (c.tagName || "").toLowerCase();
      let typ = tag === "input" ? String(c.getAttribute("type") || "text").toLowerCase() : tag;
      if (skipTypes.has(typ)) return;
      if (isVisible(c)) visibleControl = true;
      typeCounts[typ] = (typeCounts[typ] || 0) + 1;
    });
    const formBoxVisible = isVisible(f);
    const visibleNow = formBoxVisible || visibleControl;
    const action = String(f.getAttribute("action") || "").trim().slice(0, 200);
    const method = String(f.getAttribute("method") || "get").trim().toLowerCase();
    out.push({
      key,
      form_index: idx,
      id: id || null,
      name_attr: nm || null,
      action,
      method,
      visible_in_viewport: visibleNow,
      visible_form_box: formBoxVisible,
      field_type_counts: typeCounts,
      css_selector,
      playwright_form_nth: idx,
      viewport_rect,
    });
  });
  return out;
}
"""


async def _collect_visible_forms_at_viewport(page: Page) -> List[Dict[str, Any]]:
    """Run in-page snapshot of all forms and whether each intersects the viewport as visible."""
    try:
        raw = await page.evaluate(_FORM_SNAPSHOT_JS)
    except Exception as ex:
        logger.warning("aepaudit_forms_eval_failed error=%s", ex)
        raise RuntimeError("visible form snapshot failed") from ex
    if not isinstance(raw, list):
        raise RuntimeError("visible form snapshot returned non-list")
    return [x for x in raw if isinstance(x, dict)]


async def _discover_visible_forms(
    page: Page,
    *,
    milestones: List[int],
    pause_secs: float,
) -> Dict[str, Any]:
    # Re-scan at top and each scroll milestone so above/below-fold forms are not missed.
    ms = sorted({int(m) for m in milestones if isinstance(m, int) or str(m).isdigit()})
    ms = [m for m in ms if 0 <= m <= 100]
    scan_at = sorted({0}.union(ms))
    merged: Dict[str, Dict[str, Any]] = {}
    for m in scan_at:
        await _scroll_to_percent(page, m)
        if pause_secs > 0:
            await asyncio.sleep(pause_secs)
        scroll_y_raw = await page.evaluate("() => window.scrollY || window.pageYOffset || 0")
        try:
            scroll_y_int = int(float(scroll_y_raw))
        except (TypeError, ValueError):
            scroll_y_int = 0
        chunk = await _collect_visible_forms_at_viewport(page)
        for row in chunk:
            key = str(row.get("key") or "")
            if not key:
                continue
            vis = bool(row.get("visible_in_viewport"))
            if key not in merged:
                row = dict(row)
                row["seen_visible"] = vis
                row["visible_at_milestones"] = [m] if vis else []
                if vis:
                    fi = int(row.get("form_index", 0))
                    vr = row.get("viewport_rect") if isinstance(row.get("viewport_rect"), dict) else {}
                    top_v = int(vr.get("top", 0))
                    row["where"] = {
                        "css_selector": row.get("css_selector"),
                        "playwright": f'page.locator("form").nth({fi})',
                        "viewport_rect": row.get("viewport_rect"),
                        "scroll_y_px": scroll_y_int,
                        "milestone_percent": m,
                        "approx_element_document_y_px": scroll_y_int + top_v,
                    }
                merged[key] = row
            else:
                if vis:
                    merged[key]["seen_visible"] = True
                    prev = merged[key].get("visible_at_milestones")
                    if not isinstance(prev, list):
                        prev = []
                    merged[key]["visible_at_milestones"] = sorted(set(prev + [m]))
                    if not merged[key].get("where"):
                        fi = int(row.get("form_index", 0))
                        vr = row.get("viewport_rect") if isinstance(row.get("viewport_rect"), dict) else {}
                        top_v = int(vr.get("top", 0))
                        merged[key]["where"] = {
                            "css_selector": row.get("css_selector"),
                            "playwright": f'page.locator("form").nth({fi})',
                            "viewport_rect": row.get("viewport_rect"),
                            "scroll_y_px": scroll_y_int,
                            "milestone_percent": m,
                            "approx_element_document_y_px": scroll_y_int + top_v,
                        }
    visible = [v for v in merged.values() if v.get("seen_visible")]
    logger.info(
        "aepaudit_forms_scan milestones=%s distinct_forms=%s visible_any_milestone=%s",
        scan_at,
        len(merged),
        len(visible),
    )
    return {
        "milestones_scanned": scan_at,
        "pause_secs": pause_secs,
        "distinct_form_count": len(merged),
        "visible_form_count": len(visible),
        "forms": list(merged.values()),
    }


async def _screenshot_visible_forms_viewport(
    page: Page,
    forms: List[Dict[str, Any]],
    path: str,
    *,
    pause_secs: float,
) -> None:
    # Scroll to the earliest milestone where any visible form appears, outline forms, save viewport PNG.
    indices: List[int] = []
    first_m = 100
    for row in forms:
        if not row.get("seen_visible"):
            continue
        indices.append(int(row.get("form_index", 0)))
        ms = row.get("visible_at_milestones")
        if isinstance(ms, list) and ms:
            first_m = min(first_m, min(int(x) for x in ms if isinstance(x, int)))
    if not indices:
        logger.info("aepaudit_forms_screenshot skipped reason=no_visible_forms")
        return
    out = os.path.abspath(path)
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    await _scroll_to_percent(page, first_m)
    if pause_secs > 0:
        await asyncio.sleep(pause_secs)
    await page.evaluate(
        """
        (idxs) => {
          const forms = document.querySelectorAll("form");
          idxs.forEach((i) => {
            const f = forms[i];
            if (!f) return;
            f.style.outline = "4px solid crimson";
            f.style.outlineOffset = "2px";
          });
        }
        """,
        indices,
    )
    await page.screenshot(path=out, full_page=False)
    await page.evaluate(
        """
        (idxs) => {
          const forms = document.querySelectorAll("form");
          idxs.forEach((i) => {
            const f = forms[i];
            if (!f) return;
            f.style.outline = "";
            f.style.outlineOffset = "";
          });
        }
        """,
        indices,
    )
    logger.info(
        "aepaudit_forms_screenshot path=%s scroll_milestone_pct=%s form_indices=%s",
        out,
        first_m,
        indices,
    )


@dataclass
class CapturedAepRequest:
    ts: float
    request_url: str
    method: str
    event_type: Optional[str]
    page_url: Optional[str]
    link_name: Optional[str]
    link_url: Optional[str]
    link_clicks_value: Optional[int]
    scroll_percent: Optional[int]
    scroll_bucket: Optional[int]
    raw_payload: Optional[Dict[str, Any]]


@dataclass
class CtaAuditResult:
    index: int
    cta_label: str
    cta_selector_hint: str
    clicked: bool
    aep_calls: int
    matched_event_type: bool
    matched_interact_call: bool
    matched_link_clicks_value_1: bool
    evidence: Dict[str, Any]
    errors: List[str]


async def _import_cta_helpers():
    """
    Reuse battle-tested helper logic already present in backend codebase.
    """
    from services.cta_tracking_engine import (  # type: ignore
        handle_cookie_consent,
        filter_clickable_elements,
        filter_menu_elements,
        get_comprehensive_button_info,
    )

    return handle_cookie_consent, filter_clickable_elements, filter_menu_elements, get_comprehensive_button_info


async def _filter_out_hashtag_style_links(elements: List[Any]) -> List[Any]:
    """Remove anchor links that are hashtag labels or social tag URLs, not real button CTAs."""
    kept: List[Any] = []
    for el in elements:
        try:
            drop = await el.evaluate(
                """
                el => {
                  const tag = (el.tagName || '').toLowerCase();
                  if (tag !== 'a') return false;
                  const t = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim();
                  if (t.startsWith('#')) return true;
                  const href = String(el.href || el.getAttribute('href') || '');
                  try {
                    const u = new URL(href, window.location.href);
                    const p = (u.pathname || '').toLowerCase();
                    if (p.includes('/explore/tags/') || p.includes('/hashtag/')) return true;
                  } catch (e) { return false; }
                  return false;
                }
                """
            )
            if drop:
                continue
            kept.append(el)
        except Exception as ex:
            logger.warning("aepaudit_cta_filter_eval_failed error=%s", ex)
            kept.append(el)
    return kept


async def _discover_ctas(page: Page, max_ctas: int) -> List[Any]:
    _, filter_clickable_elements, filter_menu_elements, _ = await _import_cta_helpers()
    elements = await page.locator(_CTA_LOCATOR_SELECTOR).all()
    logger.info("aepaudit_cta_discover raw_count=%s", len(elements))
    elements = await filter_clickable_elements(elements)
    elements = await filter_menu_elements(elements, page)
    elements = await _filter_out_hashtag_style_links(elements)
    logger.info("aepaudit_cta_discover after_filters count=%s max_ctas=%s", len(elements), max_ctas)
    return elements[:max_ctas]


async def _get_cta_label(element: Any) -> Tuple[str, str]:
    # Returns (human label, selector-ish hint)
    try:
        info = await element.evaluate(
            """
            (el) => {
              const normalize = (s) =>
                String(s || "")
                  .replace(/\\(opens in a new tab\\)/gi, "")
                  .replace(/\\s+/g, " ")
                  .trim();

              const txtRaw = (el.innerText || el.textContent || "").trim();
              const txt = normalize(txtRaw);

              const aria = normalize(el.getAttribute("aria-label") || "");
              const title = normalize(el.getAttribute("title") || "");
              const href = String(el.href || "").trim();
              const id = String(el.id || "").trim();
              const cls = (el.className || "").toString().trim();

              // Common for image CTAs: <a><img alt="..."></a>
              const img = el.querySelector && el.querySelector("img[alt]");
              const imgAlt = img ? normalize(img.getAttribute("alt") || "") : "";

              // If the CTA is an icon-only button, aria-label/title often carries the name.
              // As a last resort, derive something readable from the href path.
              let hrefHint = "";
              try {
                if (href) {
                  const u = new URL(href, window.location.href);
                  const parts = (u.pathname || "").split("/").filter(Boolean);
                  hrefHint = parts.length ? parts[parts.length - 1] : "";
                  hrefHint = normalize(decodeURIComponent(hrefHint));
                }
              } catch (e) {}

              const label = txt || aria || title || imgAlt || hrefHint || href || "<cta>";
              return { label, txtRaw, txt, aria, title, imgAlt, hrefHint, href, id, cls, tag: el.tagName.toLowerCase() };
            }
            """
        )
        label = info.get("label") or "<cta>"
        label = str(label).strip()[:120]
        hint_parts = [f"<{info.get('tag')}>"]
        if info.get("id"):
            hint_parts.append(f"#{info.get('id')}")
        elif info.get("cls"):
            first_cls = str(info.get("cls")).split()[0]
            if first_cls:
                hint_parts.append(f".{first_cls}")
        if info.get("href"):
            hint_parts.append(str(info.get("href"))[:120])
        return label, " ".join(hint_parts)
    except Exception:
        return "<cta>", "<unknown>"


def _is_aep_interact_url(u: str, aep_path_substrings: Tuple[str, ...]) -> bool:
    u = (u or "").lower()
    return any(p.lower() in u for p in aep_path_substrings)


def _origin_path_key(page_url: str) -> Tuple[str, str]:
    """Host + path only (no query/fragment) to verify the main tab did not navigate to another document path."""
    p = urlparse(page_url or "")
    path = (p.path or "/").rstrip("/") or "/"
    return (p.netloc.lower(), path)


def _anchor_navigates_document(href: str) -> bool:
    if not (href or "").strip():
        return False
    low = href.strip().lower()
    if low.startswith("javascript:") or low.startswith("mailto:") or low.startswith("tel:"):
        return False
    if low.startswith("#"):
        return False
    return True


async def _click_cta_preserve_entry_page(
    cta: Any,
    page: Page,
    context: BrowserContext,
) -> Tuple[bool, List[str], Optional[Page]]:
    """
    If the CTA is a real navigation link, open it in a new tab (caller waits, then closes popup).
    Otherwise perform a normal click (in-page hash, button, etc.); returned popup is None.
    """
    errors: List[str] = []
    try:
        info = await cta.evaluate(
            """
            (el) => {
              const tag = (el.tagName || '').toLowerCase();
              const raw = el.getAttribute('href');
              const href = raw == null ? '' : String(raw).trim();
              const target = (el.getAttribute('target') || '').trim().toLowerCase();
              return { tag, href, target };
            }
            """
        )
    except Exception as ex:
        logger.warning("aepaudit_same_page_linkinfo_failed error=%s", ex)
        info = {"tag": "", "href": "", "target": ""}

    tag = str(info.get("tag") or "")
    href = str(info.get("href") or "")
    target = str(info.get("target") or "")

    if tag == "a" and _anchor_navigates_document(href):
        try:
            if target == "_blank":
                async with context.expect_page(timeout=10000) as new_page_event:
                    await cta.click(timeout=5000)
            else:
                async with context.expect_page(timeout=10000) as new_page_event:
                    await cta.click(timeout=5000, modifiers=["Control"])
            popup = await new_page_event.value
            logger.info("aepaudit_same_page_opened_tab blank=%s", target == "_blank")
            return True, errors, popup
        except Exception as ex:
            errors.append(f"same_page_new_tab_failed: {ex}")
            return False, errors, None

    try:
        await cta.click(timeout=5000)
        return True, errors, None
    except Exception as ex:
        errors.append(f"click_failed: {ex}")
        return False, errors, None


async def audit_url_for_cta_aep_events(
    url: str,
    *,
    expected_event_type: str,
    max_ctas: int,
    headless: bool,
    timeout_ms: int,
    post_click_window_secs: float,
    aep_path_substrings: Tuple[str, ...],
    scroll_milestones: Tuple[int, ...] = (25, 75, 100),
    scroll_settle_wait_secs: float = 2.0,
    scroll_after_each_wait_secs: float = 2.0,
    same_page: bool = False,
    list_forms: bool = False,
    forms_screenshot: str = "",
) -> Dict[str, Any]:
    url = _ensure_http(url)
    expected_event_type = (expected_event_type or "").strip()
    if not expected_event_type:
        raise ValueError("--expected-event-type is required")
    forms_shot = (forms_screenshot or "").strip()
    if forms_shot and not list_forms:
        raise ValueError("--forms-screenshot requires --list-forms")

    handle_cookie_consent, _, _, get_comprehensive_button_info = await _import_cta_helpers()

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless,
            args=[
                "--ignore-certificate-errors",
                "--disable-web-security",
                "--disable-features=IsolateOrigins,site-per-process",
            ],
        )
        context = await browser.new_context(
            ignore_https_errors=True,
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1440, "height": 900},
        )
        page = await context.new_page()

        captured: List[CapturedAepRequest] = []

        async def on_request(req):
            try:
                if req.method.upper() != "POST":
                    return
                if not _is_aep_interact_url(req.url, aep_path_substrings):
                    return

                payload = _safe_json_loads(_request_post_body_str(req))
                event_type = _extract_xdm_event_type(payload) if payload else None
                link_name, link_url, lc_value = _extract_web_interaction(payload) if payload else (None, None, None)
                page_url = _extract_page_url(payload) if payload else None
                scroll_pct = _extract_scroll_percent(payload) if payload else None
                scroll_bucket = _bucket_scroll_percent(scroll_pct)

                captured.append(
                    CapturedAepRequest(
                        ts=time.time(),
                        request_url=req.url,
                        method=req.method,
                        event_type=event_type,
                        page_url=page_url,
                        link_name=link_name,
                        link_url=link_url,
                        link_clicks_value=lc_value,
                        scroll_percent=scroll_pct,
                        scroll_bucket=scroll_bucket,
                        raw_payload=payload,
                    )
                )
            except Exception:
                # Never fail audit due to parsing issues
                return

        context.on("request", on_request)

        started = time.time()
        entry_key = _origin_path_key(url)
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        try:
            await page.wait_for_load_state("networkidle", timeout=min(15000, timeout_ms))
        except Exception:
            pass

        await handle_cookie_consent(page)
        await asyncio.sleep(2.0)

        scroll_audit = await _run_scroll_audit(
            page,
            captured,
            milestones=list(scroll_milestones),
            after_each_wait_secs=scroll_after_each_wait_secs,
            settle_wait_secs=scroll_settle_wait_secs,
        )

        form_audit: Optional[Dict[str, Any]] = None
        if list_forms:
            pause = min(1.0, max(0.2, float(scroll_after_each_wait_secs)))
            form_audit = await _discover_visible_forms(
                page,
                milestones=list(scroll_milestones),
                pause_secs=pause,
            )
            if forms_shot:
                await _screenshot_visible_forms_viewport(
                    page,
                    list(form_audit.get("forms") or []),
                    forms_shot,
                    pause_secs=min(1.0, max(0.2, float(scroll_after_each_wait_secs))),
                )
                form_audit["screenshot_viewport_path"] = os.path.abspath(forms_shot)

        ctas = await _discover_ctas(page, max_ctas=max_ctas)
        results: List[CtaAuditResult] = []

        for idx, cta in enumerate(ctas, start=1):
            errors: List[str] = []
            cta_label, cta_hint = await _get_cta_label(cta)
            try:
                button_info = await get_comprehensive_button_info(cta)
            except Exception:
                button_info = "<unknown>"

            t0 = time.time()
            before_len = len(captured)
            clicked = False
            popup_page: Optional[Page] = None
            try:
                await cta.scroll_into_view_if_needed()
                await asyncio.sleep(0.2)
                if same_page:
                    clicked, extra_errs, popup_page = await _click_cta_preserve_entry_page(
                        cta, page, context
                    )
                    errors.extend(extra_errs)
                else:
                    await cta.click(timeout=5000)
                    clicked = True
            except Exception as e:
                errors.append(f"click_failed: {e}")

            await asyncio.sleep(post_click_window_secs)
            if popup_page:
                try:
                    await popup_page.close()
                    logger.info("aepaudit_same_page_closed_tab")
                except Exception as ex:
                    logger.warning("aepaudit_same_page_close_tab_failed error=%s", ex)
            t1 = time.time()

            new_calls = captured[before_len:]
            click_window_calls = [c for c in new_calls if t0 <= c.ts <= t1]

            matched_event_type = any((c.event_type or "").lower() == expected_event_type.lower() for c in click_window_calls)
            matched_interact_call = len(click_window_calls) > 0
            matched_lc_value = any(c.link_clicks_value == 1 for c in click_window_calls)

            # Pick one best evidence call.
            # Prefer a scroll call (by name or by extracted percent), else prefer expected event type, else first call.
            evidence_call: Optional[CapturedAepRequest] = None
            for c in click_window_calls:
                ln = (c.link_name or "").strip().lower()
                if (c.scroll_percent is not None) or (c.scroll_bucket is not None) or ("scroll" in ln):
                    evidence_call = c
                    break
            for c in click_window_calls:
                if (c.event_type or "").lower() == expected_event_type.lower():
                    evidence_call = c
                    break
            if evidence_call is None and click_window_calls:
                evidence_call = click_window_calls[0]

            evidence: Dict[str, Any] = {
                "button_info": button_info,
                "expected_event_type": expected_event_type,
                "click_window_secs": post_click_window_secs,
                "aep_paths": list(aep_path_substrings),
            }
            if evidence_call:
                evidence.update(
                    {
                        "request_url": evidence_call.request_url,
                        "event_type": evidence_call.event_type,
                        "page_url": evidence_call.page_url,
                        "link_name": evidence_call.link_name,
                        "link_url": evidence_call.link_url,
                        "link_clicks_value": evidence_call.link_clicks_value,
                        "scroll_percent": evidence_call.scroll_percent,
                        "scroll_bucket": evidence_call.scroll_bucket,
                    }
                )

            results.append(
                CtaAuditResult(
                    index=idx,
                    cta_label=cta_label,
                    cta_selector_hint=cta_hint,
                    clicked=clicked,
                    aep_calls=len(click_window_calls),
                    matched_event_type=matched_event_type,
                    matched_interact_call=matched_interact_call,
                    matched_link_clicks_value_1=matched_lc_value,
                    evidence=evidence,
                    errors=errors,
                )
            )

        total = len(results)
        passed = sum(1 for r in results if r.matched_event_type)

        main_after = ""
        try:
            main_after = page.url
        except Exception:
            pass
        path_preserved: Optional[bool] = None
        if same_page:
            path_preserved = entry_key == _origin_path_key(main_after)

        report = {
            "url": url,
            "same_page": same_page,
            "main_page_url_after_ctas": main_after,
            "entry_origin_path_preserved": path_preserved,
            "expected_event_type": expected_event_type,
            "max_ctas": max_ctas,
            "headless": headless,
            "browser_note": "headless by default; pass --headful to show the Chromium window",
            "timeout_ms": timeout_ms,
            "post_click_window_secs": post_click_window_secs,
            "aep_path_substrings": list(aep_path_substrings),
            "scroll_audit": scroll_audit,
            "form_audit": form_audit,
            "summary": {
                "ctas_tested": total,
                "ctas_with_expected_event_type": passed,
                "ctas_with_any_aep_call_in_window": sum(1 for r in results if r.matched_interact_call),
                "ctas_clicked_successfully": sum(1 for r in results if r.clicked),
            },
            "results": [asdict(r) for r in results],
            "meta": {
                "elapsed_secs": round(time.time() - started, 3),
            },
        }

        try:
            await context.close()
        finally:
            await browser.close()

        return report


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="aepaudit.py",
        description="Audit a URL: find CTAs, click, and validate AEP (/interact|/ee) payload eventType.",
    )
    p.add_argument("--url", required=True, help="Target page URL (with or without https://)")
    p.add_argument(
        "--expected-event-type",
        default="web.webinteraction.linkClicks",
        help='Expected XDM eventType, e.g. "web.webinteraction.linkClicks"',
    )
    p.add_argument("--max-ctas", type=int, default=10, help="Max CTA elements to click")
    p.add_argument(
        "--headful",
        action="store_true",
        help="Run Chromium with a visible window (default is headless)",
    )
    p.add_argument("--timeout-ms", type=int, default=90000, help="Navigation timeout in ms")
    p.add_argument(
        "--post-click-window-secs",
        type=float,
        default=4.0,
        help="How long to wait after click to capture AEP calls",
    )
    p.add_argument(
        "--aep-path-substrings",
        default="/interact,/ee",
        help="Comma-separated substrings to treat as AEP endpoints",
    )
    p.add_argument(
        "--scroll-milestones",
        default="25,75,100",
        help="Comma-separated scroll milestones to visit (percent), e.g. 25,75,100",
    )
    p.add_argument(
        "--scroll-settle-wait-secs",
        type=float,
        default=2.0,
        help="Seconds to wait after load/cookie handling before starting scroll audit",
    )
    p.add_argument(
        "--scroll-after-each-wait-secs",
        type=float,
        default=2.0,
        help="Seconds to wait after each scroll milestone to capture AEP calls",
    )
    p.add_argument(
        "--output",
        default="",
        help="Optional path to write JSON report (default: print to stdout)",
    )
    p.add_argument(
        "--same-page",
        action="store_true",
        help="Keep the entry tab on the same document: open navigable <a> links in a new tab, then close it",
    )
    p.add_argument(
        "--list-forms",
        action="store_true",
        help="After scroll audit, re-scan at 0%% and each scroll milestone for visible <form> elements (viewport intersection)",
    )
    p.add_argument(
        "--forms-screenshot",
        default="",
        help="With --list-forms: save a viewport PNG with crimson outlines on visible forms (path to .png)",
    )
    return p


async def _main_async() -> int:
    args = _build_arg_parser().parse_args()
    aep_paths = tuple([s.strip() for s in str(args.aep_path_substrings).split(",") if s.strip()])
    scroll_milestones = tuple(
        [
            int(s.strip())
            for s in str(args.scroll_milestones).split(",")
            if s.strip().isdigit()
        ]
    )
    report = await audit_url_for_cta_aep_events(
        args.url,
        expected_event_type=args.expected_event_type,
        max_ctas=max(1, int(args.max_ctas)),
        headless=(not bool(args.headful)),
        timeout_ms=max(5000, int(args.timeout_ms)),
        post_click_window_secs=max(0.5, float(args.post_click_window_secs)),
        aep_path_substrings=aep_paths or ("/interact", "/ee"),
        scroll_milestones=scroll_milestones or (25, 75, 100),
        scroll_settle_wait_secs=max(0.0, float(args.scroll_settle_wait_secs)),
        scroll_after_each_wait_secs=max(0.0, float(args.scroll_after_each_wait_secs)),
        same_page=bool(args.same_page),
        list_forms=bool(args.list_forms),
        forms_screenshot=str(args.forms_screenshot or ""),
    )

    out = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        out_path = os.path.abspath(args.output)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(out)
        print(out_path)
    else:
        print(out)
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    try:
        return asyncio.run(_main_async())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
