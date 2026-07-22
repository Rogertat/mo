"""Ground-truth capture of AEP Web SDK network calls per audit-wizard interaction.

Phase 2 of the AEP interaction-detection campaign (docs/AEP-Interaction-Detection-Progress.md).
Drives a HEADED browser on the live reference sites, performs each interaction exactly once,
and records what actually fires: AEP Edge calls (/ee .../v1/interact|collect), XDM eventTypes,
and relevant payload fields — plus an explicit record when an interaction's element does not
exist on the site. Results feed docs/aep-interaction-call-log/ (one file per sub-interaction).

Uses the same AEP signal definitions as the audit itself:
- URL predicate: util.aep_xdm_utils.is_aep_tracking_url
- sendBeacon Blob recovery: core.audit.sendbeacon_hook (alloy /collect bodies are invisible
  to Playwright otherwise)

Usage (from backend/, venv python):
    python scripts/capture_aep_ground_truth.py --site xerabank
    python scripts/capture_aep_ground_truth.py --site luma --only search,login
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from core.audit.sendbeacon_hook import SENDBEACON_CAPTURE_HOOK_SCRIPT  # noqa: E402
from util.aep_xdm_utils import is_aep_tracking_url  # noqa: E402

# alloy sends navigating-click events via fetch(..., {keepalive:true}) — Playwright returns
# post_data=None for those, and they bypass navigator.sendBeacon. Capture their bodies in-page.
FETCH_KEEPALIVE_HOOK_SCRIPT = """
(() => {
  if (window.__aepFetchPatched) return;
  window.__aepFetchPatched = true;
  window.__aepSendBeaconCapture = window.__aepSendBeaconCapture || [];
  try {
    var origFetch = window.fetch.bind(window);
    window.fetch = function(input, init) {
      try {
        var url = (typeof input === 'string') ? input : (input && input.url) || '';
        var body = init && init.body;
        if (url.indexOf('/ee/') !== -1 && typeof body === 'string') {
          window.__aepSendBeaconCapture.push({ url: String(url), body: body, t: Date.now() });
        }
      } catch (e) {}
      return origFetch(input, init);
    };
  } catch (e) {}
})();
"""

RUN_DATE = datetime.now().strftime("%Y-%m-%d")
OUTPUT_ROOT = BACKEND_DIR.parent / "logs" / "aep-interaction-tests" / RUN_DATE / "ground-truth"

XERABANK = "https://xerabankaep.xerago.com"
LUMA = "https://luma.enablementadobe.com"
# local HTTPS test bench (serve-https.py serving xerabank-Web-App/html on :8443, self-signed cert)
BENCH = "https://localhost:8443/interactions.html"

LOAD_SETTLE_MS = 4000       # wait after navigation before acting (page-view beacons land here)
ACTION_SETTLE_MS = 3500     # capture window after the interaction (matches audit's settle style)
CONSENT_TEXTS = ("Accept", "Accept All", "Agree", "I Agree", "Allow all", "OK")


@dataclass
class CaptureSpec:
    """One interaction to perform and record. Labels are EXACT audit-wizard UI labels."""

    category: str            # exact UI category label
    ui_label: str            # exact UI sub-interaction label
    key: str                 # registry filter key (stable file name)
    page: str                # page URL to load
    action: str              # action kind, see _perform_action
    selectors: List[str] = field(default_factory=list)   # tried in order, first visible wins
    params: Dict[str, Any] = field(default_factory=dict)  # action-specific extras
    setup: str = ""          # optional pre-action step: scroll_bottom | open_search | viewport_mobile
    notes: str = ""          # capture context worth keeping in the call log


@dataclass
class EdgeCall:
    url: str
    method: str
    status: Optional[int]
    transport: str           # fetch/xhr | sendBeacon
    when: str                # page_load | interaction
    event_types: List[str]
    web_interaction: Optional[Dict[str, Any]]
    web_page_details: Optional[Dict[str, Any]]


def _extract_xdm(body: str) -> Dict[str, Any]:
    """Pull eventTypes + webInteraction/webPageDetails from an Edge POST body."""
    out: Dict[str, Any] = {"event_types": [], "web_interaction": None, "web_page_details": None,
                           "body_sample": (body or "")[:400] or None}
    if not body:
        return out
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return out
    events = data.get("events") if isinstance(data, dict) else None
    if not isinstance(events, list):
        events = [data] if isinstance(data, dict) else []
    for ev in events:
        xdm = ev.get("xdm") if isinstance(ev, dict) else None
        if not isinstance(xdm, dict):
            xdm = ev if isinstance(ev, dict) and "eventType" in ev else None
        if not isinstance(xdm, dict):
            continue
        et = str(xdm.get("eventType") or "").strip()
        if et:
            out["event_types"].append(et)
        web = xdm.get("web") if isinstance(xdm.get("web"), dict) else {}
        if out["web_interaction"] is None and isinstance(web.get("webInteraction"), dict):
            out["web_interaction"] = web["webInteraction"]
        if out["web_page_details"] is None and isinstance(web.get("webPageDetails"), dict):
            out["web_page_details"] = web["webPageDetails"]
    return out


class EdgeRecorder:
    """Collects AEP Edge calls on a page, split into page-load vs interaction windows."""

    def __init__(self, page) -> None:
        self.page = page
        self.calls: List[Dict[str, Any]] = []
        self.t_action_start: Optional[float] = None
        page.on("request", self._on_request)
        page.on("response", self._on_response)
        self._statuses: Dict[str, int] = {}

    def _window(self) -> str:
        return "interaction" if self.t_action_start is not None else "page_load"

    def _on_request(self, request) -> None:
        try:
            if not is_aep_tracking_url(request.url):
                return
            body = request.post_data or ""
            xdm = _extract_xdm(body)
            self.calls.append(
                {
                    "url": request.url,
                    "method": request.method,
                    "status": None,
                    "transport": "fetch/xhr",
                    "when": self._window(),
                    **xdm,
                }
            )
        except Exception:
            pass

    def _on_response(self, response) -> None:
        try:
            if is_aep_tracking_url(response.url):
                self._statuses[response.url] = response.status
        except Exception:
            pass

    def mark_action_start(self) -> None:
        self.t_action_start = time.time()

    async def drain_send_beacons(self) -> None:
        """Merge sendBeacon-hook entries not already captured as fetch/xhr requests."""
        try:
            entries = await self.page.evaluate("window.__aepSendBeaconCapture || []")
        except Exception:
            entries = []
        t0_ms = (self.t_action_start or 0) * 1000
        for entry in entries or []:
            url = str(entry.get("url") or "")
            if not is_aep_tracking_url(url):
                continue
            xdm = _extract_xdm(str(entry.get("body") or ""))
            # A body-less Playwright capture of the same URL (fetch keepalive) gets backfilled
            # instead of duplicated.
            existing = next((c for c in self.calls
                             if c["url"] == url and not c["event_types"]), None)
            if existing is not None:
                if xdm["event_types"]:
                    existing.update(xdm)
                    existing["transport"] += "+in-page-hook"
                continue
            when = "interaction" if (self.t_action_start and entry.get("t", 0) >= t0_ms) else "page_load"
            self.calls.append(
                {
                    "url": url,
                    "method": "POST",
                    "status": None,
                    "transport": "sendBeacon",
                    "when": when,
                    **xdm,
                }
            )

    def finalize(self) -> List[Dict[str, Any]]:
        for call in self.calls:
            if call["status"] is None:
                call["status"] = self._statuses.get(call["url"])
        return self.calls


async def _dismiss_consent(page) -> None:
    for text in CONSENT_TEXTS:
        try:
            btn = page.locator(f"button:has-text('{text}')").first
            if await btn.is_visible(timeout=300):
                await btn.click(timeout=1500)
                await page.wait_for_timeout(400)
                return
        except Exception:
            continue


async def _first_visible(page, selectors: List[str]):
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if await locator.is_visible(timeout=800):
                return locator, selector
        except Exception:
            continue
    return None, None


async def _perform_action(page, spec: CaptureSpec, target) -> str:
    """Execute the interaction. Returns a short human description of what was done."""
    kind = spec.action
    if kind == "none":
        return "page load only (no interaction)"
    if kind == "click":
        await target.click(timeout=5000)
        return "clicked element"
    if kind == "hover":
        await target.hover(timeout=5000)
        await page.wait_for_timeout(1200)
        return "hovered element for 1.2s"
    if kind == "focus_type":
        await target.click(timeout=5000)
        await target.fill(str(spec.params.get("text", "test")), timeout=5000)
        return f"focused + typed '{spec.params.get('text', 'test')}'"
    if kind == "type_enter":
        await target.click(timeout=5000)
        await target.fill(str(spec.params.get("text", "test")), timeout=5000)
        await target.press("Enter")
        return f"typed '{spec.params.get('text', 'test')}' + Enter"
    if kind == "select_option":
        await target.select_option(index=int(spec.params.get("index", 1)), timeout=5000)
        return "selected option (index 1)"
    if kind == "fill_form_submit":
        for sel, value in (spec.params.get("fields") or {}).items():
            try:
                await page.locator(sel).first.fill(value, timeout=3000)
            except Exception:
                pass
        submit_sel = spec.params.get("submit") or "button[type='submit']"
        await page.locator(submit_sel).first.click(timeout=5000)
        return f"filled {len(spec.params.get('fields') or {})} field(s) + submit"
    if kind == "submit_empty":
        submit_sel = spec.params.get("submit") or "button[type='submit']"
        await page.locator(submit_sel).first.click(timeout=5000)
        return "submitted form empty (validation errors expected)"
    if kind == "scroll_sequence":
        # behavior:'instant' overrides css scroll-behavior:smooth — smooth animations
        # get cancelled by the next milestone jump and the page never reaches depth.
        await page.evaluate(
            "() => { document.documentElement.style.scrollBehavior = 'auto'; }"
        )
        for pct in (25, 50, 75, 90, 100):
            await page.evaluate(
                "p => window.scrollTo({top: document.body.scrollHeight * p / 100, behavior: 'instant'})",
                pct,
            )
            await page.wait_for_timeout(1800)
        return "scrolled 25/50/75/90/100% (instant) with 1.8s pauses"
    if kind == "scroll_horizontal":
        await target.evaluate("el => { el.scrollLeft += 300; }")
        await page.wait_for_timeout(800)
        return "scrolled element horizontally +300px"
    if kind == "scroll_container":
        await target.evaluate("el => { el.scrollTop += 400; }")
        await page.wait_for_timeout(1200)
        return "scrolled container vertically +400px"
    if kind == "upload":
        import tempfile

        tmp = Path(tempfile.gettempdir()) / "aep-ground-truth-upload.txt"
        tmp.write_text("ground truth upload fixture", encoding="utf-8")
        await target.set_input_files(str(tmp), timeout=5000)
        return "uploaded fixture file via set_input_files"
    if kind == "drag":
        box = await target.bounding_box()
        if not box:
            raise ValueError("drag target has no bounding box")
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        await page.mouse.move(x, y)
        await page.mouse.down()
        await page.mouse.move(
            x + int(spec.params.get("dx", 120)), y + int(spec.params.get("dy", 40)), steps=8
        )
        await page.mouse.up()
        return "dragged element with real mouse input"
    if kind == "long_press":
        box = await target.bounding_box()
        if not box:
            raise ValueError("long-press target has no bounding box")
        await page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        await page.mouse.down()
        await page.wait_for_timeout(int(spec.params.get("hold_ms", 900)))
        await page.mouse.up()
        return "long-pressed element (mouse down 900ms)"
    raise ValueError(f"unknown action kind: {kind}")


async def _run_spec(context, spec: CaptureSpec, out_dir: Path) -> Dict[str, Any]:
    page = await context.new_page()
    result: Dict[str, Any] = {
        "category": spec.category,
        "ui_label": spec.ui_label,
        "key": spec.key,
        "page": spec.page,
        "action": spec.action,
        "notes": spec.notes,
        "captured_at": datetime.now().isoformat(timespec="seconds"),
    }
    try:
        if spec.setup == "viewport_mobile":
            await page.set_viewport_size({"width": 390, "height": 844})
        recorder = EdgeRecorder(page)
        await page.goto(spec.page, wait_until="domcontentloaded", timeout=45000)
        await _dismiss_consent(page)
        await page.wait_for_timeout(LOAD_SETTLE_MS)

        if spec.setup == "scroll_bottom":
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(800)
        elif spec.setup == "open_search":
            opener, _ = await _first_visible(page, [".search-toggle", "[aria-label*='search' i]"])
            if opener:
                await opener.click(timeout=3000)
                await page.wait_for_timeout(600)
        elif spec.setup.startswith("click:"):
            for step_selector in spec.setup[len("click:"):].split(">>"):
                opener, _ = await _first_visible(page, [step_selector.strip()])
                if opener:
                    await opener.click(timeout=3000)
                    await page.wait_for_timeout(800)

        target, matched_selector = (None, None)
        if spec.action != "none" and spec.selectors:
            target, matched_selector = await _first_visible(page, spec.selectors)
            if target is None:
                result["outcome"] = "no-element"
                result["selectors_tried"] = spec.selectors
                await recorder.drain_send_beacons()
                result["calls"] = recorder.finalize()
                return result
        result["matched_selector"] = matched_selector

        recorder.mark_action_start()
        try:
            result["action_detail"] = await _perform_action(page, spec, target)
            result["outcome"] = "performed"
        except Exception as exc:
            result["outcome"] = "action-failed"
            result["error"] = str(exc)[:300]

        await page.wait_for_timeout(ACTION_SETTLE_MS)
        await recorder.drain_send_beacons()
        result["calls"] = recorder.finalize()
        result["final_url"] = page.url
        try:
            await page.screenshot(path=str(out_dir / f"{spec.key}.png"), full_page=False)
        except Exception:
            pass
    except Exception as exc:
        result["outcome"] = "page-error"
        result["error"] = str(exc)[:300]
        result.setdefault("calls", [])
    finally:
        try:
            await page.close()
        except Exception:
            pass
    return result


# --------------------------------------------------------------------------------------
# Manifests — exact UI labels; selectors written for the LIVE sites as inspected 2026-07-12
# --------------------------------------------------------------------------------------

def xerabank_specs() -> List[CaptureSpec]:
    index, contact = f"{XERABANK}/index.html", f"{XERABANK}/contact.html"
    return [
        CaptureSpec("Page Lifecycle Interactions", "Page Load", "page_load", index, "none"),
        # Click Interactions
        CaptureSpec("Click Interactions", "Button click", "button_click", index, "click",
                    [".hero a.btn", ".hero .btn", "a.btn-primary", "a[class*='btn']",
                     "main button:not([class*='toggle'])"]),
        CaptureSpec("Click Interactions", "Text link click", "text_link", index, "click",
                    ["footer a[href$='.html']", "main p a", "footer a"]),
        CaptureSpec("Click Interactions", "Logo/Home click", "logo_home", index, "click",
                    ["header [class*='logo'] a", "a[class*='logo']", "header a[href*='index']"]),
        CaptureSpec("Click Interactions", "Click to phone", "click_phone", contact, "click",
                    ["a[href^='tel:']"]),
        CaptureSpec("Click Interactions", "Click to WhatsApp", "click_whatsapp", contact, "click",
                    ["a[href*='wa.me']", "a[href*='whatsapp']"]),
        CaptureSpec("Click Interactions", "Click to top", "click_to_top", index, "click",
                    [".back-to-top", "[class*='back-to-top']", "[class*='scroll-top']"],
                    setup="scroll_bottom"),
        CaptureSpec("Click Interactions", "Card click", "card_click", index, "click",
                    ["[class*='card'] a", ".card a", "article a"]),
        CaptureSpec("Click Interactions", "Image click", "image_click", index, "click",
                    ["a:has(img)"]),
        # Hover Interactions
        CaptureSpec("Hover Interactions", "Hover highlight", "hover", index, "hover",
                    [".main-nav > li > a", "nav a", "header a"]),
        CaptureSpec("Hover Interactions", "Hover animation", "hover_animation", index, "hover",
                    ["[class*='hover-animate']", "[class*='animate']"]),
        CaptureSpec("Hover Interactions", "Hover tooltip", "hover_tooltip", index, "hover",
                    ["[data-tooltip]", "[data-bs-toggle='tooltip']"]),
        CaptureSpec("Hover Interactions", "Hover dropdown", "hover_dropdown", index, "hover",
                    [".nav-dropdown-toggle", "[aria-haspopup='true']"]),
        CaptureSpec("Hover Interactions", "Hover zoom", "hover_zoom", index, "hover",
                    ["[class*='zoom']"]),
        # Scroll Interactions
        CaptureSpec("Scroll Interactions", "Vertical scroll", "scroll", index, "scroll_sequence"),
        CaptureSpec("Scroll Interactions", "Horizontal scroll", "horizontal_scroll", index,
                    "scroll_horizontal", ["[class*='carousel']", ".carousel-inner"]),
        CaptureSpec("Scroll Interactions", "Infinite scroll", "infinite_scroll", index, "click",
                    ["[data-infinite]", "[class*='infinite']"]),
        CaptureSpec("Scroll Interactions", "Sticky scroll", "sticky_scroll", index, "click",
                    ["[class*='sticky']:not(header)"]),
        CaptureSpec("Scroll Interactions", "Scroll reveal animation", "scroll_reveal_animation",
                    index, "click", ["[data-aos]", "[class*='reveal']"]),
        CaptureSpec("Scroll Interactions", "Parallax scroll", "parallax_scroll", index, "click",
                    ["[class*='parallax']"]),
        # Input Interactions
        CaptureSpec("Input Interactions", "Text input", "text_input", contact, "focus_type",
                    ["#contactForm input[type='text']", "#name", "input[type='text']"],
                    params={"text": "Ground Truth"}),
        CaptureSpec("Input Interactions", "Search input", "search", index, "type_enter",
                    ["input[type='search']"], params={"text": "savings"}, setup="open_search"),
        CaptureSpec("Input Interactions", "Form", "form", contact, "fill_form_submit",
                    ["#contactForm"],
                    params={"fields": {"#contactForm input[type='text']": "Ground Truth",
                                       "#contactForm input[type='email']": "groundtruth@example.com",
                                       "#contactForm textarea": "Phase 2 ground-truth capture test message."},
                            "submit": "#contactForm button[type='submit']"},
                    notes="contact form has action='#' + novalidate — JS-handled, no navigation"),
        CaptureSpec("Input Interactions", "Checkbox selection", "checkbox_selection", contact,
                    "click", ["input[type='checkbox']"]),
        CaptureSpec("Input Interactions", "Radio button selection", "radio_button_selection",
                    contact, "click", ["input[type='radio']"]),
        CaptureSpec("Input Interactions", "Date picker", "date_picker", contact, "focus_type",
                    ["input[type='date']"], params={"text": "2026-07-12"}),
        CaptureSpec("Input Interactions", "File upload", "file_upload", contact, "click",
                    ["input[type='file']"]),
        CaptureSpec("Input Interactions", "OTP input", "otp_input", contact, "focus_type",
                    ["input[autocomplete='one-time-code']", "input[inputmode='numeric'][maxlength='1']"],
                    params={"text": "1"}),
        # Selection Interactions
        CaptureSpec("Selection Interactions", "Dropdown menus", "dropdown", contact,
                    "select_option", ["#subject", "select"]),
        CaptureSpec("Selection Interactions", "Multi-select dropdown", "multi_select_dropdown",
                    contact, "click", ["select[multiple]", "[aria-multiselectable='true']"]),
        CaptureSpec("Selection Interactions", "Tabs", "tabs", index, "click",
                    ["[role='tab']", "[data-tab]"]),
        CaptureSpec("Selection Interactions", "Filters", "filters", index, "click",
                    ["[data-filter]", "[aria-pressed]"]),
        CaptureSpec("Selection Interactions", "Sort selection", "sort_selection", index, "click",
                    ["select[aria-label*='sort' i]", "[class*='sort'] select"]),
        CaptureSpec("Selection Interactions", "Category selection", "category_selection", index,
                    "click", ["[data-category]", "[class*='category'] a"]),
        CaptureSpec("Selection Interactions", "Location selection", "location", contact,
                    "fill_form_submit", ["#branchSearchForm"],
                    params={"fields": {"#branchSearchForm input": "Chennai"},
                            "submit": "#branchSearchForm button[type='submit']"},
                    notes="branch search form used as the site's location feature"),
        # Popup & Overlay Interactions
        CaptureSpec("Popup & Overlay Interactions", "Pop up interaction", "popup", index, "click",
                    ["[data-popup]", "[class*='popup'] a", "[class*='popup'] button"]),
        CaptureSpec("Popup & Overlay Interactions", "Modal interaction", "modal_interaction", index,
                    "click", ["[data-modal]", "[data-bs-toggle='modal']", "[data-dialog]"]),
        CaptureSpec("Popup & Overlay Interactions", "Alert popup", "alert_popup", index, "click",
                    ["[role='alertdialog'] button", "[class*='alert'] button"]),
        CaptureSpec("Popup & Overlay Interactions", "Tooltip", "tooltip", index, "hover",
                    ["[role='tooltip']", "[data-tooltip]"]),
        CaptureSpec("Popup & Overlay Interactions", "Side drawer", "side_drawer", index, "click",
                    ["[class*='drawer']", "[class*='offcanvas']"]),
        CaptureSpec("Popup & Overlay Interactions", "Full-screen overlay", "fullscreen_overlay",
                    index, "click", [".search-toggle"],
                    notes="the site's search opener shows a full-screen search overlay"),
        # Navigation Interactions
        CaptureSpec("Navigation Interactions", "Menu navigation", "menu_navigation", index, "click",
                    [".main-nav a[href='about.html']", ".main-nav > li > a", "nav a[href$='.html']"]),
        CaptureSpec("Navigation Interactions", "Hamburger menu", "hamburger_menu", index, "click",
                    [".mobile-toggle", "[class*='hamburger']"], setup="viewport_mobile"),
        CaptureSpec("Navigation Interactions", "Breadcrumb navigation", "breadcrumb_navigation",
                    index, "click", ["[class*='breadcrumb'] a", "nav[aria-label='breadcrumb'] a"]),
        CaptureSpec("Navigation Interactions", "Pagination", "pagination", index, "click",
                    ["[class*='pagination'] a", "[aria-label='pagination'] a"]),
        CaptureSpec("Navigation Interactions", "Sidebar navigation", "sidebar_navigation", index,
                    "click", ["aside a", "[class*='sidebar'] a"]),
        CaptureSpec("Navigation Interactions", "Anchor link navigation", "anchor_link_navigation",
                    index, "click", ["a[href^='#']:not([href='#'])"]),
        # Gesture Interactions (element presence check — desktop site, expected absent)
        CaptureSpec("Gesture Interactions", "Swipe", "swipe", index, "click",
                    [".swiper", "[class*='swipe']"]),
        CaptureSpec("Gesture Interactions", "Drag and drop", "drag_and_drop", index, "click",
                    ["[draggable='true']"]),
        CaptureSpec("Gesture Interactions", "Pinch zoom", "pinch_zoom", index, "click",
                    ["[class*='pinch']", ".leaflet-container"]),
        CaptureSpec("Gesture Interactions", "Pull to refresh", "pull_to_refresh", index, "click",
                    ["[class*='pull-to-refresh']", "[data-pull-refresh]"]),
        CaptureSpec("Gesture Interactions", "Long press", "long_press", index, "click",
                    ["[data-long-press]", "[class*='long-press']"]),
        # Media Interactions
        CaptureSpec("Media Interactions", "Hero banner interaction", "hero_banner", index, "click",
                    [".hero a", "[class*='hero'] a", "[class*='banner'] a"]),
        CaptureSpec("Media Interactions", "Carousel/slider", "carousel_slider", index, "click",
                    ["[class*='carousel'] [class*='next']", ".carousel-control-next",
                     "[data-slide='next']", "[aria-label='Next']"]),
        CaptureSpec("Media Interactions", "Video play/pause", "video_play_pause", index, "click",
                    ["video", "iframe[src*='youtube']", "[class*='video-player']"]),
        CaptureSpec("Media Interactions", "Image zoom", "image_zoom", index, "click",
                    ["[data-zoom]", "[class*='image-zoom']"]),
        CaptureSpec("Media Interactions", "Lightbox interaction", "lightbox_interaction", index,
                    "click", ["[data-lightbox]", "a[rel='lightbox']", ".lightbox"]),
        CaptureSpec("Media Interactions", "Gallery interaction", "gallery_interaction", index,
                    "click", [".gallery a", ".gallery img", "[data-gallery] a"]),
        # Feedback Interactions
        CaptureSpec("Feedback Interactions", "Loading indicators", "loading_indicators", index,
                    "click", [".spinner", ".loader", "[aria-busy='true']"]),
        CaptureSpec("Feedback Interactions", "Progress bars", "progress_bars", index, "click",
                    ["progress", "[role='progressbar']"]),
        CaptureSpec("Feedback Interactions", "Success messages", "success_messages", contact,
                    "fill_form_submit", ["#contactForm"],
                    params={"fields": {"#contactForm input[type='text']": "Ground Truth",
                                       "#contactForm input[type='email']": "groundtruth@example.com",
                                       "#contactForm textarea": "Success-message ground-truth capture."},
                            "submit": "#contactForm button[type='submit']"},
                    notes="valid submit — success feedback expected"),
        CaptureSpec("Feedback Interactions", "Error messages", "error_messages", contact,
                    "submit_empty", ["#contactForm"],
                    params={"submit": "#contactForm button[type='submit']"},
                    notes="empty submit on novalidate form — JS validation errors expected"),
        CaptureSpec("Feedback Interactions", "Toast notifications", "toast_notifications", index,
                    "fill_form_submit", ["#newsletterForm"],
                    params={"fields": {"#newsletterForm input[type='email']": "groundtruth@example.com"},
                            "submit": "#newsletterForm button[type='submit']"},
                    notes="newsletter submit — toast expected"),
        CaptureSpec("Feedback Interactions", "Confirmation dialogs", "confirmation_dialogs", index,
                    "click", ["[role='alertdialog']", "dialog[open]", "[class*='confirm']"]),
        # Authentication Interactions (expected absent on xerabank live pages)
        CaptureSpec("Authentication Interactions", "Login", "login", index, "click",
                    ["form:has(input[type='password'])", "a[href*='login']"]),
        CaptureSpec("Authentication Interactions", "Signup", "signup", index, "click",
                    ["a[href*='signup']", "a[href*='register']"]),
        CaptureSpec("Authentication Interactions", "Password toggle", "password_toggle", index,
                    "click", ["[class*='password-toggle']", "button[aria-label*='password' i]"]),
        CaptureSpec("Authentication Interactions", "OTP verification", "otp_verification", index,
                    "click", ["input[autocomplete='one-time-code']"]),
        CaptureSpec("Authentication Interactions", "Forgot password", "forgot_password", index,
                    "click", ["a[href*='forgot']"]),
        CaptureSpec("Authentication Interactions", "Social login", "social_login", index, "click",
                    ["[class*='social-login']", "a[href*='oauth']"]),
    ]


def luma_specs() -> List[CaptureSpec]:
    home = f"{LUMA}/"
    return [
        CaptureSpec("Page Lifecycle Interactions", "Page Load", "page_load", home, "none"),
        CaptureSpec("Click Interactions", "Button click", "button_click", home, "click",
                    ["a.btn", "main button:not([type='submit'])", ".btn"]),
        CaptureSpec("Click Interactions", "Text link click", "text_link", home, "click",
                    ["footer a", "main p a"]),
        CaptureSpec("Click Interactions", "Logo/Home click", "logo_home", home, "click",
                    ["header [class*='logo'] a", "a[class*='logo']", "header a"]),
        CaptureSpec("Hover Interactions", "Hover highlight", "hover", home, "hover", ["nav a"]),
        CaptureSpec("Scroll Interactions", "Vertical scroll", "scroll", home, "scroll_sequence"),
        CaptureSpec("Input Interactions", "Search input", "search", home, "type_enter",
                    ["input[placeholder*='Search' i]", "input[type='search']"],
                    params={"text": "shirt"}),
        CaptureSpec("Input Interactions", "Form", "form", home, "fill_form_submit",
                    ["#newsletterForm"],
                    params={"fields": {"#newsletterForm input[type='email']": "groundtruth@example.com"},
                            "submit": "#newsletterForm button[type='submit']"}),
        CaptureSpec("Selection Interactions", "Tabs", "tabs", home, "click",
                    ["button.auth-tab[data-tab='register']", "button.auth-tab", "[role='tab']"], setup="click:#signInLink"),
        CaptureSpec("Navigation Interactions", "Menu navigation", "menu_navigation", home, "click",
                    ["nav a"]),
        CaptureSpec("Media Interactions", "Video play/pause", "video_play_pause", home, "click",
                    ["iframe[src*='youtube']", "video"],
                    notes="cross-origin YouTube iframe — host-page alloy cannot see in-player clicks"),
        CaptureSpec("Media Interactions", "Carousel/slider", "carousel_slider", home, "click",
                    ["[class*='carousel'] [class*='next']", "[aria-label='Next']"]),
        CaptureSpec("Authentication Interactions", "Login", "login", home, "fill_form_submit",
                    ["#loginForm"],
                    params={"fields": {"#loginForm input[type='email']": "groundtruth@example.com",
                                       "#loginForm input[type='password']": "wrong-password-123"},
                            "submit": "#loginForm button[type='submit']"},
                    notes="dummy credentials; failed-login path is the ground truth", setup="click:#signInLink"),
        CaptureSpec("Authentication Interactions", "Signup", "signup", home, "focus_type",
                    ["#registrationForm input[type='email']", "#registrationForm input"],
                    params={"text": "groundtruth@example.com"},
                    notes="focus+type only — deliberately NOT submitted (no junk registrations)", setup="click:#signInLink>>button.auth-tab[data-tab='register']"),
        CaptureSpec("Authentication Interactions", "Password toggle", "password_toggle", home,
                    "click", ["[class*='password-toggle']", "button[aria-label*='password' i]"], setup="click:#signInLink"),
        CaptureSpec("Authentication Interactions", "Forgot password", "forgot_password", home,
                    "click", ["a[href*='forgot']", "a:has-text('Forgot')"], setup="click:#signInLink"),
    ]


def bench_specs() -> List[CaptureSpec]:
    """Local HTTPS bench — element-present captures for keys absent on the live pages.

    Selectors taken from the bench's actual markup (inspected 2026-07-12)."""
    b = BENCH
    return [
        # Hover Interactions (no dedicated animation/zoom elements on the bench — absence check)
        CaptureSpec("Hover Interactions", "Hover animation", "hover_animation", b, "hover",
                    ["[class*='hover-animate']", "[class*='animate']"]),
        CaptureSpec("Hover Interactions", "Hover tooltip", "hover_tooltip", b, "hover",
                    ["[data-tooltip]", "[data-bs-toggle='tooltip']"]),
        CaptureSpec("Hover Interactions", "Hover zoom", "hover_zoom", b, "hover",
                    ["[class*='zoom']"]),
        # Scroll Interactions
        CaptureSpec("Scroll Interactions", "Horizontal scroll", "horizontal_scroll", b,
                    "scroll_horizontal", ["#ix-hstrip"]),
        CaptureSpec("Scroll Interactions", "Infinite scroll", "infinite_scroll", b,
                    "scroll_container", ["#ix-inf"]),
        CaptureSpec("Scroll Interactions", "Sticky scroll", "sticky_scroll", b,
                    "scroll_sequence", ["#ix-sticky-note"],
                    notes="page scroll past the sticky note (#ix-sticky-note)"),
        CaptureSpec("Scroll Interactions", "Scroll reveal animation", "scroll_reveal_animation",
                    b, "scroll_sequence", ["[data-aos]", "[class*='reveal']"],
                    notes="page scroll to trigger reveal animations"),
        CaptureSpec("Scroll Interactions", "Parallax scroll", "parallax_scroll", b,
                    "scroll_sequence", ["#ix-parallax"],
                    notes="page scroll across the parallax section"),
        # Input Interactions
        CaptureSpec("Input Interactions", "Text input", "text_input", b, "focus_type",
                    ["#ixTextInput"], params={"text": "Ground Truth"}),
        CaptureSpec("Input Interactions", "Checkbox selection", "checkbox_selection", b, "click",
                    ["#ixChkSms"]),
        CaptureSpec("Input Interactions", "Radio button selection", "radio_button_selection", b,
                    "click", ["#ixRadioMonthly"]),
        CaptureSpec("Input Interactions", "Date picker", "date_picker", b, "focus_type",
                    ["#ixDatePicker"], params={"text": "2026-07-12"}),
        CaptureSpec("Input Interactions", "File upload", "file_upload", b, "upload",
                    ["#ixFileUpload"]),
        CaptureSpec("Input Interactions", "OTP input", "otp_input", b, "focus_type",
                    ["#ixOtp1"], params={"text": "1"}),
        # Selection Interactions
        CaptureSpec("Selection Interactions", "Multi-select dropdown", "multi_select_dropdown",
                    b, "select_option", ["#ixMultiSelect"]),
        CaptureSpec("Selection Interactions", "Tabs", "tabs", b, "click", ["#ixTabCards"]),
        CaptureSpec("Selection Interactions", "Filters", "filters", b, "click", [".ix-chip"]),
        CaptureSpec("Selection Interactions", "Sort selection", "sort_selection", b,
                    "select_option", ["#ixSort"]),
        CaptureSpec("Selection Interactions", "Category selection", "category_selection", b,
                    "click", [".ix-category"]),
        # Popup & Overlay Interactions
        CaptureSpec("Popup & Overlay Interactions", "Pop up interaction", "popup", b, "click",
                    ["#ixPromoOpen"]),
        CaptureSpec("Popup & Overlay Interactions", "Modal interaction", "modal_interaction", b,
                    "click", ["#ixModalOpen"]),
        CaptureSpec("Popup & Overlay Interactions", "Alert popup", "alert_popup", b, "click",
                    ["#ixAlertOpen"]),
        CaptureSpec("Popup & Overlay Interactions", "Tooltip", "tooltip", b, "click",
                    ["#ixTipBtn"]),
        CaptureSpec("Popup & Overlay Interactions", "Side drawer", "side_drawer", b, "click",
                    ["#ixDrawerOpen"]),
        CaptureSpec("Popup & Overlay Interactions", "Full-screen overlay", "fullscreen_overlay",
                    b, "click", ["#ixOverlayOpen"]),
        # Navigation Interactions
        CaptureSpec("Navigation Interactions", "Hamburger menu", "hamburger_menu", b, "click",
                    [".ix-hamburger", "[class*='hamburger']"], setup="viewport_mobile"),
        CaptureSpec("Navigation Interactions", "Breadcrumb navigation", "breadcrumb_navigation",
                    b, "click", ["[class*='breadcrumb'] a", "nav[aria-label='breadcrumb'] a"]),
        CaptureSpec("Navigation Interactions", "Pagination", "pagination", b, "click",
                    [".page-link"]),
        CaptureSpec("Navigation Interactions", "Sidebar navigation", "sidebar_navigation", b,
                    "click", ["aside a", "[class*='sidebar'] a"]),
        CaptureSpec("Navigation Interactions", "Anchor link navigation", "anchor_link_navigation",
                    b, "click", ["a[href^='#ix']", ".main-nav a[href^='#']"]),
        # Gesture Interactions (bench provides button-driven simulators + real draggables)
        CaptureSpec("Gesture Interactions", "Swipe", "swipe", b, "click", ["#ix-swipe-next"],
                    notes="bench simulates swipe via next/prev controls"),
        CaptureSpec("Gesture Interactions", "Drag and drop", "drag_and_drop", b, "drag",
                    [".ix-chip-tray .ix-chip", "#ix-chip-tray [draggable='true']", "[draggable='true']"],
                    params={"dx": 160, "dy": 60}),
        CaptureSpec("Gesture Interactions", "Pinch zoom", "pinch_zoom", b, "click",
                    ["#ix-pinch-plus"], notes="bench simulates pinch via +/- controls"),
        CaptureSpec("Gesture Interactions", "Pull to refresh", "pull_to_refresh", b, "click",
                    ["#ix-ptr-btn"]),
        CaptureSpec("Gesture Interactions", "Long press", "long_press", b, "long_press",
                    ["#ix-hold-btn"]),
        # Media Interactions
        CaptureSpec("Media Interactions", "Carousel/slider", "carousel_slider", b, "click",
                    ["#ixCarNext"]),
        CaptureSpec("Media Interactions", "Video play/pause", "video_play_pause", b, "click",
                    ["#ixVideoBtn", "#ixVideo"]),
        CaptureSpec("Media Interactions", "Image zoom", "image_zoom", b, "click",
                    ["[data-zoom]", "[class*='image-zoom']"]),
        CaptureSpec("Media Interactions", "Lightbox interaction", "lightbox_interaction", b,
                    "click", [".ix-media-thumb"]),
        CaptureSpec("Media Interactions", "Gallery interaction", "gallery_interaction", b,
                    "click", [".gallery a", "[data-gallery] a", ".ix-media-thumb"]),
        # Feedback Interactions
        CaptureSpec("Feedback Interactions", "Loading indicators", "loading_indicators", b,
                    "click", ["#ixEligBtn"], notes="button triggers the loading spinner"),
        CaptureSpec("Feedback Interactions", "Progress bars", "progress_bars", b, "click",
                    ["#ixTransferBtn"], notes="button drives #ixProgress"),
        CaptureSpec("Feedback Interactions", "Success messages", "success_messages", b, "click",
                    ["#ixSaveBtn"]),
        CaptureSpec("Feedback Interactions", "Error messages", "error_messages", b, "click",
                    ["#ixPayBtn"]),
        CaptureSpec("Feedback Interactions", "Toast notifications", "toast_notifications", b,
                    "click", ["#ixToastBtn"]),
        CaptureSpec("Feedback Interactions", "Confirmation dialogs", "confirmation_dialogs", b,
                    "click", ["#ixConfirmYes"], setup="click:#ixCloseBtn",
                    notes="open the confirm dialog via #ixCloseBtn, then click Yes"),
        # Authentication Interactions
        CaptureSpec("Authentication Interactions", "Login", "login", b, "fill_form_submit",
                    ["#ixLoginForm"],
                    params={"fields": {"#ixLoginCustId": "groundtruth",
                                       "#ixLoginPassword": "dummy-password-123"},
                            "submit": "#ixLoginForm button[type='submit']"},
                    notes="our own bench — dummy credentials safe"),
        CaptureSpec("Authentication Interactions", "Signup", "signup", b, "focus_type",
                    ["#ixSignupEmail"], params={"text": "groundtruth@example.com"}),
        CaptureSpec("Authentication Interactions", "Password toggle", "password_toggle", b,
                    "click", ["#ixPwdToggle"]),
        CaptureSpec("Authentication Interactions", "OTP verification", "otp_verification", b,
                    "focus_type", [".ix-otp"], params={"text": "1"}),
        CaptureSpec("Authentication Interactions", "Forgot password", "forgot_password", b,
                    "click", ["#ixForgotLink"]),
        CaptureSpec("Authentication Interactions", "Social login", "social_login", b, "click",
                    [".ix-social-btn"]),
        # Click Interactions — card variant exists on the bench
        CaptureSpec("Click Interactions", "Card click", "card_click", b, "click",
                    [".ix-card a", ".ix-card"]),
    ]


