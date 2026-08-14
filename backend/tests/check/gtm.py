"""
GTM/GA4 CTA detector (Playwright).

What it does:
- Loads a target URL
- Captures GA4 collect requests (/collect, /g/collect, /mp/collect)
- Parses batched GA4 hits (multiple `en=` values in one request)
- Optionally hooks window.dataLayer.push to record pushed events
- Finds likely CTA elements and clicks them, attributing resulting GA4 events to the click

Usage (PowerShell):
  python gtm.py --url "https://www.embedur.ai/" --headless
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from playwright.async_api import async_playwright, Page, Request

logger = logging.getLogger(__name__)

GA4_HOSTS_EXACT = {"www.google-analytics.com", "analytics.google.com"}
GA4_HOST_SUFFIXES = ("google-analytics.com", "g.doubleclick.net")
GA4_PATHS = {"/collect", "/g/collect", "/mp/collect"}

BASELINE_GA4_EVENTS = {
    "page_view",
    "user_engagement",
    "scroll",
    # Cookie/consent banners often fire this; not a CTA.
    "button click",
}

# Normalized names so "button click" and "button_click" both match baseline noise.
_BASELINE_GA4_NORM = {re.sub(r"[\s\-_]+", "_", (x or "").strip().lower()) for x in BASELINE_GA4_EVENTS}


def _norm_ga4_event_name(s: str) -> str:
    return re.sub(r"[\s\-_]+", "_", (s or "").strip().lower())


def _ga4_ev_name_norm(ev: Dict[str, Any]) -> str:
    raw = (ev.get("eventName") or ev.get("event_name") or ev.get("en") or "").strip()
    return _norm_ga4_event_name(raw)


def _is_baseline_ga4_noise(ev: Dict[str, Any]) -> bool:
    # Ambient GA4 events must not pass CTA validation from ep.* text alone (scroll often mis-tagged).
    return _ga4_ev_name_norm(ev) in _BASELINE_GA4_NORM


def _iso_utc() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        raise ValueError("url is required")
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    return url


def _is_ga4_collect(request_url: str) -> bool:
    try:
        u = urlparse(request_url)
        host = (u.netloc or "").lower()
        path = (u.path or "").rstrip("/") or "/"
        if path not in GA4_PATHS:
            return False
        if host in GA4_HOSTS_EXACT:
            return True
        return any(host.endswith(suf) for suf in GA4_HOST_SUFFIXES)
    except Exception:
        return False


def _parse_ga4_collect_events(query: str = "", post_data: str = "", fallback_url: str = "") -> List[Dict[str, Any]]:
    """
    Parse GA4 collect request into normalized event dicts.

    Supports batched hits like:
      en=Banner_Click&...&en=ttu_popup_form_load&...
    and associates ep.* params by index when repeated.
    """
    try:
        qs = parse_qs(query or "")

        # Merge POST body into querystring dict when body is URL-encoded.
        # If body is JSON (Measurement Protocol), parse it too.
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
                        out: List[Dict[str, Any]] = []
                        for ev in payload.get("events") or []:
                            if not isinstance(ev, dict):
                                continue
                            name = (ev.get("name") or "").strip() or "unknown_event"
                            params_obj = ev.get("params") if isinstance(ev.get("params"), dict) else {}
                            params: Dict[str, str] = {}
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
                            out.append(
                                {
                                    "eventName": name,
                                    "measurementId": measurement_id,
                                    "pageUrl": page_url,
                                    "parameters": params,
                                    "timestamp": _iso_utc(),
                                    "v": (qs.get("v") or [""])[0],
                                    "count": 1,
                                }
                            )
                        return out
                except Exception:
                    pass

            try:
                # Some implementations send URL-encoded params separated by newlines.
                # Normalize to standard querystring form so parse_qs can split correctly.
                body = body.replace("\r\n", "&").replace("\n", "&")
                qs_body = parse_qs(body)
                for k, v in qs_body.items():
                    if isinstance(v, list):
                        qs.setdefault(k, []).extend(v)
                    else:
                        qs.setdefault(k, []).append(v)
            except Exception:
                pass

        en_values = qs.get("en") or []
        if not isinstance(en_values, list):
            en_values = [en_values] if en_values else []

        # Fallbacks: sometimes event name appears only in ep.event_name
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

        out: List[Dict[str, Any]] = []
        for idx, raw_name in enumerate(en_values):
            event_name = (raw_name or "").strip()
            if not event_name:
                continue

            params: Dict[str, str] = {}
            for k, v in qs.items():
                if not k.startswith("ep.") or not v:
                    continue
                if isinstance(v, list):
                    val = v[idx] if idx < len(v) else v[0]
                else:
                    val = v
                params[k] = str(val)

            out.append(
                {
                    "eventName": event_name,
                    "measurementId": measurement_id,
                    "pageUrl": page_url,
                    "parameters": params,
                    "timestamp": _iso_utc(),
                    "v": protocol_version,
                    "count": 1,
                }
            )
        return out
    except Exception:
        return []


@dataclass
class Ga4Hit:
    requestUrl: str
    method: str
    events: List[Dict[str, Any]]
    capturedAt: str


@dataclass
class DataLayerPush:
    pushedAt: str
    value: Any
    pageUrl: str


@dataclass
class CtaCandidate:
    text: str
    selectorHint: str


def _looks_like_cta_text(text: str) -> bool:
    t = (text or "").strip().lower()
    if not t:
        return False
    # Keep broad; tune as needed per client sites.
    return bool(
        re.search(
            r"\b(book|contact|talk|demo|discover|discovery|get\s*started|schedule|request|learn\s*more|sign\s*up|submit|join)\b",
            t,
            flags=re.I,
        )
    )


async def _scroll_sweep(page: Page, step_px: int = 650, settle_ms: int = 250) -> None:
    """
    Scroll down the page in steps to trigger lazy-loaded content and bring CTAs into the DOM/viewport.
    """
    try:
        await page.evaluate("window.scrollTo(0, 0)")
    except Exception:
        return

    try:
        height = await page.evaluate("() => Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
    except Exception:
        height = 0

    if not isinstance(height, (int, float)) or height <= 0:
        return

    y = 0
    while y < height:
        y = min(int(y + step_px), int(height))
        try:
            await page.evaluate("(yy) => window.scrollTo(0, yy)", y)
        except Exception:
            break
        await asyncio.sleep(max(0.05, settle_ms / 1000.0))
        try:
            height = await page.evaluate("() => Math.max(document.body.scrollHeight, document.documentElement.scrollHeight)")
        except Exception:
            pass

    # Return near top to keep hero CTAs visible for the first tests.
    try:
        await page.evaluate("window.scrollTo(0, 0)")
    except Exception:
        pass


async def _restore_after_click(
    page: Page,
    context,
    original_page: Page,
    url_before: str,
    pages_before: int,
) -> Page:
    """
    Restore state after a CTA click so subsequent CTAs can be tested from the same baseline page.
    - Close any newly opened tab(s)
    - If same tab navigated, go back to url_before (best-effort)
    - Dismiss common modals via Escape
    Returns the page to continue on (original_page if still alive).
    """
    # Close any new tabs
    try:
        if len(context.pages) > pages_before:
            for p in context.pages[pages_before:]:
                try:
                    await p.close()
                except Exception:
                    pass
    except Exception:
        pass

    # Ensure we are on the original page
    page = original_page if original_page in context.pages else page

    # Dismiss modal/popup (best-effort)
    try:
        await page.keyboard.press("Escape")
        await asyncio.sleep(0.2)
    except Exception:
        pass

    # Navigate back if the click caused navigation
    try:
        if url_before and page.url and page.url != url_before:
            for _ in range(3):
                try:
                    await page.go_back(wait_until="domcontentloaded", timeout=15000)
                except Exception:
                    break
                await asyncio.sleep(0.4)
                if page.url == url_before:
                    break
    except Exception:
        pass

    # Ensure top-of-page baseline
    try:
        await page.evaluate("window.scrollTo(0, 0)")
    except Exception:
        pass

    return page


async def _install_datalayer_hook(page: Page, pushes: List[DataLayerPush]) -> None:
    """
    Captures window.dataLayer.push(...) values without breaking GTM.
    Uses add_init_script so it runs before GTM bootstrap.
    """

    async def _on_push(source, payload):
        pushes.append(
            DataLayerPush(
                pushedAt=_iso_utc(),
                value=payload,
                pageUrl=page.url,
            )
        )

    await page.expose_binding("__xdr_onDataLayerPush", _on_push)
    await page.add_init_script(
        """
        () => {
          try {
            const w = window;
            const orig = w.dataLayer;
            if (!Array.isArray(orig)) {
              w.dataLayer = [];
            }
            const dl = w.dataLayer;
            const oldPush = dl.push.bind(dl);
            dl.push = function(...args) {
              try {
                // Best-effort deep clone (avoid circular structures).
                for (const a of args) {
                  try {
                    window.__xdr_onDataLayerPush(a);
                  } catch (_) {}
                }
              } catch (_) {}
              return oldPush(...args);
            };
          } catch (_) {}
        }
        """
    )


async def _capture_ga4_requests(page: Page, ga4_hits: List[Ga4Hit]) -> None:
    async def on_request(req: Request):
        if not _is_ga4_collect(req.url):
            return
        try:
            u = urlparse(req.url)
            query = u.query or ""
            # In Playwright Python async API, `Request.post_data` is a property (not awaitable).
            post = (req.post_data or "")
            events = _parse_ga4_collect_events(query=query, post_data=post, fallback_url=page.url)
            ga4_hits.append(
                Ga4Hit(
                    requestUrl=req.url,
                    method=req.method,
                    events=events,
                    capturedAt=_iso_utc(),
                )
            )
        except Exception:
            # Keep scanning even if parsing fails for one request.
            ga4_hits.append(
                Ga4Hit(
                    requestUrl=req.url,
                    method=req.method,
                    events=[],
                    capturedAt=_iso_utc(),
                )
            )

    page.on("request", on_request)


async def _discover_ctas(page: Page, max_ctas: int, include_non_cta: bool = False) -> List[CtaCandidate]:
    """
    Heuristic CTA discovery. We intentionally avoid brittle CSS selectors.
    We return selector hints that are later used with `get_by_role`/`locator`.
    """
    candidates: List[CtaCandidate] = []

    # Collect visible button/link texts quickly via DOM evaluation.
    items = await page.evaluate(
        """
        () => {
          const els = Array.from(document.querySelectorAll('a, button, [role="button"], input[type="submit"], input[type="button"]'));
          const out = [];
          for (const el of els) {
            const style = window.getComputedStyle(el);
            const isHidden = style && (style.visibility === 'hidden' || style.display === 'none');
            const rect = el.getBoundingClientRect();
            const tooSmall = (rect.width < 20 || rect.height < 16);
            const disabled = el.disabled === true || el.getAttribute('aria-disabled') === 'true';
            if (isHidden || tooSmall || disabled) continue;
            let text = '';
            if (el.tagName.toLowerCase() === 'input') {
              text = (el.value || '').trim();
            } else {
              text = (el.innerText || el.textContent || '').trim();
            }
            // normalize whitespace
            text = text.replace(/\\s+/g, ' ').trim();
            if (!text) continue;
            out.push({ text, tag: el.tagName.toLowerCase() });
          }
          return out.slice(0, 1500);
        }
        """
    )

    seen = set()
    for it in items or []:
        text = str(it.get("text") or "").strip()
        if not text or text.lower() in seen:
            continue
        seen.add(text.lower())
        if include_non_cta or _looks_like_cta_text(text):
            candidates.append(CtaCandidate(text=text, selectorHint=f'text="{text}"'))
        if len(candidates) >= max_ctas:
            break

    return candidates


async def _click_cta_best_effort(page: Page, cta: CtaCandidate) -> bool:
    """
    Try clicking CTA by accessible role first, then fall back to text locator.
    """
    text = cta.text
    rx = re.compile(rf"^\s*{re.escape(text)}\s*$", re.I)

    async def _try_click_locator(loc, max_candidates: int = 10) -> bool:
        try:
            count = await loc.count()
        except Exception:
            return False
        if not count:
            return False
        # Prefer the first in-viewport element (better for hero CTAs with duplicates).
        vp = page.viewport_size or {"width": 1280, "height": 720}

        async def _score(item) -> float:
            try:
                box = await item.bounding_box()
            except Exception:
                return -1.0
            if not box:
                return -1.0
            cx = box["x"] + box["width"] / 2
            cy = box["y"] + box["height"] / 2
            # Penalize distance from viewport center.
            return -((cx - vp["width"] / 2) ** 2 + (cy - vp["height"] / 2) ** 2)

        idxs = list(range(min(count, max_candidates)))
        # Compute scores; higher is better (less negative).
        scored: List[Tuple[float, int]] = []
        for i in idxs:
            try:
                item = loc.nth(i)
                if not await item.is_visible():
                    continue
                try:
                    await item.scroll_into_view_if_needed(timeout=2500)
                except Exception:
                    pass
                scored.append((await _score(item), i))
            except Exception:
                continue
        scored.sort(reverse=True)
        ordered = [i for _, i in scored] + [i for i in idxs if i not in {j for _, j in scored}]

        for i in ordered[:max_candidates]:
            try:
                item = loc.nth(i)
                if not await item.is_visible():
                    continue
                # Some elements report not enabled; ignore failures and keep trying.
                try:
                    if hasattr(item, "is_enabled") and not await item.is_enabled():
                        continue
                except Exception:
                    pass
                try:
                    await item.scroll_into_view_if_needed(timeout=3000)
                except Exception:
                    pass
                # Trial click helps detect overlays without side effects.
                try:
                    await item.click(timeout=5000, trial=True)
                except Exception:
                    # Fallback 1: force click after scroll (useful for layered hero banners).
                    try:
                        await item.click(timeout=5000, force=True)
                        return True
                    except Exception:
                        pass
                    # Fallback 2: click by mouse coordinates (bypasses some overlay quirks).
                    try:
                        box = await item.bounding_box()
                        if box:
                            x = box["x"] + box["width"] / 2
                            y = box["y"] + box["height"] / 2
                            await page.mouse.click(x, y, timeout=5000)
                            return True
                    except Exception:
                        continue
                await item.click(timeout=5000)
                return True
            except Exception:
                continue
        return False

    # Prefer role-based clicks (more stable).
    try:
        # Use non-anchored regex; accessible names can include extra whitespace/icons.
        if await _try_click_locator(page.get_by_role("button", name=re.compile(re.escape(text), re.I))):
            return True
    except Exception:
        pass
    try:
        if await _try_click_locator(page.get_by_role("link", name=re.compile(re.escape(text), re.I))):
            return True
    except Exception:
        pass

    # Fallback: click common CTA element types that contain the text.
    # This handles pages with duplicate CTAs (hero + sticky + footer) by clicking first visible/enabled.
    try:
        css = "a, button, [role='button'], input[type='submit'], input[type='button']"
        loc = page.locator(css).filter(has_text=re.compile(re.escape(text), re.I))
        if await _try_click_locator(loc):
            return True
    except Exception:
        pass

    # Last resort: generic text locator.
    try:
        if await _try_click_locator(page.locator(f"text={json.dumps(text)}")):
            return True
    except Exception:
        pass

    # Absolute last resort: compute a clickable point for matching text and click via mouse.
    try:
        point = await page.evaluate(
            """
            (needle) => {
              const want = String(needle || '').trim().toLowerCase();
              if (!want) return null;
              const vpW = window.innerWidth || 1280;
              const vpH = window.innerHeight || 720;
              const nodes = Array.from(document.querySelectorAll('body *')).slice(0, 6000);
              let best = null;
              for (const el of nodes) {
                const txt = String((el.innerText || el.textContent || '')).replace(/\\s+/g, ' ').trim().toLowerCase();
                if (!txt || !txt.includes(want)) continue;
                const r = el.getBoundingClientRect();
                if (!r || r.width < 10 || r.height < 10) continue;
                const cx = r.left + r.width / 2;
                const cy = r.top + r.height / 2;
                const inVp = cx >= 0 && cx <= vpW && cy >= 0 && cy <= vpH;
                const dist = (cx - vpW / 2) * (cx - vpW / 2) + (cy - vpH / 2) * (cy - vpH / 2);
                const score = (inVp ? 1 : 0) * 1e12 - dist;
                if (!best || score > best.score) {
                  best = { x: cx, y: cy, score };
                }
              }
              return best ? { x: best.x, y: best.y } : null;
            }
            """,
            text,
        )
        if isinstance(point, dict) and "x" in point and "y" in point:
            try:
                await page.mouse.click(float(point["x"]), float(point["y"]), timeout=5000)
                return True
            except Exception:
                pass
    except Exception:
        pass

    # Strongest fallback (useful for complex hero banners / sliders):
    # Pick a visible element whose text contains the CTA and click it in page context.
    # This can succeed even when Playwright's role/name heuristics don't.
    try:
        clicked = await page.evaluate(
            """
            (needle) => {
              const want = String(needle || '').trim().toLowerCase();
              if (!want) return false;
              const vpW = window.innerWidth || 1280;
              const vpH = window.innerHeight || 720;
              const candidates = [];

              const isVisible = (el) => {
                const style = window.getComputedStyle(el);
                if (!style || style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
                const r = el.getBoundingClientRect();
                if (!r || r.width < 10 || r.height < 10) return false;
                return true;
              };

              const textOf = (el) => {
                if (!el) return '';
                const tag = (el.tagName || '').toLowerCase();
                if (tag === 'input') return String(el.value || '');
                return String(el.innerText || el.textContent || '');
              };

              const findClickable = (el) => {
                let cur = el;
                for (let depth = 0; cur && depth < 6; depth++) {
                  const tag = (cur.tagName || '').toLowerCase();
                  const role = String(cur.getAttribute && cur.getAttribute('role') || '').toLowerCase();
                  if (tag === 'a' || tag === 'button') return cur;
                  if (role === 'button') return cur;
                  if (cur.onclick || cur.getAttribute?.('onclick')) return cur;
                  cur = cur.parentElement;
                }
                return el;
              };

              // Search broadly: the visible text might be on a child span/div while click handler is on a parent.
              const all = Array.from(document.querySelectorAll('body *')).slice(0, 4000);
              for (const raw of all) {
                let txt = textOf(raw);
                txt = String(txt || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                if (!txt || !txt.includes(want)) continue;
                const el = findClickable(raw);
                if (!el) continue;
                if (!isVisible(el)) continue;
                const r = el.getBoundingClientRect();
                const cx = r.left + r.width / 2;
                const cy = r.top + r.height / 2;
                const inVp = cx >= 0 && cx <= vpW && cy >= 0 && cy <= vpH;
                const dist = (cx - vpW / 2) * (cx - vpW / 2) + (cy - vpH / 2) * (cy - vpH / 2);
                candidates.push({ el, inVp, dist, cx, cy });
              }

              candidates.sort((a, b) => (Number(b.inVp) - Number(a.inVp)) || (a.dist - b.dist));
              const pick = candidates[0]?.el || null;
              if (!pick) return false;
              try { pick.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' }); } catch (e) {}
              // Try native click first.
              try { pick.click(); return true; } catch (e) {}
              // Fallback: dispatch real mouse events at element center.
              try {
                const r = pick.getBoundingClientRect();
                const cx = r.left + r.width / 2;
                const cy = r.top + r.height / 2;
                const opts = { bubbles: true, cancelable: true, clientX: cx, clientY: cy, view: window };
                pick.dispatchEvent(new MouseEvent('mousemove', opts));
                pick.dispatchEvent(new MouseEvent('mouseover', opts));
                pick.dispatchEvent(new MouseEvent('mouseenter', opts));
                pick.dispatchEvent(new MouseEvent('mousedown', opts));
                pick.dispatchEvent(new MouseEvent('mouseup', opts));
                pick.dispatchEvent(new MouseEvent('click', opts));
                return true;
              } catch (e) {}
              return false;
            }
            """,
            text,
        )
        if clicked:
            return True
    except Exception:
        pass

    return False


async def run(
    url: str,
    headless: bool = True,
    max_ctas: int = 12,
    navigation_timeout_ms: int = 60000,
    post_click_wait_ms: int = 3500,
    hook_datalayer: bool = True,
    expected_events_by_cta: Optional[Dict[str, List[str]]] = None,
    expected_detail_contains_by_cta: Optional[Dict[str, str]] = None,
    include_non_cta: bool = False,
) -> Dict[str, Any]:
    url = _normalize_url(url)

    ga4_hits: List[Ga4Hit] = []
    dl_pushes: List[DataLayerPush] = []
    cta_results: List[Dict[str, Any]] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=headless,
            args=[
                "--ignore-certificate-errors",
                "--disable-web-security",
            ],
        )
        context = await browser.new_context(
            ignore_https_errors=True,
            viewport={"width": 1280, "height": 720},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
        )
        page = await context.new_page()

        if hook_datalayer:
            await _install_datalayer_hook(page, dl_pushes)
        await _capture_ga4_requests(page, ga4_hits)

        await page.goto(url, wait_until="domcontentloaded", timeout=navigation_timeout_ms)
        try:
            await page.wait_for_load_state("networkidle", timeout=7000)
        except Exception:
            pass

        # Give GTM time to initialize and fire initial beacons.
        await asyncio.sleep(2.0)

        # Dismiss cookie/consent overlays once before CTA attribution begins,
        # so those GA4 hits don't get attributed to the first CTA.
        try:
            for label in (
                "accept all",
                "accept",
                "i agree",
                "agree",
                "got it",
                "allow all",
                "ok",
                "continue",
            ):
                try:
                    btn = page.get_by_role("button", name=re.compile(rf"^\s*{re.escape(label)}\s*$", re.I)).first
                    if await btn.count() and await btn.is_visible():
                        await btn.click(timeout=2500)
                        await asyncio.sleep(0.6)
                except Exception:
                    pass
        except Exception:
            pass

        # Scroll sweep to load below-the-fold CTAs before we discover/click.
        await _scroll_sweep(page, step_px=700, settle_ms=220)

        ctas = await _discover_ctas(page, max_ctas=max_ctas, include_non_cta=include_non_cta)

        # Snapshot current GA4 event count, so we can attribute new ones.
        def flatten_events(hits: List[Ga4Hit]) -> List[Dict[str, Any]]:
            out: List[Dict[str, Any]] = []
            for h in hits:
                out.extend(h.events or [])
            return out

        baseline_events = flatten_events(ga4_hits)

        original_page = page
        for cta in ctas:
            before_hits = len(ga4_hits)
            before_events = len(flatten_events(ga4_hits))
            before_dl = len(dl_pushes)

            url_before = page.url
            pages_before = len(context.pages)

            clicked = await _click_cta_best_effort(page, cta)

            # Some CTAs open in new tab. If so, switch to newest page.
            try:
                if len(context.pages) > 1:
                    page2 = context.pages[-1]
                    if page2 is not page:
                        page = page2
                        if hook_datalayer:
                            # New page needs hooks as well.
                            await _install_datalayer_hook(page, dl_pushes)
                        await _capture_ga4_requests(page, ga4_hits)
            except Exception:
                pass

            await asyncio.sleep(max(0.5, post_click_wait_ms / 1000.0))

            after_hits = len(ga4_hits)
            after_events = len(flatten_events(ga4_hits))
            after_dl = len(dl_pushes)

            new_hits = ga4_hits[before_hits:after_hits]
            new_events = flatten_events(new_hits)
            new_dl = dl_pushes[before_dl:after_dl]

            # PASS/FAIL rule (simple + transparent):
            # - PASS: click succeeded AND we observed at least 1 GA4 event (`en=`) after the click
            # - FAIL: otherwise
            new_event_names: List[str] = []
            # Keep full parsed events (name + parameters) so we can validate ep.* details.
            new_event_objects: List[Dict[str, Any]] = []
            for ev in new_events:
                if isinstance(ev, dict):
                    name = (ev.get("eventName") or ev.get("event_name") or ev.get("en") or "").strip()
                    if name:
                        new_event_names.append(name)
                        new_event_objects.append(ev)

            new_event_names_cta_relevant = [
                n for n in new_event_names if n.strip().lower() not in BASELINE_GA4_EVENTS
            ]

            expected = []
            if isinstance(expected_events_by_cta, dict):
                expected = expected_events_by_cta.get(cta.text, []) or []
            expected_norm = [str(x).strip() for x in expected if str(x).strip()]
            expected_lower = {n.lower() for n in expected_norm}

            # Parameter match: require CTA text (or configured detail substring) to appear in ep.* fields.
            # This avoids counting baseline events (page_view, user_engagement) as CTA success.
            detail_contains = ""
            if isinstance(expected_detail_contains_by_cta, dict):
                detail_contains = str(expected_detail_contains_by_cta.get(cta.text, "") or "").strip()
            if not detail_contains:
                detail_contains = cta.text
            detail_contains_lower = detail_contains.lower().strip()

            def _event_matches_detail(ev: Dict[str, Any]) -> bool:
                if not detail_contains_lower:
                    return True
                params = ev.get("parameters") if isinstance(ev.get("parameters"), dict) else {}
                # Prefer details/label/name fields; fall back to scanning all ep.* values.
                for key in ("ep.event_details", "ep.event_label", "ep.event_name", "ep.pageURL"):
                    v = params.get(key)
                    if isinstance(v, str) and detail_contains_lower in v.lower():
                        return True
                for k, v in (params or {}).items():
                    if not str(k).startswith("ep."):
                        continue
                    if isinstance(v, str) and detail_contains_lower in v.lower():
                        return True
                return False

            def _detail_ok_for_cta_pass(ev: Dict[str, Any]) -> bool:
                if _is_baseline_ga4_noise(ev):
                    return False
                return _event_matches_detail(ev)

            scroll_with_cta_like_params = bool(
                [
                    ev
                    for ev in new_event_objects
                    if _ga4_ev_name_norm(ev) == "scroll" and _event_matches_detail(ev)
                ]
            )
            if scroll_with_cta_like_params:
                logger.warning(
                    "GA4 event name is scroll but ep.* matches CTA detail; use a dedicated click event name for CTA tags."
                )

            matched_expected_events: List[str] = []
            matched_expected_events_with_detail: List[Dict[str, Any]] = []
            if expected_norm:
                for ev in new_event_objects:
                    ename = str(ev.get("eventName") or "").strip()
                    if not ename:
                        continue
                    if ename.lower() not in expected_lower:
                        continue
                    if not _event_matches_detail(ev):
                        continue
                    matched_expected_events.append(ename)
                    matched_expected_events_with_detail.append(
                        {
                            "eventName": ename,
                            "detailMatch": detail_contains,
                            "parameters": ev.get("parameters") if isinstance(ev.get("parameters"), dict) else {},
                        }
                    )

            # Strict PASS/FAIL rule:
            # - If expected events are configured for this CTA: PASS only if clicked and at least one expected event is observed.
            # - Otherwise: PASS if clicked and at least one GA4 event is observed.
            if expected_norm:
                status = "PASS" if (clicked and len(matched_expected_events) > 0) else "FAIL"
            else:
                # Without explicit expectations, still require an event that matches CTA text in ep.* to avoid page_view/user_engagement noise.
                any_detail_matched = any(_detail_ok_for_cta_pass(ev) for ev in new_event_objects) if new_event_objects else False
                status = "PASS" if (clicked and any_detail_matched) else "FAIL"

            cta_results.append(
                {
                    "cta": asdict(cta),
                    "clicked": bool(clicked),
                    "status": status,
                    "expected_ga4_event_names": expected_norm,
                    "expected_detail_contains": detail_contains,
                    "matched_expected_ga4_event_names": matched_expected_events,
                    "matched_expected_ga4_events": matched_expected_events_with_detail,
                    "new_ga4_event_names": new_event_names,
                    "new_ga4_event_names_cta_relevant": new_event_names_cta_relevant,
                    "ga4_scroll_with_cta_like_parameters": scroll_with_cta_like_params,
                    "new_ga4_hits": [asdict(h) for h in new_hits],
                    "new_ga4_events": new_events,
                    "new_dataLayer_pushes": [asdict(x) for x in new_dl],
                    "counters": {
                        "ga4_hits_before": before_hits,
                        "ga4_hits_after": after_hits,
                        "ga4_events_before": before_events,
                        "ga4_events_after": after_events,
                    },
                }
            )

            # Restore baseline for next CTA (close new tabs, go back, dismiss modals).
            page = await _restore_after_click(
                page=page,
                context=context,
                original_page=original_page,
                url_before=url_before,
                pages_before=pages_before,
            )

        all_events = flatten_events(ga4_hits)
        # Build a compact summary table for console / reporting.
        summary_rows: List[Dict[str, Any]] = []
        for r in cta_results:
            summary_rows.append(
                {
                    "cta_text": (r.get("cta") or {}).get("text", ""),
                    "clicked": bool(r.get("clicked")),
                    "status": r.get("status"),
                    "expected_ga4_event_names": r.get("expected_ga4_event_names") or [],
                    "expected_detail_contains": r.get("expected_detail_contains") or "",
                    "matched_expected_ga4_event_names": r.get("matched_expected_ga4_event_names") or [],
                    "ga4_event_names": r.get("new_ga4_event_names_cta_relevant") or [],
                }
            )

        return {
            "targetUrl": url,
            "capturedAt": _iso_utc(),
            "ctasDiscovered": [asdict(c) for c in ctas],
            "ctaSummary": summary_rows,
            "ctaResults": cta_results,
            "ga4": {
                "totalHits": len(ga4_hits),
                "totalEvents": len(all_events),
                "events": all_events,
            },
            "dataLayer": {
                "totalPushes": len(dl_pushes),
                "pushes": [asdict(x) for x in dl_pushes],
            },
            "notes": {
                "batched_en_supported": True,
                "event_name_key": "en (GA4 collect), normalized to eventName",
                "cta_pass_excludes_baseline_event_names": True,
            },
        }


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Detect CTAs + GA4/GTM events via Playwright")
    p.add_argument("--url", required=True, help="Website URL (https://...)")
    p.add_argument("--headless", action="store_true", help="Run headless browser")
    p.add_argument("--headed", action="store_true", help="Run headed browser (overrides --headless)")
    p.add_argument("--max-ctas", type=int, default=30, help="Max CTA candidates to click")
    p.add_argument("--timeout-ms", type=int, default=60000, help="Navigation timeout in ms")
    p.add_argument("--post-click-wait-ms", type=int, default=3500, help="Wait after each CTA click")
    p.add_argument("--no-datalayer-hook", action="store_true", help="Disable dataLayer.push capture hook")
    p.add_argument("--out", default="", help="Write JSON output to file path (optional)")
    p.add_argument("--print-table", action="store_true", help="Print PASS/FAIL markdown table to stdout")
    p.add_argument("--table-only", action="store_true", help="Only print table output (no JSON, no file)")
    p.add_argument("--print-json", action="store_true", help="Print full JSON output to stdout")
    p.add_argument("--ascii-table", action="store_true", help="Print table as ASCII boxed grid")
    p.add_argument(
        "--include-non-cta",
        action="store_true",
        help="Include all visible clickable buttons/links (not just CTA-keyword matches)",
    )
    p.add_argument(
        "--expect",
        action="append",
        default=[],
        help=(
            "Expected GA4 event names per CTA text. Repeatable. Format: "
            "\"CTA text=event1,event2\". Example: \"Book a Discovery Call=Banner_Click\""
        ),
    )
    p.add_argument(
        "--expect-detail",
        action="append",
        default=[],
        help=(
            "Expected CTA detail substring to appear in GA4 ep.* params (ep.event_details/label/name). "
            "Repeatable. Format: \"CTA text=substring\". "
            "Example: \"Book a Discovery Call=Book a Discovery Call\""
        ),
    )
    return p


def _format_markdown_table(rows: List[Dict[str, Any]]) -> str:
    header = "| CTA | Clicked | Status | Detail contains | Observed en=... |"
    sep = "|---|---:|---:|---|---|"
    lines = [header, sep]
    for r in rows:
        cta = str(r.get("cta_text") or "").replace("\n", " ").strip()
        clicked = "yes" if r.get("clicked") else "no"
        status = str(r.get("status") or "")
        detail_contains = str(r.get("expected_detail_contains") or "").replace("\n", " ").strip()
        events = r.get("ga4_event_names") or []
        events_str = ", ".join([str(e) for e in events]) if events else ""
        lines.append(f"| {cta} | {clicked} | {status} | {detail_contains} | {events_str} |")
    return "\n".join(lines)


def _wrap_cell(s: str, width: int) -> List[str]:
    """
    Wrap a cell into multiple lines so we never truncate.
    Returns at least one line.
    """
    s = (s or "").replace("\r", " ").replace("\n", " ").strip()
    if width <= 0:
        return [""]
    if not s:
        return [""]
    # Manual word-wrap without importing textwrap (keep deps minimal).
    words = s.split(" ")
    lines: List[str] = []
    cur = ""
    for w in words:
        if not cur:
            cur = w
            continue
        if len(cur) + 1 + len(w) <= width:
            cur = f"{cur} {w}"
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)

    # If we have any super-long token (no spaces), hard-split it.
    out: List[str] = []
    for line in lines:
        if len(line) <= width:
            out.append(line)
            continue
        start = 0
        while start < len(line):
            out.append(line[start : start + width])
            start += width
    return out or [""]


def _format_ascii_box_table(rows: List[Dict[str, Any]]) -> str:
    """
    Terminal-friendly boxed table (no deps).
    Uses fixed max widths with truncation.
    """
    cols = [
        ("CTA", "cta_text", 28),
        ("Clicked", "clicked", 7),
        ("Status", "status", 6),
        ("Detail contains", "expected_detail_contains", 22),
        ("Observed en=...", "ga4_event_names", 30),
    ]

    def cell_value(r: Dict[str, Any], key: str) -> str:
        v = r.get(key)
        if isinstance(v, bool):
            return "yes" if v else "no"
        if isinstance(v, list):
            return ", ".join([str(x) for x in v if str(x).strip()])
        return str(v or "")

    widths = []
    for title, _, maxw in cols:
        widths.append(min(maxw, max(len(title), 3)))

    def hline() -> str:
        return "+" + "+".join(["-" * (w + 2) for w in widths]) + "+"

    def row_lines(values: List[str]) -> List[str]:
        wrapped_cols: List[List[str]] = []
        for v, w in zip(values, widths):
            wrapped_cols.append(_wrap_cell(v, w))
        height = max(len(col) for col in wrapped_cols) if wrapped_cols else 1

        out_lines: List[str] = []
        for row_idx in range(height):
            parts = ["|"]
            for col_lines, w in zip(wrapped_cols, widths):
                cell = col_lines[row_idx] if row_idx < len(col_lines) else ""
                parts.append(" " + cell.ljust(w) + " ")
                parts.append("|")
            out_lines.append("".join(parts))
        return out_lines

    out = [hline(), *_format_ascii_box_table.__wrapped_header([c[0] for c in cols], widths), hline()]
    for r in rows or []:
        vals = [cell_value(r, c[1]) for c in cols]
        out.extend(row_lines(vals))
    out.append(hline())
    return "\n".join(out)


# Helper to format header as single-line boxed row (no wrap in titles).
def _ascii_header_lines(titles: List[str], widths: List[int]) -> List[str]:
    parts = ["|"]
    for t, w in zip(titles, widths):
        tt = (t or "")[:w]
        parts.append(" " + tt.ljust(w) + " ")
        parts.append("|")
    return ["".join(parts)]


# Monkey-patch friendly reference for header formatting used above.
_format_ascii_box_table.__wrapped_header = _ascii_header_lines


def _parse_expected_args(pairs: List[str]) -> Dict[str, List[str]]:
    """
    Parse --expect "CTA text=event1,event2" into dict.
    Matching is case-insensitive at runtime but we keep originals for display.
    """
    out: Dict[str, List[str]] = {}
    for raw in pairs or []:
        s = str(raw or "").strip()
        if not s or "=" not in s:
            continue
        left, right = s.split("=", 1)
        cta_text = left.strip()
        if not cta_text:
            continue
        events = [e.strip() for e in right.split(",")] if right else []
        events = [e for e in events if e]
        if events:
            out[cta_text] = events
    return out


async def _amain() -> int:
    args = _build_arg_parser().parse_args()
    headless = True if args.headless else False
    if args.headed:
        headless = False

    expected_map = _parse_expected_args(args.expect)
    expected_detail_map: Dict[str, str] = {}
    for raw in args.expect_detail or []:
        s = str(raw or "").strip()
        if not s or "=" not in s:
            continue
        left, right = s.split("=", 1)
        cta_text = left.strip()
        if not cta_text:
            continue
        expected_detail_map[cta_text] = str(right or "").strip()

    result = await run(
        url=args.url,
        headless=headless,
        max_ctas=max(1, int(args.max_ctas)),
        navigation_timeout_ms=max(5000, int(args.timeout_ms)),
        post_click_wait_ms=max(500, int(args.post_click_wait_ms)),
        hook_datalayer=not bool(args.no_datalayer_hook),
        expected_events_by_cta=expected_map,
        expected_detail_contains_by_cta=expected_detail_map,
        include_non_cta=bool(args.include_non_cta),
    )

    if args.print_table or args.table_only:
        rows = result.get("ctaSummary") or []
        if args.ascii_table:
            print(_format_ascii_box_table(rows))
        else:
            print(_format_markdown_table(rows))

    # Table-only mode: no JSON printing and no file writing.
    if args.table_only:
        return 0

    output = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"Wrote: {args.out}")
    elif args.print_json or not args.print_table:
        # Default to JSON only when not already printing the table,
        # or when user explicitly requests it.
        print(output)

    return 0


def main() -> int:
    try:
        return asyncio.run(_amain())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())