SITES = {"xerabank": xerabank_specs, "luma": luma_specs, "bench": bench_specs}


async def run(site: str, only: Optional[List[str]]) -> None:
    from playwright.async_api import async_playwright

    specs = SITES[site]()
    if only:
        wanted = {k.strip() for k in only}
        specs = [s for s in specs if s.key in wanted]
    site_root = OUTPUT_ROOT / site
    summary: List[Dict[str, Any]] = []

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport={"width": 1440, "height": 900},
            ignore_https_errors=True,  # local bench serves a self-signed cert
        )
        # never load third-party pages during captures (bench WhatsApp/social opens real tabs)
        from scripts.live_check_aep_detection import install_external_nav_guard  # noqa: E402
        await install_external_nav_guard(context)
        await context.add_init_script(SENDBEACON_CAPTURE_HOOK_SCRIPT)
        await context.add_init_script(FETCH_KEEPALIVE_HOOK_SCRIPT)
        for i, spec in enumerate(specs, 1):
            cat_slug = re.sub(r"[^a-z0-9]+", "-", spec.category.lower()).strip("-")
            out_dir = site_root / cat_slug
            out_dir.mkdir(parents=True, exist_ok=True)
            print(f"[{i:>2}/{len(specs)}] {spec.category} -> {spec.ui_label} ... ", end="", flush=True)
            result = await _run_spec(context, spec, out_dir)
            n_int = sum(1 for c in result.get("calls", []) if c["when"] == "interaction")
            ets = sorted({et for c in result.get("calls", []) if c["when"] == "interaction"
                          for et in c.get("event_types", [])})
            print(f"{result.get('outcome')} | interaction-window Edge calls: {n_int} {ets or ''}")
            (out_dir / f"{spec.key}.json").write_text(
                json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
            summary.append({"category": spec.category, "ui_label": spec.ui_label, "key": spec.key,
                            "outcome": result.get("outcome"), "interaction_calls": n_int,
                            "event_types": ets})
        await browser.close()

    site_root.mkdir(parents=True, exist_ok=True)
    (site_root / "_summary.json").write_text(
        json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\nDone. {len(summary)} captures -> {site_root}")


def main() -> None:
    if sys.stdout and hasattr(sys.stdout, "buffer"):
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", choices=[*SITES, "all"], required=True)
    parser.add_argument("--only", help="comma-separated registry keys to capture")
    args = parser.parse_args()
    only = args.only.split(",") if args.only else None
    for site in (list(SITES) if args.site == "all" else [args.site]):
        asyncio.run(run(site, only))


if __name__ == "__main__":
    main()
