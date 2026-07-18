#!/usr/bin/env python3
"""
Launch (Adobe Analytics) audit engine + shared AdvancedAnalyticsAuditEngine base.

GTM/GA4 entry point is ``core.audit.engines.gtm.GtmAuditEngine`` (Phase 3.5).
Platform re-exports: ``core.platform.launch.audit_adapter``.
"""

import asyncio
import json
import logging
import os
import re
import random
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, Tuple
from urllib.parse import parse_qs, urlparse, unquote, urljoin
from uuid import uuid4
from sqlalchemy.orm import Session
from playwright.async_api import async_playwright, Page, Browser, BrowserContext
from core.audit.logger import AuditLogger
from core.audit.interaction_scope import (
    GATE_FORM_TRACKING,
    filter_out_of_scope_interaction_scenarios,
    form_tracking_enabled,
    full_cta_tracking_enabled,
    infrastructure_enabled,
    interaction_probes_enabled,
    internal_search_enabled,
    scope_includes_gate,
    scroll_depth_enabled,
    should_emit_click_tracking_scenario,
    should_emit_scroll_tracking_scenario,
)
from core.audit.infrastructure_scenarios import filter_out_infrastructure_scenarios
from core.platform.launch.analytics_beacon import (
    BEACON_KIND_INTERACTION,
    BEACON_KIND_PAGE_VIEW,
    build_structured_beacon_record,
    classify_ss_beacon,
)
from core.platform.launch.library_registry import is_launch_script_url
from core.browser.audit_browser import (
    get_chromium_launch_args,
    get_cta_audit_timing,
    new_audit_browser_context,
)
from core.interaction.cta_placement import (
    cta_placement_display_label,
    read_cta_placement,
)

logger = logging.getLogger(__name__)

# GA4 / GTM detection constants
# GA4 hits can go to regional hosts like region1.google-analytics.com and can use
# /collect (v=2), /g/collect, or /mp/collect
GA4_HOSTS_EXACT = {"www.google-analytics.com", "analytics.google.com"}
# Some sites send GA4 /g/collect through google.com (still GA4 payloads).
GA4_HOST_SUFFIXES = ("google-analytics.com", "g.doubleclick.net", "google.com")
GA4_PATHS = {"/collect", "/g/collect", "/mp/collect"}
BUSINESS_EVENTS = {"purchase", "add_to_cart", "form_submit"}

from core.platform.gtm.ga4_collect_utils import (
    GA4_CTA_LINK_PROOF_EVENT_NAMES as _GA4_CTA_LINK_PROOF_IMPORTED,
    is_ga4_baseline_event_name as _is_non_cta_baseline_ga4_event_name,
    is_ga4_click_proof_event_name as is_ga4_cta_click_proof_event_name,
    normalize_ga4_event_name as _normalize_ga4_cta_event_name,
)

GA4_CTA_LINK_PROOF_EVENT_NAMES = _GA4_CTA_LINK_PROOF_IMPORTED

GA4_CTA_BASELINE_EVENT_NAMES = frozenset({
    "scroll",
    "page_view",
    "page_scroll",
    "user_engagement",
    "scroll_depth",
    "scrolldepth",
    "scroll depth",
    "percent_scrolled",
    "percentage_scrolled",
})


def _extract_rsids_from_ss_beacon_url(url: str) -> List[str]:
    """Parse report suite id(s) from an Adobe Analytics /b/ss/ beacon URL."""
    match = re.search(r"/b/ss/([^/]+)/", url or "")
    if not match:
        return []
    return [part.strip() for part in match.group(1).split(",") if part.strip()]


def _extract_pagenames_from_ss_beacon_url(url: str) -> List[str]:
    """Best-effort PageName extraction from beacon query parameters."""
    names: List[str] = []
    for key in ("pageName", "gn"):
        match = re.search(rf"{key}=([^&]+)", url or "")
        if match:
            value = unquote(match.group(1)).strip()
            if value:
                names.append(value)
    return names


def is_ga4_cta_preferred_click_style_event_name(norm_name: str) -> bool:
    """
    True for recommended button-click GA4 event names (contains click or standard actions).
    Link-style names like custom_link are proof of tracking but not preferred naming.
    Bare Enhanced Measurement ``click`` (auto outbound) is Mis-Track, not Accurate.
    """
    if not norm_name or _is_non_cta_baseline_ga4_event_name(norm_name):
        return False
    if norm_name in ("file_download", "form_submit", "generate_lead"):
        return True
    if norm_name in {"click", "outbound_link", "exit_link", "external_link", "outbound", "exit"}:
        return False
    return "click" in norm_name or norm_name.endswith("_click")


def is_ga4_cta_link_style_event_name(norm_name: str) -> bool:
    """True when CTA tracking fired with link-style naming (e.g. custom_link), not click-style."""
    if not is_ga4_cta_click_proof_event_name(norm_name):
        return False
    return not is_ga4_cta_preferred_click_style_event_name(norm_name)


def ga4_cta_proof_tracking_status(norm_name: str) -> Optional[str]:
    """
    Audit status when a GA4 event proves CTA activity.
    PASS = Accurate (click-style); WARN = Mistracked (link-style e.g. custom_link); None = not proof.
    """
    if not is_ga4_cta_click_proof_event_name(norm_name):
        return None
    if is_ga4_cta_preferred_click_style_event_name(norm_name):
        return "PASS"
    return "WARN"

# Card/listing context for CTAs that share the same label (e.g. many "Book Appointment" buttons).
_CTA_CARD_CONTEXT_JS = """(el) => {
  const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
  const lower = (t) => clean(t).toLowerCase();
  const buttonText = lower(clean(el.innerText || el.textContent || ''));

  const isButtonLikeLabel = (t) => {
    const s = lower(t);
    if (!s || s.length < 3) return true;
    const ctaPhrases = [
      'book appointment', 'book now', 'book a', 'read more', 'learn more', 'view more',
      'contact us', 'contact', 'schedule', 'get started', 'submit', 'ok', 'cancel', 'apply now'
    ];
    return ctaPhrases.some((p) => s === p || s.startsWith(p + ' '));
  };

  const looksLikeName = (t) => {
    const s = clean(t);
    if (!s || s.length < 4 || s.length > 120) return false;
    if (isButtonLikeLabel(s)) return false;
    if (/^(dr\\.?|prof\\.?|mr\\.?|mrs\\.?|ms\\.?)\\s+/i.test(s)) return true;
    if (/\\b(dr|prof)\\.?\\s+[A-Z]/i.test(s)) return true;
    return false;
  };

  const findNearestHeading = (node) => {
    try {
      const headingSelector = 'h1,h2,h3,h4,h5,h6';
      let cur = node;
      while (cur) {
        if (cur.querySelector) {
          const h = cur.querySelector(headingSelector);
          const ht = h ? clean(h.innerText || h.textContent) : '';
          if (ht && !isButtonLikeLabel(ht)) return ht.substring(0, 120);
        }
        const parent = cur.parentElement;
        if (parent) {
          let sib = cur.previousElementSibling;
          while (sib) {
            if (sib.matches && sib.matches(headingSelector)) {
              const t = clean(sib.innerText || sib.textContent);
              if (t && !isButtonLikeLabel(t)) return t.substring(0, 120);
            }
            if (sib.querySelector) {
              const hs = sib.querySelector(headingSelector);
              const st = hs ? clean(hs.innerText || hs.textContent) : '';
              if (st && !isButtonLikeLabel(st)) return st.substring(0, 120);
            }
            sib = sib.previousElementSibling;
          }
        }
        cur = parent;
      }
    } catch (e) {}
    return '';
  };

  const findCardTitle = (node) => {
    try {
      // Prefer the heading inside the clicked card/button container (e.g. team-card h3).
      if (node && node.querySelector) {
        const innerH = node.querySelector('h1,h2,h3,h4,h5,h6');
        const innerT = innerH ? clean(innerH.innerText || innerH.textContent) : '';
        if (innerT && !isButtonLikeLabel(innerT)) return innerT.substring(0, 120);
      }
      let cur = node;
      for (let depth = 0; depth < 10 && cur; depth++) {
        const selectors = [
          '[class*="doctor" i]','[class*="physician" i]',
          '[class*="name" i]:not([class*="button" i]):not([class*="btn" i])',
          '[class*="title" i]:not([class*="button" i])',
          '.card-title', '.profile-name', '[data-name]', '[itemprop="name"]', 'strong', 'b'
        ];
        for (const sel of selectors) {
          try {
            const nodes = cur.querySelectorAll ? cur.querySelectorAll(sel) : [];
            for (const found of nodes) {
              if (!found || found === el) continue;
              // Never pick headings from sibling cards in a shared grid.
              if (!el.contains(found)) continue;
              const t = clean(found.innerText || found.textContent);
              if (!t || isButtonLikeLabel(t)) continue;
              if (looksLikeName(t) || (t.length >= 6 && t.length <= 80 && lower(t) !== buttonText)) {
                return t.substring(0, 120);
              }
            }
          } catch (e) {}
        }
        let sib = cur.previousElementSibling;
        while (sib) {
          const lines = clean(sib.innerText || sib.textContent).split(/\\n+/).map(clean).filter(Boolean);
          for (const line of lines) {
            if (looksLikeName(line)) return line.substring(0, 120);
          }
          sib = sib.previousElementSibling;
        }
        cur = cur.parentElement;
      }
    } catch (e) {}
    return '';
  };

  const nearestHeading = findNearestHeading(el);
  const cardTitle = findCardTitle(el);
  let context = '';
  if (cardTitle) {
    context = cardTitle;
  } else if (nearestHeading) {
    context = nearestHeading;
  }
  return {
    nearestHeading: nearestHeading.substring(0, 120),
    cardTitle: cardTitle.substring(0, 120),
    context: context.substring(0, 120),
  };
}"""


# Extract short CTA action text + in-card section heading (team cards, aria-label CTAs, etc.).
_CTA_LABEL_FIELDS_JS = """(el) => {
  const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
  const lower = (t) => clean(t).toLowerCase();

  const isButtonLikeLabel = (t) => {
    const s = lower(t);
    if (!s || s.length < 3) return true;
    const ctaPhrases = [
      'book appointment', 'book now', 'view profile', 'read more', 'learn more',
      'contact us', 'get started', 'apply now', 'submit', 'ok', 'cancel'
    ];
    return ctaPhrases.some((p) => s === p || s.startsWith(p + ' '));
  };

  const headingInside = () => {
    if (!el || !el.querySelector) return '';
    const h = el.querySelector('h1,h2,h3,h4,h5,h6');
    return h ? clean(h.innerText || h.textContent).substring(0, 120) : '';
  };

  const actionFromDom = () => {
    const selectors = [
      '.team-view-profile',
      '.team-view-profile span',
      '[class*="view-profile" i]',
      '[class*="view_profile" i]',
      '[class*="cta" i] span',
      '[class*="btn" i] span',
    ];
    for (const sel of selectors) {
      try {
        const n = el.querySelector(sel);
        const t = n ? clean(n.innerText || n.textContent) : '';
        if (t.length >= 2 && t.length <= 80 && !/^\\d+$/.test(t)) return t.substring(0, 120);
      } catch (e) {}
    }
    return '';
  };

  const parseAria = () => {
    const aria = clean(el.getAttribute && el.getAttribute('aria-label') || '');
    if (!aria) return { action: '', section: '' };
    const m = aria.match(/^(.+?)\\s+(?:of|for)\\s+([^,]+)/i);
    if (m) return { action: clean(m[1]), section: clean(m[2]) };
    return { action: '', section: '' };
  };

  const ariaParts = parseAria();
  const inside = headingInside();
  let action_label = actionFromDom() || ariaParts.action || '';
  let section_heading = inside || ariaParts.section || '';

  const fullText = clean(el.innerText || el.textContent || '');
  if (!action_label) {
    if (fullText.length > 0 && fullText.length <= 40 && !section_heading) {
      action_label = fullText;
    } else if (fullText.length > 0 && fullText.length <= 40) {
      action_label = fullText;
    }
  }

  if (section_heading && action_label && lower(section_heading) === lower(action_label)) {
    section_heading = inside || ariaParts.section || '';
  }

  return {
    action_label: action_label.substring(0, 120),
    section_heading: section_heading.substring(0, 120),
  };
}"""


async def read_cta_label_fields(element) -> Dict[str, str]:
    """Short CTA action label and in-card section heading for audit metadata."""
    try:
        data = await element.evaluate(_CTA_LABEL_FIELDS_JS)
        if isinstance(data, dict):
            return {
                "action_label": str(data.get("action_label") or "").strip()[:120],
                "section_heading": str(data.get("section_heading") or "").strip()[:120],
            }
    except Exception:
        pass
    return {"action_label": "", "section_heading": ""}


def cta_display_label(button_text: str, card_context: str) -> str:
    """Human-readable CTA label for audit evidence (button + card/doctor name)."""
    bt = (button_text or "").strip()
    ctx = (card_context or "").strip()
    if not bt:
        return ctx or "<no text>"
    if ctx and ctx.lower() not in bt.lower():
        return f"{bt} | {ctx}"
    return bt


def cta_dedupe_key(
    text_lower: str,
    href_part: str,
    structural_sig: str,
    card_context: str,
) -> str:
    """Unique key for CTA instances: label + destination + card context."""
    base = f"{text_lower}::{href_part}" if href_part else f"{text_lower}::{structural_sig}"
    ctx = (card_context or "").strip().lower()
    if ctx:
        return f"{base}::{ctx}"
    return base


# Listing pages often repeat the same CTA label on every card (e.g. "Book Appointment").
BOOK_APPOINTMENT_LABEL_KEY = "book appointment"
MAX_BOOK_APPOINTMENT_CTA_AUDITS = 5


def normalize_book_appointment_label(text_lower: str) -> Optional[str]:
    """Return BOOK_APPOINTMENT_LABEL_KEY when label is a repeated listing CTA to cap."""
    t = re.sub(r"\s+", " ", (text_lower or "").strip().lower())
    if not t:
        return None
    if t in ("book appointment", "book an appointment"):
        return BOOK_APPOINTMENT_LABEL_KEY
    if t.startswith("book appointment"):
        return BOOK_APPOINTMENT_LABEL_KEY
    return None


def cap_book_appointment_cta_candidates(
    candidates: List[Dict[str, Any]],
    max_audits: int = MAX_BOOK_APPOINTMENT_CTA_AUDITS,
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Keep at most `max_audits` Book Appointment CTAs (after rank sort).
    Other CTA labels are not capped.
    """
    if max_audits < 1:
        return [], len(candidates)
    out: List[Dict[str, Any]] = []
    skipped = 0
    book_count = 0
    for c in candidates:
        label_key = normalize_book_appointment_label((c.get("text") or "").lower())
        if label_key == BOOK_APPOINTMENT_LABEL_KEY:
            if book_count >= max_audits:
                skipped += 1
                continue
            book_count += 1
        out.append(c)
    return out, skipped


def cta_scenario_identity_key(evidence_line: str, details: str = "") -> str:
    """Key for collapsing scenario rows — uses full CTA label including card context."""
    blob = f"{evidence_line}\n{details}"
    sec_m = re.search(r'Section:\s*"([^"]+)"', blob, re.I)
    cta_m = re.search(r'\bCTA\s+"([^"]+)"', blob)
    if cta_m and cta_m.group(1).strip():
        cta_label = cta_m.group(1).strip().lower()
        if "|" in cta_m.group(1):
            return cta_label
        if sec_m and sec_m.group(1).strip():
            return f"{cta_label}::{sec_m.group(1).strip().lower()}"
        return cta_label
    sec = re.search(r'Section:\s*"([^"]+)"', blob, re.I)
    btn = re.search(r'\bCTA\s+"([^"]+)"', evidence_line)
    if sec and btn:
        return f"{btn.group(1).strip().lower()}::{sec.group(1).strip().lower()}"
    return (details or evidence_line or "").strip().lower()[:200]


async def read_cta_card_context(element) -> str:
    """Nearest card title / heading for a CTA (e.g. doctor name on listing cards)."""
    try:
        data = await element.evaluate(_CTA_CARD_CONTEXT_JS)
        if isinstance(data, dict):
            return (
                data.get("context")
                or data.get("cardTitle")
                or data.get("nearestHeading")
                or ""
            ).strip()
    except Exception:
        pass
    return ""


def _has_running_event_loop() -> bool:
    """Check if there is a running event loop in the current context"""
    try:
        loop = asyncio.get_running_loop()
        return loop.is_running() if loop else False
    except RuntimeError:
        # No event loop running in this thread
        return False

class AdvancedAnalyticsAuditEngine:
    """Shared Launch/GTM audit implementation (Playwright + interaction pipeline).

    Prefer ``LaunchAuditEngine`` or ``GtmAuditEngine`` at call sites. Passing
    ``audit_type=\"gtm\"`` remains supported for backward compatibility.
    """
    CTA_ANALYSIS_TIMEOUT_SECONDS = 300  # Capped at 300s (5min) to allow robust CTA clicks with safe timeouts
    
    def __init__(self, db: Optional[Session] = None, shared_browser=None, shared_context=None, audit_type: str = "launch"):
        self.db = db
        self.audit_logger = None
        self.browser = shared_browser  # Use shared browser if provided
        self.context = shared_context  # Use shared context if provided
        self.page = None
        self.playwright = None
        self.owns_browser = shared_browser is None  # Flag to track if we need to close browser
        self._browser_lease = None
        # GA4 hit storage per page
        self.ga4_hits: List[Dict[str, Any]] = []
        self._page_load_ga4_hits: List[Dict[str, Any]] = []
        self._ga4_collect_request_seq: int = 0
        # GTM network evidence per page
        self.gtm_script_requests: List[str] = []
        self.gtm_script_loaded: bool = False
        # GTM / GA4 console issues (errors & warnings)
        self.gtm_console_issues: List[Dict[str, Any]] = []
        self.audit_type = (audit_type or "launch").strip().lower()
        # Base URL for multi-page audits; used for "first page only" rules (e.g., nav CTAs).
        self.base_url: Optional[str] = None
        self._audit_data_layer_pushes: List[Dict[str, Any]] = []
        self._data_layer_hook_installed = False
        # Live /b/ss/ capture for the full audit page session (includes interaction probes).
        self._live_ss_beacon_urls: List[str] = []
        self._live_parsed_ss_beacons: List[Dict[str, Any]] = []
        self._live_ss_post_data_by_url: Dict[str, str] = {}
        self._live_rsids: set = set()
        self._live_pagenames: List[str] = []
        self._live_ss_call_timestamps: List[Tuple[str, datetime, str]] = []
        self._page_load_start: Optional[datetime] = None
        self._stage_timer = None
        self._interaction_inventory: List[Dict[str, Any]] = []

    def _init_stage_timer(self) -> None:
        from core.audit.stage_timing import AuditStageTimer

        self._stage_timer = AuditStageTimer()

    def _init_classification_cache(self) -> None:
        from core.audit.interaction_classification_cache import InteractionClassificationCache

        self._classification_cache = InteractionClassificationCache()

    def _apply_interaction_filter_keys(self, scenarios):
        from core.audit.interaction_taxonomy import apply_interaction_filter_keys

        return apply_interaction_filter_keys(
            scenarios,
            session=getattr(self, "session", None),
            classification_cache=getattr(self, "_classification_cache", None),
        )

    async def _run_timed_stage(self, stage: str, coro):
        if self._stage_timer is None:
            self._init_stage_timer()
        return await self._stage_timer.run(stage, coro)

    def _skip_timed_stage(self, stage: str, *, reason: str = "not_scoped") -> None:
        if self._stage_timer is None:
            self._init_stage_timer()
        self._stage_timer.skip(stage, reason=reason)

    def _merge_stage_timings(self, technical_details: Dict[str, Any], url: str) -> None:
        timer = self._stage_timer
        if not timer:
            return
        technical_details.update(timer.build_payload())
        inventory = getattr(self, "_interaction_inventory", None) or []
        if inventory and "interaction_inventory_count" not in technical_details:
            technical_details["interaction_inventory_count"] = len(inventory)
        if self.audit_logger:
            timer.log_summary(self.audit_logger, url)

    def _reset_live_beacon_state(self) -> None:
        self._live_ss_beacon_urls = []
        self._live_parsed_ss_beacons = []
        self._live_ss_post_data_by_url = {}
        self._live_rsids = set()
        self._live_pagenames = []
        self._live_ss_call_timestamps = []
        self._page_load_start = None

    def _record_live_ss_beacon(self, url_str: str, post_data: str = "") -> None:
        """Track /b/ss/ beacons for the entire page lifetime (not only detection phase)."""
        if "/b/ss/" not in (url_str or ""):
            return
        if url_str not in self._live_ss_beacon_urls:
            self._live_ss_beacon_urls.append(url_str)
        if post_data:
            self._live_ss_post_data_by_url[url_str] = post_data
        self._live_rsids.update(_extract_rsids_from_ss_beacon_url(url_str))
        for pagename in _extract_pagenames_from_ss_beacon_url(url_str):
            self._live_pagenames.append(pagename)
        if post_data:
            try:
                parsed = parse_qs(post_data, keep_blank_values=False)
                for key in ("pageName", "gn"):
                    for value in parsed.get(key, []):
                        if isinstance(value, str) and value.strip():
                            self._live_pagenames.append(value.strip())
            except Exception:
                pass
        captured_at = datetime.now(timezone.utc).isoformat()
        self._live_parsed_ss_beacons.append(
            build_structured_beacon_record(
                url_str,
                post_data or None,
                captured_at=captured_at,
            )
        )
        self._live_ss_call_timestamps.append((url_str, datetime.now(), post_data or ""))

    def _page_label(self, url: str) -> str:
        """Return a compact, human-readable page label for details text."""
        try:
            parsed = urlparse(url or "")
            host = (parsed.hostname or "").lower()
            path = parsed.path or "/"
            if path != "/" and path.endswith("/"):
                path = path[:-1]
            return f"{host}{path}"
        except Exception:
            return str(url or "/")

    @staticmethod
    def _ga4_page_element_metadata(url: str) -> Dict[str, str]:
        """Structured host/path metadata for GA4 page-load scenario rows."""
        try:
            parsed = urlparse(url or "")
            host = (parsed.hostname or "").lower()
            path = parsed.path or "/"
            if path != "/" and path.endswith("/"):
                path = path[:-1]
            search = parsed.query or ""
            return {
                "page_host": host,
                "page_path": f"{path}{('?' + search) if search else ''}",
            }
        except Exception:
            return {}

    async def _apply_tracking_consent_cookies(self, page_url: str) -> None:
        """Preseed common consent cookie values so consent-gated tags can execute."""
        if not self.context:
            return
        try:
            parsed = urlparse(page_url or "")
            host = (parsed.hostname or "").strip().lower()
            if not host:
                return

            domain_values = {host}
            if host.startswith("www.") and len(host) > 4:
                domain_values.add(host[4:])

            cookie_variants = [
                ("cookie_consent_level", "functional,marketing"),
                ("cookie_consent_level", "functional|marketing"),
            ]
            cookies = []
            for domain in domain_values:
                for cookie_name, cookie_value in cookie_variants:
                    cookies.append(
                        {
                            "name": cookie_name,
                            "value": cookie_value,
                            "domain": domain,
                            "path": "/",
                        }
                    )

            await self.context.add_cookies(cookies)
            if self.audit_logger:
                self.audit_logger.info("Applied tracking-consent cookies before navigation")
        except Exception as e:
            logger.debug(f"Consent cookie preseed skipped: {e}")

    def _is_ga4_collect(self, host: str, path: str) -> bool:
        """Return True if the request host/path looks like a GA4 collect endpoint."""
        h = (host or "").lower()
        # Normalize path a bit (some stacks may include trailing slashes)
        p = (path or "").rstrip("/") or "/"
        # Google Ads / Floodlight CCM beacons use /ccm/collect (also en=page_view) — not GA4.
        if p == "/ccm/collect" or p.startswith("/ccm/"):
            return False
        if p not in GA4_PATHS:
            return False
        if h in GA4_HOSTS_EXACT:
            return True
        return any(h.endswith(suf) for suf in GA4_HOST_SUFFIXES)

    @staticmethod
    def _merge_ga4_post_body_into_query(qs: Dict[str, Any], qs_body: Dict[str, Any]) -> None:
        """
        Merge a GA4 POST body into query params.

        GA4 POST /g/collect often puts metadata (tid, dl, v) in the query string and
        event fields (en, ep.*) in the body. Extending both `en` lists duplicates events.
        """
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
                qs.setdefault(k, []).append(v)  # type: ignore[arg-type]

        if body_en is not None:
            qs["en"] = body_en if isinstance(body_en, list) else [body_en]

    def _parse_ga4_collect_events(
        self,
        *,
        query: str,
        post_data: str,
        fallback_url: str,
    ) -> List[Dict[str, Any]]:
        """
        Parse a GA4 collect request into one-or-more normalized event dicts.

        Why: GA4 can batch multiple events into a single request. If we only emit one
        event per request, CTA attribution becomes wrong (later clicks appear "missing").
        """
        try:
            qs = parse_qs(query or "")
            # GA4 document title (dt) is often included for page_view hits.
            # Keep it as a top-level field so exports can show destination titles (e.g., Terms & Conditions).
            try:
                dt_raw = (qs.get("dt") or [""])[0]
                page_title_qs = unquote(str(dt_raw or "").strip())
            except Exception:
                page_title_qs = ""

            # POST body can be either:
            # - x-www-form-urlencoded with en & ep.* keys (common for /g/collect)
            # - JSON with events[] (common for /mp/collect)
            if isinstance(post_data, str) and post_data.strip():
                body = post_data.strip()
                if body.startswith("{"):
                    try:
                        payload = json.loads(body)
                        if isinstance(payload, dict) and isinstance(payload.get("events"), list):
                            # measurement id can be tid (g/collect style) or measurement_id (mp/collect style)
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

                                # Normalize params to ep.* (string values) to match existing consumers.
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
                                page_title = (
                                    str(params_obj.get("page_title"))
                                    if isinstance(params_obj.get("page_title"), str)
                                    else ""
                                ) or page_title_qs

                                _dr_vals = qs.get("dr") or []
                                dr_q = _dr_vals[0] if isinstance(_dr_vals, list) and _dr_vals else ""
                                document_referrer = unquote(str(dr_q or "").strip())
                                out.append(
                                    {
                                        "eventName": name,
                                        "measurementId": measurement_id,
                                        "pageUrl": page_url,
                                        "pageTitle": page_title,
                                        "documentReferrer": document_referrer,
                                        "parameters": params,
                                        "timestamp": datetime.utcnow()
                                        .isoformat()
                                        .replace("+00:00", "Z"),
                                        "v": (qs.get("v") or [""])[0],
                                        "count": 1,
                                    }
                                )
                            if out:
                                return out
                    except (json.JSONDecodeError, TypeError):
                        # Fall through to form parsing
                        pass

                # Form-encoded payload (merge into query-string params)
                # GA4 can batch multiple events in one POST using CR/LF + space between segments
                # (DevTools shows one payload block). parse_qs expects '&' separators — normalize first.
                try:
                    if "\r" in body or "\n" in body:
                        body = re.sub(r"[\r\n]+\s*", "&", body)
                        body = re.sub(r"&{2,}", "&", body).strip()
                except Exception:
                    pass

                try:
                    qs_body = parse_qs(body)
                    self._merge_ga4_post_body_into_query(qs, qs_body)
                except Exception:
                    pass

            # Build one event per "en" value (supports "en" repeated when batched)
            en_values = qs.get("en") or []
            if not isinstance(en_values, list):
                en_values = [en_values] if en_values else []
            if not en_values:
                en_values = ["unknown_event"]

            measurement_id = (
                (qs.get("tid") or [""])[0]
                or (qs.get("measurement_id") or [""])[0]
                or "unknown"
            )
            page_url = (qs.get("dl") or [fallback_url])[0] or fallback_url
            page_title = page_title_qs
            protocol_version = (qs.get("v") or [""])[0]
            _dr_list = qs.get("dr") or [""]
            dr_raw = _dr_list[0] if isinstance(_dr_list, list) else _dr_list
            document_referrer = unquote(str(dr_raw or "").strip())

            out: List[Dict[str, Any]] = []
            for idx, raw_name in enumerate(en_values):
                event_name = (raw_name or "").strip() or "unknown_event"
                params: Dict[str, str] = {}
                for k, v in qs.items():
                    if not k.startswith("ep.") or not v:
                        continue
                    if isinstance(v, list):
                        # When GA4 batches multiple `en` events in a single request, ep.* keys may be:
                        # - aligned per-event (same length as `en_values`)
                        # - or present only for one event (length 1)
                        # Do NOT smear ep.* params across other events; leave blank when missing.
                        val = v[idx] if idx < len(v) else ""
                    else:
                        val = v
                    if val is None or (isinstance(val, str) and not val.strip()):
                        continue
                    params[k] = str(val)

                out.append(
                    {
                        "eventName": event_name,
                        "measurementId": measurement_id,
                        "pageUrl": page_url,
                        "pageTitle": page_title,
                        "documentReferrer": document_referrer,
                        "parameters": params,
                        "timestamp": datetime.utcnow()
                        .isoformat()
                        .replace("+00:00", "Z"),
                        "v": protocol_version,
                        "count": 1,
                    }
                )
            return out
        except Exception:
            return []

    def _append_ga4_collect_events(
        self,
        *,
        request_url: str,
        query: str,
        post_data: str,
        fallback_url: str,
    ) -> None:
        """Parse one GA4 /g/collect network request and append events with a shared request id."""
        events = self._parse_ga4_collect_events(
            query=query,
            post_data=post_data,
            fallback_url=fallback_url,
        )
        if not events:
            return
        self._ga4_collect_request_seq += 1
        request_id = self._ga4_collect_request_seq
        for event in events:
            event["collectRequestId"] = request_id
            event["collectUrl"] = request_url
        self.ga4_hits.extend(events)

    @staticmethod
    def _duplicate_ga4_collect_evidence(
        events_for_page: List[Dict[str, Any]],
        current_url: str,
    ) -> List[str]:
        """
        Flag duplicates only when the same event fires from more than one distinct
        GA4 /g/collect HTTP request (not batched events in one request, not Ads /ccm/collect).
        """
        request_ids_by_key: Dict[Tuple[str, str], set] = {}
        for event in events_for_page:
            key = (event.get("eventName", ""), event.get("measurementId", ""))
            request_id = event.get("collectRequestId")
            bucket = request_ids_by_key.setdefault(key, set())
            if request_id is not None:
                bucket.add(request_id)
            else:
                bucket.add(f"legacy:{id(event)}")

        dup_evidence: List[str] = []
        for (name, mid), request_ids in request_ids_by_key.items():
            if len(request_ids) > 1:
                dup_evidence.append(
                    f'Duplicate GA4 event "{name}" ({mid}) on {current_url} - '
                    f"g/collect requests={len(request_ids)}"
                )
        return dup_evidence

    @staticmethod
    def _duplicate_ga4_gap_details(
        events_for_page: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Structured duplicate-event evidence for frontend Detail rendering."""
        request_ids_by_key: Dict[Tuple[str, str], set] = {}
        for event in events_for_page:
            key = (event.get("eventName", ""), event.get("measurementId", ""))
            request_id = event.get("collectRequestId")
            bucket = request_ids_by_key.setdefault(key, set())
            if request_id is not None:
                bucket.add(request_id)
            else:
                bucket.add(f"legacy:{id(event)}")

        gap_details: List[Dict[str, Any]] = []
        for (name, mid), request_ids in request_ids_by_key.items():
            if len(request_ids) > 1:
                gap_details.append(
                    {
                        "event_name": name,
                        "measurement_id": mid,
                        "count": len(request_ids),
                    }
                )
        return gap_details

    def _normalize_url_for_cta_dr_match(self, u: str) -> str:
        """Normalize URL for comparing dl/dr/origin (scheme, www, trailing slash, no query)."""
        try:
            raw = unquote((u or "").strip())
            if not raw:
                return ""
            if not raw.startswith(("http://", "https://")):
                raw = "https://" + raw
            p = urlparse(raw)
            host = (p.hostname or "").lower()
            if host.startswith("www."):
                host = host[4:]
            path = p.path or "/"
            if path != "/" and path.endswith("/"):
                path = path.rstrip("/")
            return f"{host}{path}"
        except Exception:
            s = (u or "").lower()
            return (
                s.replace("https://", "")
                .replace("http://", "")
                .replace("www.", "", 1)
                .split("?")[0]
                .rstrip("/")
            )

    def _paths_equivalent(self, url_a: str, url_b: str) -> bool:
        """True if URL paths match (ignoring trailing slashes)."""
        try:
            pa = (urlparse(url_a).path or "/").rstrip("/") or "/"
            pb = (urlparse(url_b).path or "/").rstrip("/") or "/"
            return pa == pb
        except Exception:
            return False

    def _resolved_href_for_cta(self, original_url: str, href: str) -> str:
        """Resolve relative link against the page URL."""
        h = (href or "").strip()
        if not h:
            return ""
        low = h.lower()
        if low.startswith(("http://", "https://")):
            return h
        base = (original_url or "").strip()
        if not base.endswith("/"):
            base = base + "/"
        return urljoin(base, h)

    def _ga4_navigation_page_view_for_link_cta(
        self,
        original_url: str,
        href: str,
        raw_events: List[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        """
        Return the destination GA4 page_view event when link navigation can be attributed.

        Why: Some sites don't emit a click event. We accept a destination page_view when:
        - destination dl/pageUrl matches the clicked href (normalized), AND
        - document referrer (dr) matches the original page when present.

        Returns the matched page_view event dict (includes pageUrl/pageTitle) or None.
        """
        h = (href or "").strip()
        if not h:
            return None
        low = h.lower()
        if low.startswith(("mailto:", "tel:", "javascript:", "#")):
            return None

        norm_orig = self._normalize_url_for_cta_dr_match(original_url)
        if not norm_orig:
            return None

        resolved = self._resolved_href_for_cta(original_url, h)
        norm_resolved = self._normalize_url_for_cta_dr_match(resolved) if resolved else ""

        for ev in raw_events or []:
            if (ev.get("eventName") or "").strip().lower() != "page_view":
                continue
            dr = (ev.get("documentReferrer") or "").strip()
            dl = (ev.get("pageUrl") or "").strip()
            if not dl:
                continue

            norm_dl = self._normalize_url_for_cta_dr_match(dl)
            if not norm_dl or norm_dl == norm_orig:
                continue

            # Best attribution: documentReferrer must match the original page.
            # Fallback: some SPA implementations may omit documentReferrer/dr even
            # though navigation page_view is captured. In that case, accept if
            # pageUrl/dl matches the clicked CTA destination.
            if dr:
                if self._normalize_url_for_cta_dr_match(dr) != norm_orig:
                    continue

            if norm_resolved:
                if norm_dl == norm_resolved:
                    return ev
                if self._paths_equivalent(dl, resolved):
                    return ev

            continue
        return None

    def _ga4_navigation_page_view_matches_link_cta(
        self,
        original_url: str,
        href: str,
        raw_events: List[Dict[str, Any]],
    ) -> bool:
        """
        True when user followed a link and GA4 sent page_view on the destination with
        document referrer = previous page (dr). This is treated as acceptable CTA
        attribution when no separate click event is sent.
        """
        return self._ga4_navigation_page_view_for_link_cta(original_url, href, raw_events) is not None
    
    async def run_comprehensive_audit(self, url: str, audit_logger: AuditLogger, audit_session_id: str = None, base_url: str = None) -> Dict[str, Any]:
        """
        Run comprehensive Adobe Analytics audit on a website
        
        Args:
            url: Website URL to audit
            audit_logger: Logger instance
            audit_session_id: Optional audit session ID for cancellation checks
            base_url: Optional base URL to identify if this is the base URL (for 404 tracking)
            
        Returns:
            Dict containing audit results
        """
        self.audit_logger = audit_logger
        self.audit_session_id = audit_session_id  # Store for use in helper methods
        # Persist base URL so CTA flows can apply "first page only" behavior.
        self.base_url = base_url or url
        self._reset_audit_data_layer_pushes()
        self._init_stage_timer()
        self._init_classification_cache()
        self._interaction_inventory = []
        audit_logger.set_current_url(url)
        mode_label = "GTM/GA4" if self.audit_type == "gtm" else "Adobe Analytics"
        audit_logger.info(f"Starting {mode_label} audit for {url}")
        discovered_interactions: List[Dict[str, Any]] = []
        
        try:
            # Check for cancellation before starting
            audit_logger.info(f"Checking cancellation status for session: {audit_session_id}")
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled before browser initialization")
                return self._create_cancelled_result(url)
            
            # Initialize browser
            await self._initialize_browser()
            
            # Check for cancellation after browser initialization
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after browser initialization")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)
            
            # GTM audit mode: GA4-only capture + GTM/GA4 interaction + GTM configuration scenarios
            if self.audit_type == "gtm":
                # Reset GA4 and console state for this run
                self.ga4_hits = []
                self._page_load_ga4_hits = []
                self._ga4_collect_request_seq = 0
                self.gtm_script_requests = []
                self.gtm_script_loaded = False
                self.gtm_console_issues = []
                await self._collect_ga4_hits_only(url)
                await self._merge_data_layer_pushes_from_page()
                self._log_page_load_step(
                    audit_logger,
                    url,
                    success=True,
                    final_url=getattr(self.page, "url", None) if self.page else url,
                )
                # Snapshot initial navigation hits only — scroll analysis reloads the page
                # and would otherwise produce a second page_view on the same URL.
                self._page_load_ga4_hits = list(self.ga4_hits)
                self._log_beacon_capture_step(
                    audit_logger,
                    url,
                    ga4_hits=self._page_load_ga4_hits,
                    beacon_urls=[h.get("url") for h in self._page_load_ga4_hits if isinstance(h, dict) and h.get("url")],
                )
                try:
                    from core.interaction.crawl_logging import log_page_load_crawl

                    log_page_load_crawl(
                        audit_logger,
                        url=url,
                        method="page_navigation",
                        tags_detected={
                            "gtm_script_loaded": bool(self.gtm_script_loaded),
                            "ga4_page_view": bool(self._page_load_ga4_hits),
                        },
                        beacon_count=len(self._page_load_ga4_hits),
                    )
                except Exception:
                    pass
                from core.audit.pipeline.helpers import run_interaction_pipeline
                from core.audit.pipeline.presets import build_gtm_interaction_specs
                from core.audit.orchestrator import AuditCancelledError

                try:
                    pipeline_results, pipeline = await run_interaction_pipeline(
                        self,
                        url,
                        audit_logger,
                        build_gtm_interaction_specs,
                    )
                except AuditCancelledError:
                    audit_logger.info("Audit cancelled during GTM interaction pipeline")
                    await self._cleanup_browser()
                    return self._create_cancelled_result(url)
                discovered_interactions = pipeline.get_value(
                    pipeline_results, "discovery", []
                ) or []
                form_scenarios = pipeline.get_value(
                    pipeline_results, "form_tracking", []
                ) or []
                cta_scenarios = pipeline.get_value(
                    pipeline_results, "cta_tracking", []
                ) or []
                scroll_results = pipeline.get_value(
                    pipeline_results, "scroll_depth"
                )
                probe_scenarios = pipeline.get_value(
                    pipeline_results, "interaction_probes", []
                ) or []
                hover_scenarios = pipeline.get_value(
                    pipeline_results, "hover_probe", []
                ) or []
                probe_scenarios = hover_scenarios + probe_scenarios
                search_scenarios = pipeline.get_value(
                    pipeline_results, "internal_search", []
                ) or []
                scope_runner = getattr(self, "interaction_scope_runner", None)
                run_infrastructure = infrastructure_enabled(scope_runner, audit_logger)
                # Validate GTM presence/runtime immediately after initial page load.
                # Later interaction phases may alter page context and cause false negatives.
                tag_presence_scenarios = (
                    await self._run_gtm_tag_presence_audit(url) if run_infrastructure else []
                )
                library_validation_scenarios = (
                    await self._run_gtm_library_validation(url) if run_infrastructure else []
                )

                # GTM interaction scenarios: forms first on the loaded URL, then CTAs (may navigate away).
                error_scenarios = (
                    self._generate_gtm_error_detection_scenarios(url) if run_infrastructure else []
                )
                # Core GA4 behavior scenarios should use all hits captured across
                # the full audit flow (initial navigation + CTA/form interactions).
                ga4_core_scenarios = (
                    self._generate_ga4_scenarios(self.ga4_hits, url) if run_infrastructure else []
                )

                scenario_results = (
                    ga4_core_scenarios
                    + form_scenarios
                    + cta_scenarios
                    + tag_presence_scenarios
                    + library_validation_scenarios
                    + error_scenarios
                )
                session_scroll_evidence = self._gtm_session_scroll_evidence_for_audit_url(url)
                if scroll_results is not None:
                    scenario_results.append(
                        self._build_scroll_depth_scenario(
                            scroll_results,
                            session_ga4_scroll_evidence=session_scroll_evidence,
                        )
                    )
                extra_scroll = getattr(self, "_scroll_subtype_scenario_results", None) or []
                if extra_scroll:
                    scenario_results.extend(self._finalize_scroll_subtype_scenarios(extra_scroll))
                if probe_scenarios:
                    scenario_results.extend(probe_scenarios)
                if search_scenarios:
                    scenario_results.extend(search_scenarios)

                self._log_interaction_detection_step(
                    audit_logger,
                    url,
                    form_results={"forms_found": len([s for s in form_scenarios if s])} if form_scenarios else None,
                    cta_results={"total_interactions": len(cta_scenarios)} if cta_scenarios else None,
                    probe_scenarios=probe_scenarios,
                    scroll_results=scroll_results,
                    scroll_subtype_scenarios=getattr(self, "_scroll_subtype_scenario_results", None) or None,
                    search_scenarios=search_scenarios,
                )

                # Check for cancellation after scroll depth analysis
                if audit_session_id and self._is_audit_cancelled(audit_session_id):
                    audit_logger.info("Audit cancelled after scroll depth analysis")
                    await self._cleanup_browser()
                    return self._create_cancelled_result(url)

                # Run 404 tracking analysis for GTM audits (base URL only)
                # In GTM mode, callers may not pass base_url; default to the audited URL.
                page404_results = None
                attempted_404 = False
                effective_base_url = base_url or url
                if run_infrastructure and effective_base_url:
                    normalized_current = url.replace('https://', '').replace('http://', '').rstrip('/')
                    normalized_base = effective_base_url.replace('https://', '').replace('http://', '').rstrip('/')
                    if normalized_current == normalized_base:
                        audit_logger.info("Running 404 error page tagging analysis (base URL only)...")
                        attempted_404 = True
                        page404_results = await self._run_404_tracking_analysis(effective_base_url)

                    # Check for cancellation after 404 tracking analysis
                    if audit_session_id and self._is_audit_cancelled(audit_session_id):
                        audit_logger.info("Audit cancelled after 404 tracking analysis")
                        await self._cleanup_browser()
                        return self._create_cancelled_result(url)

                # Always append a 404 scenario if we attempted the analysis so it is persisted and exported to Excel.
                # (The 404 engine may return None on timeout/errors; we still want a visible row.)
                if attempted_404:
                    scenario_results.append(
                        page404_results
                        or {
                            "scenario_id": "page404_error_tagging",
                            "scenario_title": "404 Error Page Tagging",
                            "status": "FAIL",
                            "evidence": [
                                "404 tracking analysis did not return a result (timeout/error)."
                            ],
                            "details": "404 tracking ran but did not produce a result in the automated session.",
                            "recommendation": (
                                "Re-run the audit and verify the 404 page manually; if this persists, "
                                "increase timeouts or adjust cookie-consent handling for the 404 flow."
                            ),
                            "source_url": effective_base_url,
                        }
                    )
                scenario_results = self._apply_interaction_filter_keys(scenario_results)
                from core.audit.interaction_scope import emit_scoped_interaction_coverage_gaps

                scenario_results.extend(
                    emit_scoped_interaction_coverage_gaps(
                        scenario_results,
                        scope_runner,
                        getattr(self, "_interaction_inventory", None) or [],
                        url,
                        session=getattr(self, "session", None),
                    )
                )
                scenario_results = filter_out_of_scope_interaction_scenarios(
                    scenario_results,
                    scope_runner,
                )
                total_scenarios = len(scenario_results)
                passed_scenarios = len([s for s in scenario_results if s['status'] == 'PASS'])
                failed_scenarios = len([s for s in scenario_results if s['status'] in ('FAIL', 'ORPHAN')])
                warning_scenarios = len([s for s in scenario_results if s['status'] == 'WARN'])

                weighted_score_result = self._calculate_weighted_score(scenario_results)
                health_score = weighted_score_result['health_score']
                category_scores = weighted_score_result['category_scores']

                overall_status = "COMPLETED" if health_score >= 60 else "FAIL"
                evidence_summary = {
                    "total_pages_scanned": 1,
                    "total_scenarios": total_scenarios,
                    "passed_scenarios": passed_scenarios,
                    "failed_scenarios": failed_scenarios,
                    "warning_scenarios": warning_scenarios,
                }
                technical_details = {
                    "category_breakdown": category_scores,
                    "audit_type": "gtm",
                }
                if discovered_interactions:
                    from core.interaction.discovery.discovery_engine import (
                        attach_discovery_metadata,
                    )

                    attach_discovery_metadata(technical_details, discovered_interactions)
                self._merge_stage_timings(technical_details, url)
                if scroll_results:
                    technical_details["scroll_depth_analysis"] = {
                        "result": scroll_results.get('result'),
                        "audit_mode": scroll_results.get("audit_mode"),
                        "scroll_events_count": scroll_results.get('scroll_events_count', 0),
                        "adobe_analytics_scroll_count": scroll_results.get('adobe_analytics_scroll_count', 0),
                        "adobe_analytics_scroll_pev2_count": scroll_results.get('adobe_analytics_scroll_pev2_count', 0),
                        "adobe_aa_scroll_milestones_summary": scroll_results.get('adobe_aa_scroll_milestones_summary', ''),
                        "adobe_aa_scroll_milestones": scroll_results.get('adobe_aa_scroll_milestones', {}),
                        "websdk_scroll_count": scroll_results.get('websdk_scroll_count', 0),
                        "websdk_scroll_percents": scroll_results.get('websdk_scroll_percents', []),
                        "websdk_scroll_buckets": scroll_results.get('websdk_scroll_buckets', []),
                        "websdk_scroll_milestones": scroll_results.get('websdk_scroll_milestones', {}),
                        "websdk_scroll_milestones_met_count": scroll_results.get('websdk_scroll_milestones_met_count', 0),
                        "websdk_scroll_milestones_all_met": scroll_results.get('websdk_scroll_milestones_all_met', False),
                        "websdk_scroll_milestones_summary": scroll_results.get('websdk_scroll_milestones_summary', ''),
                        "ga4_scroll_count": scroll_results.get('ga4_scroll_count', 0),
                        "ga4_scroll_percents": scroll_results.get('ga4_scroll_percents', []),
                        "ga4_scroll_milestones": scroll_results.get("ga4_scroll_milestones", {}),
                        "ga4_scroll_milestones_met_count": scroll_results.get("ga4_scroll_milestones_met_count", 0),
                        "ga4_scroll_milestones_all_met": scroll_results.get("ga4_scroll_milestones_all_met", False),
                        "ga4_scroll_milestones_summary": scroll_results.get("ga4_scroll_milestones_summary", ""),
                    }
                recommendations = []
                recommendation_counts: Dict[str, int] = {}
                
                for s in scenario_results:
                    if s.get("status") in ("FAIL", "WARN", "ORPHAN") and s.get("recommendation"):
                        rec = s["recommendation"]
                        recommendation_counts[rec] = recommendation_counts.get(rec, 0) + 1
                
                # Deduplicate recommendations with counts
                for rec, count in recommendation_counts.items():
                    if count > 1:
                        recommendations.append(f"{rec}\n→ Applies to {count} buttons on this page")
                    else:
                        recommendations.append(rec)

                await self._merge_data_layer_pushes_from_page()
                self._log_data_layer_capture_step(audit_logger, url)
                self._log_validation_step(
                    audit_logger,
                    url,
                    health_score=health_score,
                    total_scenarios=total_scenarios,
                    passed_scenarios=passed_scenarios,
                    failed_scenarios=failed_scenarios,
                    warning_scenarios=warning_scenarios,
                    overall_status=overall_status,
                )
                self._log_data_layer_details_for_scenarios(audit_logger, scenario_results)

                return {
                    "audit_session_id": audit_logger.audit_session_id,
                    "url": url,
                    "overall_status": overall_status,
                    "health_score": health_score,
                    "total_scenarios": total_scenarios,
                    "passed_scenarios": passed_scenarios,
                    "failed_scenarios": failed_scenarios,
                    "warning_scenarios": warning_scenarios,
                    "evidence_summary": evidence_summary,
                    "recommendations": recommendations,
                    "technical_details": technical_details,
                    "scenario_results": scenario_results,
                    "discovered_interactions": discovered_interactions,
                }

            # Run Adobe Analytics detection
            detection_results = await self._detect_adobe_analytics(url)
            await self._merge_data_layer_pushes_from_page()

            # Retry once if we likely hit anti-bot/interstitial content.
            # This reduces false FAIL classifications when the first pass is challenged.
            if detection_results.get("challenge_detected", False):
                self.audit_logger.warning(
                    "Challenge/interstitial detected in first pass; retrying Adobe detection once with fresh page context."
                )
                await asyncio.sleep(1)  # Reduced from 3s → 1s
                try:
                    if self.page:
                        await self.page.close()
                except Exception as close_error:
                    logger.debug(f"Failed to close page before retry: {close_error}")
                self.page = await self.context.new_page()
                retry_detection_results = await self._detect_adobe_analytics(url)
                retry_detection_results["challenge_retry_attempted"] = True
                retry_detection_results["challenge_retry_initial_detected"] = True
                # Prefer retry result if it recovered tracking/container signals
                # or if challenge markers are gone.
                if (
                    retry_detection_results.get("adobe_analytics_beacons", False)
                    or retry_detection_results.get("adobe_launch", False)
                    or not retry_detection_results.get("challenge_detected", False)
                ):
                    detection_results = retry_detection_results
                else:
                    detection_results["challenge_retry_attempted"] = True
                    detection_results["challenge_retry_initial_detected"] = True
                    detection_results["challenge_retry_final_detected"] = True
                await self._merge_data_layer_pushes_from_page()

            self._log_page_load_step(
                audit_logger,
                url,
                success=not detection_results.get("challenge_detected", False),
                reason=detection_results.get("challenge_reason"),
                final_url=detection_results.get("final_url"),
                page_title=detection_results.get("page_title"),
                challenge_detected=bool(detection_results.get("challenge_detected")),
            )
            try:
                from core.interaction.crawl_logging import log_page_load_crawl

                log_page_load_crawl(
                    audit_logger,
                    url=url,
                    method="page_navigation",
                    tags_detected={
                        "adobe_launch": bool(detection_results.get("adobe_launch")),
                        "adobe_analytics_beacons": bool(
                            detection_results.get("adobe_analytics_beacons")
                        ),
                        "rsid_detected": bool(detection_results.get("rsid_detected")),
                        "pagename_detected": bool(
                            detection_results.get("pagename_detected")
                        ),
                    },
                    beacon_count=len(
                        getattr(self, "_live_ss_call_timestamps", None) or []
                    ),
                    extra={
                        "challenge_detected": bool(
                            detection_results.get("challenge_detected")
                        ),
                    },
                )
            except Exception:
                pass

            # Check for cancellation after Adobe Analytics detection
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after Adobe Analytics detection")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)

            from core.audit.pipeline.helpers import run_interaction_pipeline
            from core.audit.pipeline.presets import build_launch_interaction_specs
            from core.audit.orchestrator import AuditCancelledError

            try:
                pipeline_results, pipeline = await run_interaction_pipeline(
                    self,
                    url,
                    audit_logger,
                    build_launch_interaction_specs,
                )
            except AuditCancelledError:
                audit_logger.info("Audit cancelled during Launch interaction pipeline")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)
            discovered_interactions = pipeline.get_value(
                pipeline_results, "discovery", []
            ) or []
            cta_results = pipeline.get_value(pipeline_results, "cta_tracking")
            form_results = pipeline.get_value(pipeline_results, "form_tracking")
            scroll_results = pipeline.get_value(pipeline_results, "scroll_depth")
            probe_scenarios = pipeline.get_value(
                pipeline_results, "interaction_probes", []
            ) or []
            hover_scenarios = pipeline.get_value(
                pipeline_results, "hover_probe", []
            ) or []
            probe_scenarios = hover_scenarios + probe_scenarios
            search_scenarios = pipeline.get_value(
                pipeline_results, "internal_search", []
            ) or []

            scope_runner = getattr(self, "interaction_scope_runner", None)
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after CTA tracking analysis")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)

            self._log_interaction_detection_step(
                audit_logger,
                url,
                cta_results=cta_results,
                form_results=form_results,
                probe_scenarios=probe_scenarios,
                scroll_results=scroll_results,
                scroll_subtype_scenarios=getattr(self, "_scroll_subtype_scenario_results", None) or None,
                search_scenarios=search_scenarios,
            )

            # Check for cancellation after scroll depth analysis
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after scroll depth analysis")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)
            
            # Run 404 tracking analysis ONLY for base URL
            # Normalize both URLs for comparison to handle trailing slashes, protocol differences, etc.
            page404_results = None
            attempted_404 = False
            if base_url:
                # Normalize both URLs for comparison
                normalized_current = url.replace('https://', '').replace('http://', '').rstrip('/')
                normalized_base = base_url.replace('https://', '').replace('http://', '').rstrip('/')
                
                if normalized_current == normalized_base:
                    audit_logger.info("Running 404 error page tagging analysis (base URL only)...")
                    attempted_404 = True
                    page404_results = await self._run_timed_stage(
                        "page404_tracking",
                        self._run_404_tracking_analysis(base_url),
                    )
                else:
                    self._skip_timed_stage("page404_tracking")
                
                # Check for cancellation after 404 tracking analysis
                if audit_session_id and self._is_audit_cancelled(audit_session_id):
                    audit_logger.info("Audit cancelled after 404 tracking analysis")
                    await self._cleanup_browser()
                    return self._create_cancelled_result(url)

            # Merge late runtime evidence (captured during CTA/form/scroll) before scoring.
            detection_results = await self._reconcile_late_detection_signals(detection_results)
            self._log_beacon_capture_step(
                audit_logger,
                url,
                beacon_urls=detection_results.get("beacon_urls") or [],
                parsed_beacons=detection_results.get("parsed_beacons") or [],
                success=bool(detection_results.get("adobe_analytics_beacons")),
                reason=self._beacon_capture_failure_reason(detection_results),
            )
            
            # Generate scenario results based on detection and CTA results
            scope_runner = getattr(self, "interaction_scope_runner", None)
            run_infrastructure = infrastructure_enabled(scope_runner, audit_logger)
            scenario_results = self._generate_scenario_results(detection_results, cta_results, scroll_results)
            if not run_infrastructure:
                scenario_results = filter_out_infrastructure_scenarios(scenario_results)
            if probe_scenarios:
                scenario_results.extend(probe_scenarios)
            if search_scenarios:
                scenario_results.extend(search_scenarios)

            # ------------------------------------------------------------------
            # GA4 / GTM scenarios (based on captured GA4 hits)
            # ------------------------------------------------------------------
            # Keep Adobe Launch audits strict: do not append GA4/GTM scenarios here.
            # GA4/GTM scenarios are already produced in GTM mode branch above.
            
            if cta_results:
                # Filter out PASS scenarios and CSV-only scenarios for UI display
                ui_cta_scenarios = [
                    scenario for scenario in cta_results['cta_scenarios'] 
                    if scenario['status'] in ['FAIL', 'WARN', 'ORPHAN'] and not scenario.get('csv_only', False)
                ]
                scenario_results.extend(ui_cta_scenarios)
            
            # Add form tracking scenarios
            if form_results:
                # Only include form scenarios when the page actually has forms.
                # If a website has no forms, do not show form rows in Excel/UI.
                if int(form_results.get("forms_found", 0) or 0) > 0:
                    scenario_results.extend(form_results.get('form_scenarios', []))
            else:
                form_in_scope = scope_includes_gate(scope_runner, GATE_FORM_TRACKING)
                if form_in_scope:
                    # Do not mark as FAIL when the analysis couldn't be performed (timeouts/selectors/CMP/bot protections)
                    scenario_results.append({
                        "scenario_id": "form_tracking_analysis",
                        "scenario_title": "Form Tracking Analysis",
                        "status": "WARN",
                        "evidence": ["Form tracking analysis returned no results (engine did not run or failed silently)"],
                        "details": "Form tracking analysis could not be performed in the automated session; this is not a confirmed tracking failure.",
                        "recommendation": "Re-run with a stable session (consent accepted/authenticated) or validate form beacons manually for this page.",
                    })
            
            # Add 404 tracking scenario (only for base URL)
            if run_infrastructure and attempted_404:
                scenario_results.append(
                    page404_results
                    or {
                        "scenario_id": "page404_error_tagging",
                        "scenario_title": "404 Error Page Tagging",
                        "status": "FAIL",
                        "evidence": [
                            "404 tracking analysis did not return a result (timeout/error)."
                        ],
                        "details": "404 tracking ran but did not produce a result in the automated session.",
                        "recommendation": (
                            "Re-run the audit and verify the 404 page manually; if this persists, "
                            "increase timeouts or adjust cookie-consent handling for the 404 flow."
                        ),
                        "source_url": base_url,
                    }
                )

            scenario_results = self._apply_interaction_filter_keys(scenario_results)
            from core.audit.interaction_scope import emit_scoped_interaction_coverage_gaps

            scenario_results.extend(
                emit_scoped_interaction_coverage_gaps(
                    scenario_results,
                    scope_runner,
                    getattr(self, "_interaction_inventory", None) or [],
                    url,
                    session=getattr(self, "session", None),
                )
            )
            scenario_results = filter_out_of_scope_interaction_scenarios(
                scenario_results,
                scope_runner,
            )
            
            # Calculate overall results (for backward compatibility)
            total_scenarios = len(scenario_results)
            passed_scenarios = len([s for s in scenario_results if s['status'] == 'PASS'])
            failed_scenarios = len([s for s in scenario_results if s['status'] in ('FAIL', 'ORPHAN')])
            warning_scenarios = len([s for s in scenario_results if s['status'] == 'WARN'])
            
            # Calculate weighted health score using PRD-based scoring
            weighted_score_result = self._calculate_weighted_score(scenario_results)
            health_score = weighted_score_result['health_score']
            category_scores = weighted_score_result['category_scores']
            
            # Determine overall status based on PRD score ranges
            if health_score >= 90:
                overall_status = "COMPLETED"  # EXCELLENT
            elif health_score >= 75:
                overall_status = "COMPLETED"  # GOOD
            elif health_score >= 60:
                overall_status = "WARN"  # FAIR
            elif health_score >= 40:
                overall_status = "WARN"  # POOR
            else:
                overall_status = "FAIL"  # CRITICAL
            
            # Generate evidence summary
            evidence_summary = self._generate_evidence_summary(detection_results, url)
            
            # Add CTA tracking data to evidence summary
            if cta_results:
                evidence_summary.update({
                    "cta_total_interactions": cta_results['total_interactions'],
                    "cta_successful_interactions": cta_results['successful_interactions'],
                    "cta_failed_interactions": cta_results['failed_interactions'],
                    "cta_tracking_calls_with_link_params": cta_results['tracking_calls_with_link_params'],
                    "cta_navigation_events": cta_results['navigation_events'],
                    "cta_popup_events": cta_results['popup_events'],
                    "cta_timeout_events": cta_results['timeout_events']
                })
            
            # Add form tracking data to evidence summary
            if form_results and int(form_results.get("forms_found", 0) or 0) > 0:
                evidence_summary.update({
                    "form_total_scenarios": form_results['total_scenarios'],
                    "form_passed_scenarios": form_results['passed_scenarios'],
                    "form_failed_scenarios": form_results['failed_scenarios'],
                    "forms_found": form_results['forms_found'],
                    "tracking_beacons_captured": form_results['tracking_beacons_captured']
                })
            
            # Generate recommendations
            recommendations = self._generate_recommendations(detection_results, health_score)
            
            # Add CTA tracking recommendations
            if cta_results:
                cta_recommendations = self._generate_cta_recommendations(cta_results)
                recommendations.extend(cta_recommendations)
            
            # Generate technical details
            technical_details = self._generate_technical_details(detection_results)
            if discovered_interactions:
                from core.interaction.discovery.discovery_engine import (
                    attach_discovery_metadata,
                )

                attach_discovery_metadata(technical_details, discovered_interactions)
            
            technical_details["category_breakdown"] = category_scores
            self._merge_stage_timings(technical_details, url)
            from core.audit.interaction_timeline import build_page_interaction_timeline

            technical_details["interaction_timeline"] = build_page_interaction_timeline(
                page_url=url,
                parsed_beacons=detection_results.get("parsed_beacons") or [],
                scenario_results=scenario_results,
                data_layer_pushes=self._audit_data_layer_pushes or [],
            )

            # Add PRD-based category breakdown to technical details
            technical_details['score_interpretation'] = {
                'status': 'EXCELLENT' if health_score >= 90 else 
                         'GOOD' if health_score >= 75 else 
                         'FAIR' if health_score >= 60 else 
                         'POOR' if health_score >= 40 else 'CRITICAL',
                'label': 'Excellent' if health_score >= 90 else 
                        'Good' if health_score >= 75 else 
                        'Fair' if health_score >= 60 else 
                        'Poor' if health_score >= 40 else 'Critical',
                'description': 'All core analytics components implemented successfully' if health_score >= 90 else 
                              'Minor gaps or isolated missing elements' if health_score >= 75 else 
                              'Key areas incomplete or partially configured' if health_score >= 60 else 
                              'Several components missing or misfiring' if health_score >= 40 else 
                              'Major tracking failure; analytics unreliable',
                'score': health_score
            }
            
            # Add CTA tracking technical details
            if cta_results:
                technical_details["cta_tracking_analysis"] = {
                    "total_interactions": cta_results['total_interactions'],
                    "successful_interactions": cta_results['successful_interactions'],
                    "failed_interactions": cta_results['failed_interactions'],
                    "tracking_calls_with_link_params": cta_results['tracking_calls_with_link_params'],
                    "navigation_events": cta_results['navigation_events'],
                    "popup_events": cta_results['popup_events'],
                    "timeout_events": cta_results['timeout_events'],
                    "success_rate": (cta_results['successful_interactions'] / cta_results['total_interactions'] * 100) if cta_results['total_interactions'] > 0 else 0,
                    "link_tracking_rate": (cta_results['tracking_calls_with_link_params'] / cta_results['total_interactions'] * 100) if cta_results['total_interactions'] > 0 else 0,
                    "all_scenarios": cta_results['cta_scenarios']  # Include all scenarios for CSV export
                }
            
            # Add form tracking technical details
            if form_results and int(form_results.get("forms_found", 0) or 0) > 0:
                technical_details["form_tracking_analysis"] = {
                    "total_scenarios": form_results['total_scenarios'],
                    "passed_scenarios": form_results['passed_scenarios'],
                    "failed_scenarios": form_results['failed_scenarios'],
                    "forms_found": form_results['forms_found'],
                    "tracking_beacons_captured": form_results['tracking_beacons_captured'],
                    "success_rate": (form_results['passed_scenarios'] / form_results['total_scenarios'] * 100) if form_results['total_scenarios'] > 0 else 0,
                    "all_scenarios": form_results['form_scenarios']  # Include all scenarios for CSV export
                }
            
            # Add scroll depth technical details
            if scroll_results:
                technical_details["scroll_depth_analysis"] = {
                    "result": scroll_results.get('result'),
                    "audit_mode": scroll_results.get("audit_mode"),
                    "scroll_events_count": scroll_results.get('scroll_events_count', 0),
                    "adobe_analytics_scroll_count": scroll_results.get('adobe_analytics_scroll_count', 0),
                    "adobe_analytics_scroll_pev2_count": scroll_results.get('adobe_analytics_scroll_pev2_count', 0),
                    "adobe_aa_scroll_milestones_summary": scroll_results.get('adobe_aa_scroll_milestones_summary', ''),
                    "adobe_aa_scroll_milestones": scroll_results.get('adobe_aa_scroll_milestones', {}),
                    "websdk_scroll_count": scroll_results.get('websdk_scroll_count', 0),
                    "websdk_scroll_percents": scroll_results.get('websdk_scroll_percents', []),
                    "websdk_scroll_buckets": scroll_results.get('websdk_scroll_buckets', []),
                    "websdk_scroll_milestones": scroll_results.get('websdk_scroll_milestones', {}),
                    "websdk_scroll_milestones_met_count": scroll_results.get('websdk_scroll_milestones_met_count', 0),
                    "websdk_scroll_milestones_all_met": scroll_results.get('websdk_scroll_milestones_all_met', False),
                    "websdk_scroll_milestones_summary": scroll_results.get('websdk_scroll_milestones_summary', ''),
                    "ga4_scroll_count": scroll_results.get('ga4_scroll_count', 0),
                    "ga4_scroll_percents": scroll_results.get('ga4_scroll_percents', []),
                    "ga4_scroll_milestones": scroll_results.get("ga4_scroll_milestones", {}),
                    "ga4_scroll_milestones_met_count": scroll_results.get("ga4_scroll_milestones_met_count", 0),
                    "ga4_scroll_milestones_all_met": scroll_results.get("ga4_scroll_milestones_all_met", False),
                    "ga4_scroll_milestones_summary": scroll_results.get("ga4_scroll_milestones_summary", ""),
                }
            
            audit_logger.info(f"Adobe Analytics audit completed: {health_score}% health score, {overall_status} status")

            await self._merge_data_layer_pushes_from_page()
            self._log_data_layer_capture_step(audit_logger, url)
            self._log_validation_step(
                audit_logger,
                url,
                health_score=health_score,
                total_scenarios=total_scenarios,
                passed_scenarios=passed_scenarios,
                failed_scenarios=failed_scenarios,
                warning_scenarios=warning_scenarios,
                overall_status=overall_status,
            )
            self._log_data_layer_details_for_scenarios(audit_logger, scenario_results)
            
            return {
                "audit_session_id": audit_logger.audit_session_id,
                "url": url,
                "overall_status": overall_status,
                "health_score": health_score,
                "total_scenarios": total_scenarios,
                "passed_scenarios": passed_scenarios,
                "failed_scenarios": failed_scenarios,
                "warning_scenarios": warning_scenarios,
                "evidence_summary": evidence_summary,
                "recommendations": recommendations,
                "technical_details": technical_details,
                "scenario_results": scenario_results,
                "discovered_interactions": discovered_interactions,
            }
            
        except Exception as e:
            mode_label = "GTM/GA4" if self.audit_type == "gtm" else "Adobe Analytics"
            from core.audit.step_tracker import STEP_VALIDATION

            failing_step = audit_logger.step_tracker_for(url).current_step or STEP_VALIDATION
            audit_logger.log_flow_failure(
                failing_step,
                reason=f"{mode_label} audit failed: {str(e)}",
                evidence={"exception_type": type(e).__name__},
                url=url,
            )
            audit_logger.error(f"{mode_label} audit failed: {str(e)}")
            raise
        finally:
            await self._cleanup()
    
    async def _run_interaction_discovery(self, url: str, audit_logger: AuditLogger) -> List[Dict[str, Any]]:
        try:
            from core.interaction.discovery.engine_hooks import run_interaction_discovery_for_engine

            discoveries = await run_interaction_discovery_for_engine(self, url, audit_logger)
            self._interaction_inventory = list(discoveries or [])
            return self._interaction_inventory
        except Exception as exc:
            audit_logger.warning(f"Interaction discovery failed for {url}: {exc}")
            self._interaction_inventory = []
            return []
    
    async def _initialize_browser(self):
        """Initialize Playwright browser or reuse shared browser"""
        if self.browser and self.context:
            # Shared browser+context path (legacy / explicit)
            self.audit_logger.info("Using shared browser instance")
            self.page = await self.context.new_page()
        elif self.browser and not self.context:
            # Shared browser only: create an isolated context per URL run.
            # This avoids cross-page interference and context-wide detach/close issues.
            self.audit_logger.info("Using shared browser with isolated context (stealth enabled)")
            self.context = await new_audit_browser_context(self.browser, audit_logger=self.audit_logger)
            self._data_layer_hook_installed = True
            self.page = await self.context.new_page()
        else:
            from core.browser.pool import audit_browser_pool

            self.audit_logger.info(
                "Initializing browser from audit pool with stealth context..."
            )
            self._browser_lease = await audit_browser_pool.checkout()
            self.playwright = self._browser_lease.playwright
            self.browser = self._browser_lease.browser
            self.owns_browser = False

            self.context = await new_audit_browser_context(
                self.browser, audit_logger=self.audit_logger
            )
            self._data_layer_hook_installed = True
            self.page = await self.context.new_page()
        await self._ensure_data_layer_hook_installed()

    def _reset_audit_data_layer_pushes(self) -> None:
        self._audit_data_layer_pushes = []

    async def _ensure_data_layer_hook_installed(self) -> None:
        if not self.context or self._data_layer_hook_installed:
            return
        try:
            from core.audit.data_layer_hook import AUDIT_DATA_LAYER_HOOK_SCRIPT

            await self.context.add_init_script(AUDIT_DATA_LAYER_HOOK_SCRIPT)
            self._data_layer_hook_installed = True
            if self.audit_logger:
                self.audit_logger.info("Installed Data Layer capture hook for audit browser context")
        except Exception as exc:
            logger.debug("Data Layer hook install skipped: %s", exc)

    async def _resync_data_layer_hooks_on_page(self) -> None:
        if not self.page:
            return
        try:
            await self.page.evaluate(
                "() => window.__healProofResyncLayers && window.__healProofResyncLayers()"
            )
        except Exception as exc:
            logger.debug("Data Layer hook resync skipped: %s", exc)

    async def _merge_data_layer_pushes_from_page(self) -> None:
        if not self.page:
            return
        await self._resync_data_layer_hooks_on_page()
        try:
            pushes = await self.page.evaluate("() => window.__healProofPushes || []")
        except Exception as exc:
            logger.debug("Failed to read Data Layer pushes from page: %s", exc)
            return
        if not isinstance(pushes, list):
            return
        for push in pushes:
            if isinstance(push, dict):
                self._audit_data_layer_pushes.append(push)

    def _log_data_layer_details_for_scenarios(
        self,
        audit_logger: AuditLogger,
        scenario_results: List[Dict[str, Any]],
    ) -> None:
        from core.audit.data_layer_logging import (
            load_active_project_goals,
            log_all_scenarios_data_layer_details,
        )

        goals = load_active_project_goals(getattr(audit_logger, "project_id", None))
        log_all_scenarios_data_layer_details(
            audit_logger,
            scenario_results,
            self._audit_data_layer_pushes,
            goals,
        )

    def _log_page_load_step(self, audit_logger, url, **kwargs):
        from core.audit.step_tracker import log_page_load_step
        log_page_load_step(audit_logger, url, **kwargs)

    def _log_beacon_capture_step(self, audit_logger, url, **kwargs):
        from core.audit.step_tracker import log_beacon_capture_step
        log_beacon_capture_step(audit_logger, url, **kwargs)

    @staticmethod
    def _beacon_capture_failure_reason(detection_results: Dict[str, Any]) -> Optional[str]:
        if detection_results.get("adobe_analytics_beacons"):
            return None
        if detection_results.get("adobe_launch"):
            return (
                "No Adobe Analytics or Web SDK beacons observed "
                "(Adobe Launch container detected — verify pageload rules send AA or Web SDK hits)"
            )
        return "No Adobe Analytics or Web SDK beacons observed"

    def _log_interaction_detection_step(self, audit_logger, url, **kwargs):
        from core.audit.step_tracker import log_interaction_detection_step
        kwargs.setdefault(
            "scope_runner",
            getattr(self, "interaction_scope_runner", None),
        )
        log_interaction_detection_step(audit_logger, url, **kwargs)

    def _log_data_layer_capture_step(self, audit_logger, url, **kwargs):
        from core.audit.data_layer_logging import (
            load_active_project_goals,
            project_requires_data_layer_capture,
        )
        from core.audit.step_tracker import log_data_layer_capture_step

        goals = load_active_project_goals(getattr(audit_logger, "project_id", None))
        capture_required = project_requires_data_layer_capture(goals)
        log_data_layer_capture_step(
            audit_logger,
            url,
            self._audit_data_layer_pushes,
            capture_required=capture_required,
            **kwargs,
        )

    def _log_validation_step(self, audit_logger, url, **kwargs):
        from core.audit.step_tracker import log_validation_step
        log_validation_step(audit_logger, url, **kwargs)

    async def _collect_ga4_hits_only(self, url: str) -> None:
        """Navigate and capture GA4 /g/collect hits (GTM audit mode)."""
        if not self.page:
            await self._initialize_browser()

        # Ensure console issues list is reset
        if not hasattr(self, "gtm_console_issues"):
            self.gtm_console_issues = []

        def handle_request(request):
            try:
                url_str = request.url
                parsed = urlparse(url_str)
                req_url = (url_str or "").lower()
                if "googletagmanager.com/gtm.js" in req_url:
                    self.gtm_script_loaded = True
                    self.gtm_script_requests.append(url_str)
                if self._is_ga4_collect(parsed.hostname or "", parsed.path):
                    try:
                        post_data = ""
                        if request.method and request.method.upper() == "POST":
                            post_data = request.post_data or ""
                    except Exception:
                        post_data = ""

                    self._append_ga4_collect_events(
                        request_url=url_str,
                        query=parsed.query,
                        post_data=post_data,
                        fallback_url=url,
                    )
            except Exception:
                pass

        def handle_console(msg):
            """Capture GTM/GA4-related console errors & warnings for Error Detection."""
            try:
                msg_type = (msg.type or "").lower()
                text = msg.text or ""
                if msg_type not in ("error", "warning"):
                    return
                # Heuristic: only keep messages that look related to GTM / GA / dataLayer
                lower = text.lower()
                if any(
                    key in lower
                    for key in (
                        "googletagmanager.com",
                        "gtm.js",
                        "gtm-",
                        "google analytics",
                        "ga4",
                        "gtag(",
                        "datalayer.push",
                        "dataLayer is not defined",
                    )
                ):
                    self.gtm_console_issues.append(
                        {
                            "type": msg_type,
                            "text": text,
                        }
                    )
            except Exception:
                # Console capture is best-effort only
                pass

        # Attach listener (safe if attached multiple times — play only for this run)
        # In multi-URL mode with shared context, context-level listeners can become
        # noisy/racy across concurrent pages. Prefer page-level request listeners.
        if getattr(self, "_ga4_request_listener_attached", False) is False:
            try:
                self.page.on("request", handle_request)
                self._ga4_request_listener_attached = True
            except Exception:
                self.page.on("request", handle_request)
                self._ga4_request_listener_attached = True
        self.page.on("console", handle_console)

        # Record GTM/GA4 "queued" events even when GA/GTM loads late.
        # This makes CTA detection resilient to delayed collector calls.
        try:
            await self.page.add_init_script(
                """
                (() => {
                  try {
                    if (!Array.isArray(window.__xdrQueuedEvents)) window.__xdrQueuedEvents = [];
                    const now = () => (typeof performance !== "undefined" && performance.now ? performance.now() : Date.now());
                    const record = (src, payload) => {
                      try {
                        window.__xdrQueuedEvents.push({ ts: now(), src, payload });
                        // keep bounded to avoid memory growth
                        if (window.__xdrQueuedEvents.length > 500) window.__xdrQueuedEvents.shift();
                      } catch (e) {}
                    };

                    // dataLayer push hook (GTM)
                    window.dataLayer = window.dataLayer || [];
                    if (!window.dataLayer.__xdrHooked) {
                      const dl = window.dataLayer;
                      const origPush = dl.push ? dl.push.bind(dl) : Array.prototype.push.bind(dl);
                      const wrappedPush = function(...args) {
                        try { record("dataLayer.push", args.length === 1 ? args[0] : args); } catch (e) {}
                        return origPush(...args);
                      };
                      try { Object.defineProperty(dl, "push", { value: wrappedPush, configurable: true, writable: true }); }
                      catch (e) { dl.push = wrappedPush; }
                      dl.__xdrHooked = true;
                    }

                    // gtag hook (GA4)
                    if (!window.__xdrOrigGtag && typeof window.gtag === "function") {
                      window.__xdrOrigGtag = window.gtag;
                    }
                    if (!window.__xdrGtagHooked) {
                      const existing = typeof window.gtag === "function" ? window.gtag : null;
                      window.gtag = function(...args) {
                        try {
                          if (args && args[0] === "event") {
                            record("gtag.event", { eventName: args[1] || "", params: args[2] || {} });
                          } else {
                            record("gtag", args);
                          }
                        } catch (e) {}
                        try { return existing ? existing.apply(this, args) : undefined; } catch (e) { return undefined; }
                      };
                      window.__xdrGtagHooked = true;
                    }
                  } catch (e) {}
                })();
                """
            )
        except Exception:
            # Best-effort only; continue silently if init injection fails.
            pass

        await self._apply_tracking_consent_cookies(url)
        await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        try:
            await self.page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass

        # Best-effort cookie consent handling (many CMPs block GA/GTM until consent is granted)
        try:
            cookie_selectors = [
                'button:has-text("Accept All")',
                'button:has-text("Accept all")',
                'button:has-text("Accept")',
                'button:has-text("I Accept")',
                'button:has-text("Agree")',
                'button:has-text("Allow all")',
                'button:has-text("Allow")',
                '[aria-label*="accept" i]',
                '[id*="accept" i]',
                '[class*="accept" i]',
                '.cookie-accept',
                '#cookie-accept',
                # Some banners have a generic primary button
                '[class*="cookie" i] button',
                '[id*="cookie" i] button',
            ]
            for selector in cookie_selectors:
                try:
                    btn = self.page.locator(selector).first
                    if await btn.is_visible(timeout=800):
                        await btn.click(timeout=2000, force=True)
                        await self.page.wait_for_timeout(1500)
                        break
                except Exception:
                    continue
        except Exception:
            # Cookie handling is best-effort; continue silently
            pass

        # Basic interaction to trigger potential GA4 events (best-effort)
        try:
            await self.page.mouse.wheel(0, 800)
        except Exception:
            pass

    async def _run_gtm_tag_presence_audit(self, url: str) -> List[Dict[str, Any]]:
        """
        Inspect the DOM for GTM gtm.js script presence only (no noscript requirement).
          - PASS: script[src*="googletagmanager.com/gtm.js"] in head or body
          - FAIL: no matching GTM script in the DOM
        """
        scenarios: List[Dict[str, Any]] = []
        page = self.page
        if not page:
            return scenarios

        try:
            result = await page.evaluate(
                """
                () => {
                    const head = document.head || document.querySelector('head');
                    const body = document.body || document.querySelector('body');
                    const scriptSelector = 'script[src*="googletagmanager.com/gtm.js"]';

                    const scriptInHead = !!(head && head.querySelector(scriptSelector));
                    const scriptInBody = !!(body && body.querySelector(scriptSelector));
                    const anyScript = scriptInHead || scriptInBody;

                    return {
                        scriptInHead,
                        scriptInBody,
                        anyScript,
                    };
                }
                """
            )
        except Exception:
            # If we cannot inspect DOM, return neutral (no scenario)
            return scenarios

        script_in_head = bool(result.get("scriptInHead"))
        any_script = bool(result.get("anyScript"))
        network_gtm_loaded = bool(getattr(self, "gtm_script_loaded", False))

        if any_script:
            status = "PASS"
            details = "GTM gtm.js script tag detected in the DOM."
        elif network_gtm_loaded:
            status = "PASS"
            details = "GTM gtm.js was observed loading via network requests during this audit run."
        else:
            status = "FAIL"
            details = "No GTM gtm.js script was detected in the DOM."

        evidence: List[str] = []
        if script_in_head:
            evidence.append("GTM script found in <head>.")
        elif any_script:
            evidence.append("GTM script found outside <head> (e.g., in <body>).")
        elif network_gtm_loaded:
            script_requests = list(getattr(self, "gtm_script_requests", []) or [])
            if script_requests:
                evidence.append(f'Observed network request: {script_requests[0]}')
            else:
                evidence.append("Observed network request to googletagmanager.com/gtm.js during audit.")
        else:
            evidence.append("No <script src=\"https://www.googletagmanager.com/gtm.js?id=GTM-XXXX\"> found.")

        logger.info("GTM tag presence audit url=%s status=%s", url, status)

        scenarios.append(
            {
                "scenario_id": "gtm_tag_presence",
                "scenario_title": "GTM Tag Presence Audit",
                "status": status,
                "evidence": evidence,
                "details": details,
                "recommendation": (
                    "Keep the GTM container script loading reliably (prefer <head> for early initialization)."
                    if status == "PASS"
                    else "Add the GTM container script so gtm.js loads from googletagmanager.com on this page."
                ),
            }
        )

        return scenarios

    async def _run_gtm_library_validation(self, url: str) -> List[Dict[str, Any]]:
        """
        Validate GTM runtime objects on window:
          - window.dataLayer exists and is an Array
          - window.google_tag_manager exists (container loaded)
          - dataLayer has at least one base config/pageload push
        """
        scenarios: List[Dict[str, Any]] = []
        page = self.page
        if not page:
            return scenarios

        try:
            result = await page.evaluate(
                """
                () => {
                    const hasDataLayer = typeof window.dataLayer !== 'undefined';
                    const dataLayerIsArray = hasDataLayer && Array.isArray(window.dataLayer);
                    const dataLayerLength = hasDataLayer && dataLayerIsArray ? window.dataLayer.length : 0;
                    const hasGoogleTagManager = typeof window.google_tag_manager !== 'undefined';
                    const gtmContainerIds = hasGoogleTagManager
                        ? Object.keys(window.google_tag_manager || {}).filter(k => k.startsWith('GTM-'))
                        : [];

                    return {
                        hasDataLayer,
                        dataLayerIsArray,
                        dataLayerLength,
                        hasGoogleTagManager,
                        gtmContainerIds,
                    };
                }
                """
            )
        except Exception:
            # If JS evaluation fails, treat as no GTM library detected
            result = {
                "hasDataLayer": False,
                "dataLayerIsArray": False,
                "dataLayerLength": 0,
                "hasGoogleTagManager": False,
                "gtmContainerIds": [],
            }

        has_dl = bool(result.get("hasDataLayer"))
        dl_is_array = bool(result.get("dataLayerIsArray"))
        dl_len = int(result.get("dataLayerLength") or 0)
        has_gtm = bool(result.get("hasGoogleTagManager"))
        containers = result.get("gtmContainerIds") or []
        network_gtm_loaded = bool(getattr(self, "gtm_script_loaded", False))

        # Decide status
        if has_dl and dl_is_array and dl_len > 0 and has_gtm:
            status = "PASS"
            details = "dataLayer is initialized as an Array with at least one entry and GTM container is loaded."
        elif has_dl and dl_is_array and network_gtm_loaded:
            status = "PASS"
            details = (
                "dataLayer is initialized and GTM script load was confirmed on network. "
                "window.google_tag_manager was not exposed at evaluation time, which can occur in deferred/dynamic runtimes."
            )
        elif has_dl and dl_is_array and has_gtm:
            status = "WARN"
            details = (
                "dataLayer exists and GTM is loaded, but no pushes were observed during the audit window. "
                "Minimal implementations may only push a small number of events; verify base config/pageload pushes."
            )
        elif network_gtm_loaded:
            status = "WARN"
            details = (
                "GTM script was observed loading via network, but runtime objects were not both available at "
                "evaluation time. This can happen with delayed initialization or dynamic page states."
            )
        else:
            status = "FAIL"
            details = (
                "dataLayer and/or GTM runtime objects are not in a healthy state. "
                "This usually indicates GTM is not properly initialized on this page."
            )

        evidence: List[str] = [
            f"hasDataLayer={has_dl}",
            f"dataLayerIsArray={dl_is_array}",
            f"dataLayerLength={dl_len}",
            f"hasGoogleTagManager={has_gtm}",
            f"gtmContainerIds={containers}",
            f"gtmScriptLoadedFromNetwork={network_gtm_loaded}",
        ]

        scenarios.append(
            {
                "scenario_id": "gtm_library_validation",
                "scenario_title": "GTM Library Validation",
                "status": status,
                "evidence": evidence,
                "details": details,
                "recommendation": (
                    "GTM library and dataLayer look healthy; keep monitoring for regressions."
                    if status == "PASS"
                    else "Review GTM initialization and ensure a base dataLayer declaration (window.dataLayer = window.dataLayer || []) "
                    "and initial pushes are in place before key interactions."
                    if status == "WARN"
                    else "Implement or fix the GTM container snippet so that window.dataLayer is an Array and window.google_tag_manager is available."
                ),
            }
        )

        return scenarios

    def _generate_gtm_error_detection_scenarios(self, url: str) -> List[Dict[str, Any]]:
        """
        Build Error Detection scenarios from GTM/GA4-related console output captured during GA4-only run.
        PASS  -> no tracking-related console errors/warnings
        WARN  -> only warnings (no hard failures)
        FAIL  -> at least one error from GTM/GA/GA4 runtime
        """
        scenarios: List[Dict[str, Any]] = []
        page_label = self._page_label(url)

        issues = getattr(self, "gtm_console_issues", []) or []
        if not issues:
            scenarios.append(
                {
                    "scenario_id": "gtm_error_detection",
                    "scenario_title": "GTM / GA4 Error Detection",
                    "status": "PASS",
                    "evidence": ["No GTM/GA4-related console errors or warnings detected during the audit window."],
                    "details": f"[{page_label}] Console is clean of GTM/GA4-related errors and warnings.",
                    "recommendation": "Keep monitoring browser console for GTM/GA4 errors during deployments.",
                }
            )
            return scenarios

        # Partition issues by severity
        errors = [i for i in issues if i.get("type") == "error"]
        warnings = [i for i in issues if i.get("type") == "warning"]

        if errors:
            status = "FAIL"
            details = f"[{page_label}] One or more GTM/GA4-related console errors were detected; these may break tracking."
        else:
            status = "WARN"
            details = f"[{page_label}] Only GTM/GA4-related console warnings were detected; tracking may still function but should be reviewed."

        evidence_lines: List[str] = []
        for item in issues[:20]:
            evidence_lines.append(f"[{item.get('type','?').upper()}] {item.get('text','')}")
        if len(issues) > 20:
            evidence_lines.append(f"... and {len(issues) - 20} more console messages.")

        scenarios.append(
            {
                "scenario_id": "gtm_error_detection",
                "scenario_title": "GTM / GA4 Error Detection",
                "status": status,
                "evidence": evidence_lines,
                "details": details,
                "recommendation": (
                    "Investigate and fix the reported GTM/GA4 console errors before relying on analytics data."
                    if status == "FAIL"
                    else "Review GTM/GA4 console warnings and clean up non-critical issues to improve tracking robustness."
                ),
            }
        )

        return scenarios

    async def _prevent_default_next_submit_for_cta_click(self, button) -> None:
        """
        Block the browser's default form submission once for this element's form.
        Click still fires so GTM/GA4 click triggers can be verified without a real POST/navigation.
        Note: handlers that send Ajax on submit (e.g. Contact Form 7) may still run; this stops
        the native submit action only.
        """
        try:
            await button.evaluate(
                """(el) => {
                  const form = el.form || (el.closest && el.closest('form'));
                  if (!form) return;
                  form.addEventListener(
                    'submit',
                    (e) => { e.preventDefault(); },
                    { capture: true, once: true }
                  );
                }"""
            )
        except Exception:
            pass

    async def _cta_element_triggers_form_submit(self, button) -> bool:
        """True if this control is a submit button (including <button> with implicit submit type)."""
        try:
            return bool(
                await button.evaluate(
                    """(el) => {
                      const tag = (el.tagName || '').toLowerCase();
                      if (tag === 'input') {
                        const t = (el.getAttribute('type') || '').toLowerCase();
                        return t === 'submit' || t === 'image';
                      }
                      if (tag === 'button') {
                        const t = (el.getAttribute('type') || 'submit').toLowerCase();
                        return t === 'submit';
                      }
                      return false;
                    }"""
                )
            )
        except Exception:
            return False

    async def _run_gtm_cta_checks(self, url: str) -> List[Dict[str, Any]]:
        """Click ALL CTAs and verify GA4 events fire via GTM."""
        scenarios: List[Dict[str, Any]] = []
        page = self.page
        if not page:
            return scenarios

        from core.interaction.discovery.platform_utils import prescriptive_probe_context
        from core.interaction.probes.prescriptive_probe import enrich_gtm_cta_scenario_prescriptive

        prescriptive_mode, platform = prescriptive_probe_context(
            getattr(self, "discovery_mode", "off") or "off",
            self.audit_type or "launch",
        )
        cta_prescriptive_ctx: Dict[str, Any] = {
            "label": "",
            "ga4_events": [],
            "datalayer_pushes": [],
            "href": "",
        }

        def _append_gtm_cta_scenario(scenario: Dict[str, Any]) -> None:
            fk = str(cta_prescriptive_ctx.get("interaction_filter_key") or "").strip()
            if fk:
                scenario["interaction_filter_key"] = fk
            meta = cta_prescriptive_ctx.get("element_metadata")
            if isinstance(meta, dict) and meta:
                scenario["element_metadata"] = dict(meta)
            scenario["source_url"] = url
            # Standardize FAIL/WARN reason_code (Phase 3B) without changing status thresholds.
            status_u = str(scenario.get("status") or "").upper()
            if status_u in ("FAIL", "WARN") and not scenario.get("reason_code"):
                sid = str(scenario.get("scenario_id") or "")
                if "delayed_collect" in sid:
                    scenario["reason_code"] = "delayed_collect"
                elif "unknown_event" in sid:
                    scenario["reason_code"] = "unknown_event"
                elif "missing" in sid:
                    scenario["reason_code"] = "no_tracking_request"
            if status_u in ("FAIL", "WARN") and scenario.get("reason_code") and not scenario.get("miss_reason"):
                scenario["miss_reason"] = str(scenario.get("details") or "").strip() or None
            if prescriptive_mode:
                scenario = enrich_gtm_cta_scenario_prescriptive(
                    scenario,
                    label=str(cta_prescriptive_ctx.get("label") or ""),
                    section_heading=str(cta_prescriptive_ctx.get("section_heading") or ""),
                    ga4_events=list(cta_prescriptive_ctx.get("ga4_events") or []),
                    datalayer_pushes=list(cta_prescriptive_ctx.get("datalayer_pushes") or []),
                    href=str(cta_prescriptive_ctx.get("href") or ""),
                    platform=platform,
                )
            scenarios.append(scenario)

        audit_log = getattr(self, "audit_logger", None) or logger
        normalize = lambda u: (u or "").replace("https://", "").replace("http://", "").rstrip("/")
        is_first_page = normalize(url) == normalize(self.base_url or url)

        from util.inventory_utils import (
            collect_cta_locators_from_inventory,
            discovery_selector,
            filter_keys_in_inventory_pairs,
            inventory_card_context,
            inventory_control_label,
            supplement_resolved_inventory_pairs,
        )
        from core.audit.interaction_scope import scoped_cta_filter_keys
        from core.interaction.cta_engine import _aep_cta_subtype_key

        scope_runner = getattr(self, "interaction_scope_runner", None)
        cta_filter_keys = scoped_cta_filter_keys(scope_runner)

        inventory = list(getattr(self, "_interaction_inventory", None) or [])
        try:
            normalize_url = lambda u: (u or "").replace("https://", "").replace("http://", "").rstrip("/").lower()
            if page.url and normalize_url(page.url) != normalize_url(url):
                await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                await page.wait_for_timeout(500)
        except Exception:
            pass
        try:
            await page.evaluate("window.scrollTo(0, 0)")
            await page.wait_for_timeout(400)
        except Exception:
            pass
        if cta_filter_keys:
            inventory_pairs = await collect_cta_locators_from_inventory(
                page,
                inventory,
                filter_keys=cta_filter_keys,
            )
            inventory_pairs = await supplement_resolved_inventory_pairs(
                page,
                inventory,
                inventory_pairs,
                cta_filter_keys,
            )
        else:
            inventory_pairs = await collect_cta_locators_from_inventory(page, inventory)
        self._auditable_interaction_filter_keys = filter_keys_in_inventory_pairs(inventory_pairs)
        use_inventory_cta = bool(inventory_pairs)

        # Broad selector set: include anchors that act like buttons (many sites do not use role="button")
        # We rely on downstream heuristics to reduce nav/menu noise.
        locator = page.locator(
            "button, input[type='button'], input[type='submit'], "
            "a[role='button'], [role='button'], "
            "a[href], "
            "[data-cta], [data-testid*='cta' i], [data-testid*='button' i], "
            "[class*='btn' i], [class*='button' i], [class*='cta' i]"
        )
        if use_inventory_cta:
            audit_log.info(
                "GTM CTA using interaction inventory (%s visible candidates)",
                len(inventory_pairs),
            )
            total_found = len(inventory_pairs)
        else:
            total_found = await locator.count()
        skipped_duplicate = 0
        skipped_hidden = 0
        skipped_low_score = 0
        skipped_nav = 0
        skipped_empty_text = 0
        skipped_out_of_scope = 0
        skipped_book_appointment_cap = 0
        actually_clicked = 0
        allowed_cta_keys = (
            {str(k).strip().lower() for k in cta_filter_keys if str(k).strip()}
            if cta_filter_keys
            else None
        )

        async def _restore_original_page(original_url: str) -> None:
            """
            After clicking a CTA, the page may navigate or open a new tab.
            Restore to original_url so subsequent CTAs can still be audited.
            """
            try:
                ctx = page.context
                # Close any popup/new tabs (keep the main page)
                try:
                    for p in list(getattr(ctx, "pages", []) or []):
                        if p is not page:
                            try:
                                await p.close()
                            except Exception:
                                pass
                except Exception:
                    pass

                # Navigate back if URL changed; otherwise no-op
                try:
                    if page.url != original_url:
                        try:
                            await page.go_back(timeout=8000)
                        except Exception:
                            await page.goto(original_url, wait_until="domcontentloaded", timeout=60000)
                        try:
                            await page.wait_for_load_state("networkidle", timeout=8000)
                        except Exception:
                            pass
                except Exception:
                    pass
            except Exception:
                pass

        async def _safe_button_text(button) -> str:
            """
            Avoid Locator.inner_text() timeouts on dynamic/detached nodes by pulling text via JS.
            """
            try:
                txt = await button.evaluate(
                    """(el) => {
                      const v = (x) => (typeof x === "string" ? x : "");
                      return v(el.innerText) || v(el.textContent) || v(el.value) || v(el.getAttribute && el.getAttribute("aria-label")) || "";
                    }"""
                )
                return (txt or "").strip()
            except Exception:
                return ""

        # Helper function to check if button text is a number only
        def is_number_only(text: str) -> bool:
            text_stripped = text.strip()
            if not text_stripped:
                return False
            try:
                float(text_stripped)
                return True
            except ValueError:
                return False

        async def hidden_or_cloned_reason(button) -> Tuple[bool, str]:
            """
            Skip CTAs that are in hidden/cloned DOM regions (carousel duplicates, hidden responsive variants, etc.)
            Returns (should_skip, matched_class) where matched_class is the ancestor's className that triggered the skip.
            """
            try:
                res = await button.evaluate(
                    """(el) => {
                      // IMPORTANT: avoid false positives like "overflow-hidden".
                      // We only treat explicit tokens like "hidden" / "d-none" as hidden.
                      const hasToken = (node, tok) => {
                        try {
                          if (node && node.classList && typeof node.classList.contains === "function") {
                            return node.classList.contains(tok);
                          }
                          const cls = (node && node.className) ? String(node.className) : "";
                          if (!cls) return false;
                          const parts = cls.split(/\\s+/g).filter(Boolean);
                          return parts.indexOf(tok) !== -1;
                        } catch (e) { return false; }
                      };

                      const isCloneOrDuplicate = (node) => {
                        try {
                          return hasToken(node, "swiper-slide-duplicate") || hasToken(node, "clone") || hasToken(node, "cloned");
                        } catch (e) { return false; }
                      };

                      const isExplicitlyHidden = (node) => {
                        try {
                          if (!node) return false;
                          if (node.hidden === true) return true;
                          const ariaHidden = (node.getAttribute && node.getAttribute("aria-hidden")) || "";
                          if (String(ariaHidden).toLowerCase() === "true") return true;
                          return (
                            hasToken(node, "hidden") ||
                            hasToken(node, "d-none") ||
                            hasToken(node, "invisible") ||
                            hasToken(node, "sr-only") ||
                            hasToken(node, "visually-hidden")
                          );
                        } catch (e) { return false; }
                      };

                      let cur = el;
                      while (cur && cur !== document.documentElement) {
                        const cls = cur.className || "";
                        if (isCloneOrDuplicate(cur) || isExplicitlyHidden(cur)) return [true, cls];
                        const st = window.getComputedStyle(cur);
                        if (st && (st.display === "none" || st.visibility === "hidden")) {
                          return [true, (cls && typeof cls === "string" ? cls : "(no class)")];
                        }
                        cur = cur.parentElement;
                      }
                      return [false, ""];
                    }"""
                )
                if isinstance(res, (list, tuple)) and len(res) == 2:
                    return bool(res[0]), str(res[1] or "")
                return False, ""
            except Exception:
                return False, ""

        async def _element_facts(el) -> Dict[str, Any]:
            """Fast, JS-based extraction to avoid repeated locator calls/timeouts."""
            try:
                return await el.evaluate(
                    """(node) => {
                      const txt = (node.innerText || node.textContent || node.value || node.getAttribute?.('aria-label') || '').trim();
                      const cls = (node.getAttribute?.('class') || '').toString();
                      const href = (node.getAttribute?.('href') || '').toString();
                      const role = (node.getAttribute?.('role') || '').toString();
                      const tag = (node.tagName || '').toLowerCase();
                      const type = (node.getAttribute?.('type') || '').toLowerCase();
                      const dataCta = node.hasAttribute?.('data-cta') ? '1' : '';
                      const ariaHaspopup = (node.getAttribute?.('aria-haspopup') || '').toString().toLowerCase();
                      let inNav = false;
                      let inFooter = false;
                      let cur = node;
                      let depth = 0;
                      while (cur && depth < 8) {
                        const t = (cur.tagName || '').toLowerCase();
                        const c = (cur.getAttribute?.('class') || '').toString().toLowerCase();
                        const id = (cur.getAttribute?.('id') || '').toString().toLowerCase();
                        const al = (cur.getAttribute?.('aria-label') || '').toString().toLowerCase();
                        if (t === 'footer' || /\\bfooter\\b/.test(c + ' ' + id)) inFooter = true;
                        if (t === 'nav' || t === 'header') inNav = true;
                        if (/(\\bnav\\b|\\bnavbar\\b|\\bnavigation\\b|\\bmenu\\b|\\bmega-?menu\\b)/i.test(c + ' ' + id + ' ' + al)) inNav = true;
                        cur = cur.parentElement;
                        depth++;
                      }
                      return { txt, cls, href, role, tag, type, dataCta, inNav, inFooter, ariaHaspopup };
                    }"""
                )
            except Exception:
                return {
                    "txt": "",
                    "cls": "",
                    "href": "",
                    "role": "",
                    "tag": "",
                    "type": "",
                    "dataCta": "",
                    "inNav": False,
                    "inFooter": False,
                    "ariaHaspopup": "",
                }

        def _looks_like_ui_control(text_lower: str, class_lower: str) -> bool:
            if text_lower in {"next", "previous", "prev", "back", "close", "×", "<", ">", "ok", "cancel"}:
                return True
            if any(k in class_lower for k in ("pagination", "pager", "carousel__", "swiper-button", "slick-arrow")):
                # allow if it still looks like a real CTA based on text (handled by scoring);
                # treat these as controls when text is short/arrow-like.
                if len(text_lower) <= 5 or text_lower in {"next", "prev", "back"}:
                    return True
            return False

        def _looks_like_combined_cta_text(text_lower: str) -> bool:
            """
            Exclude merged CTA labels from grouped/overlay DOM text (e.g., "get started learn more").
            These are not a single clickable CTA and cause false-negative audit rows.
            """
            try:
                normalized = re.sub(r"\s+", " ", (text_lower or "").strip().lower())
                if not normalized:
                    return False

                # Known bad merge observed on xerabank hero CTA blocks.
                if "get started learn more" in normalized:
                    return True

                phrases = (
                    "get started",
                    "learn more",
                    "talk to us",
                    "open account",
                    "view plans",
                    "explore business",
                )
                hits = sum(1 for p in phrases if p in normalized)
                if hits >= 2 and len(normalized.split()) >= 4:
                    return True
            except Exception:
                return False
            return False

        def _cta_score(text_lower: str, tag: str, role: str, type_attr: str, href: str, class_lower: str, data_cta: str) -> int:
            score = 0
            if tag in {"button"}:
                score += 4
            if tag == "input" and type_attr in {"button", "submit", "image"}:
                score += 4
            if role == "button":
                score += 2
            if data_cta:
                score += 3
            if href and href.strip() and href.strip().lower() not in {"#", "javascript:void(0)", "javascript:void(0);"}:
                score += 2
            if any(k in class_lower for k in ("btn", "button", "cta")):
                score += 2
            action_keywords = (
                "get", "start", "learn", "explore", "see", "view", "read", "browse", "order",
                "find", "schedule", "book", "talk", "contact", "request", "download", "buy", "shop",
                "cost", "quote", "sample", "inspiration", "gallery", "support"
            )
            if any(k in text_lower for k in action_keywords):
                score += 2
            # Longer, descriptive CTA labels are usually higher intent than 1–2 word nav links.
            if 10 <= len(text_lower) <= 60:
                score += 1
            return score

        def _has_valid_href(h: str) -> bool:
            try:
                low = (h or "").strip().lower()
                return bool(low) and not low.startswith(("mailto:", "tel:", "javascript:")) and low not in {"#"}
            except Exception:
                return False

        def _event_matches_cta_text(ev: Dict[str, Any], cta_text: str) -> bool:
            """
            Robustly match a GA4 event to a clicked CTA when implementations store CTA label
            in custom params (e.g., embedur uses ep.event_details='Book a Discovery Call').
            """
            try:
                t = (cta_text or "").strip().lower()
                if not t:
                    return False
                params = ev.get("parameters") or {}
                # High-signal keys first (common conventions + observed on embedur)
                candidate_keys = (
                    "ep.event_details",
                    "ep.event_detail",
                    "ep.event_label",
                    "ep.link_text",
                    "ep.link_name",
                    "ep.cta_text",
                    "ep.cta",
                    "ep.button_text",
                )
                for k in candidate_keys:
                    v = params.get(k)
                    if isinstance(v, str) and t in v.lower():
                        return True
                # Fallback: scan all ep.* values for the CTA text
                for k, v in (params or {}).items():
                    if not isinstance(k, str) or not k.startswith("ep."):
                        continue
                    if isinstance(v, str) and t in v.lower():
                        return True
            except Exception:
                return False
            return False

        def _queued_matches_cta_text(queued: List[Dict[str, Any]], cta_text: str) -> Tuple[bool, str]:
            """
            Match a clicked CTA against queued gtag/dataLayer evidence captured via add_init_script.
            Returns (matched, evidence_line).
            """
            try:
                t = (cta_text or "").strip().lower()
                if not t:
                    return (False, "")

                # Prefer gtag.event records, then fall back to scanning any queued payload strings.
                for e in queued or []:
                    if not isinstance(e, dict):
                        continue
                    src = str(e.get("src") or "")
                    payload = e.get("payload")
                    if src == "gtag.event" and isinstance(payload, dict):
                        ev_name = str(payload.get("eventName") or "").strip()
                        params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
                        # Match by common CTA text params, then scan all string params.
                        for k in (
                            "event_details",
                            "event_detail",
                            "event_label",
                            "link_text",
                            "link_name",
                            "cta_text",
                            "cta",
                            "button_text",
                        ):
                            v = params.get(k)
                            if isinstance(v, str) and t in v.lower():
                                return (True, f'Queued gtag.event "{ev_name or "unknown_event"}" matched via {k}')
                        for k, v in (params or {}).items():
                            if isinstance(v, str) and t in v.lower():
                                return (True, f'Queued gtag.event "{ev_name or "unknown_event"}" matched via params.{k}')

                        # Some implementations embed CTA text in the event name itself.
                        if ev_name and t in ev_name.lower():
                            return (True, f'Queued gtag.event name "{ev_name}" contained CTA text')

                # Fallback: stringify payloads (best-effort) for dataLayer.push or generic gtag calls.
                for e in queued or []:
                    if not isinstance(e, dict):
                        continue
                    src = str(e.get("src") or "")
                    payload = e.get("payload")
                    try:
                        s = json.dumps(payload, ensure_ascii=False) if not isinstance(payload, str) else payload
                    except Exception:
                        s = str(payload or "")
                    if s and t in s.lower():
                        return (True, f"Queued {src or 'event'} payload contained CTA text")
            except Exception:
                return (False, "")
            return (False, "")

        async def _cta_click_signature(btn) -> List[str]:
            """
            Return compact evidence lines to identify which CTA instance was clicked,
            especially inside sliders/carousels (multiple identical CTAs).
            """
            try:
                sig = await btn.evaluate(
                    """(el) => {
                      const s = (x) => (typeof x === 'string' ? x : '');
                      const cleanText = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                      const findNearestHeading = (node) => {
                        try {
                          const headingSelector = 'h1,h2,h3,h4,h5,h6';
                          let cur = node;
                          while (cur) {
                            if (cur.querySelector) {
                              const h = cur.querySelector(headingSelector);
                              const ht = h ? cleanText(h.innerText || h.textContent) : '';
                              if (ht) return ht.substring(0, 120);
                            }
                            const parent = cur.parentElement;
                            if (parent) {
                              let sib = cur.previousElementSibling;
                              while (sib) {
                                if (sib.matches && sib.matches(headingSelector)) {
                                  const t = cleanText(sib.innerText || sib.textContent);
                                  if (t) return t.substring(0, 120);
                                }
                                if (sib.querySelector) {
                                  const hs = sib.querySelector(headingSelector);
                                  const st = hs ? cleanText(hs.innerText || hs.textContent) : '';
                                  if (st) return st.substring(0, 120);
                                }
                                sib = sib.previousElementSibling;
                              }
                            }
                            cur = parent;
                          }
                        } catch (e) {}
                        return '';
                      };
                      const rect = el.getBoundingClientRect ? el.getBoundingClientRect() : { x: 0, y: 0, width: 0, height: 0 };
                      const href = s(el.getAttribute && el.getAttribute('href'));
                      const id = s(el.getAttribute && el.getAttribute('id'));
                      const cls = s(el.getAttribute && el.getAttribute('class'));
                      const nearestHeading = findNearestHeading(el);

                      const closest = (sel) => (el.closest ? el.closest(sel) : null);
                      const slide =
                        closest('[data-swiper-slide-index]') ||
                        closest('[data-slick-index]') ||
                        closest('.swiper-slide') ||
                        closest('.slick-slide') ||
                        closest('[data-slide]') ||
                        closest('[class*=\"slide\"]');

                      const slideIndex =
                        (slide && (slide.getAttribute('data-swiper-slide-index') || slide.getAttribute('data-slick-index') || slide.getAttribute('data-slide'))) || '';
                      const slideCls = s(slide && slide.getAttribute && slide.getAttribute('class'));

                      const carousel =
                        closest('.swiper') ||
                        closest('.slick-slider') ||
                        closest('[class*=\"carousel\"]') ||
                        closest('[class*=\"slider\"]');
                      const carouselCls = s(carousel && carousel.getAttribute && carousel.getAttribute('class'));

                      const isVisible = (() => {
                        try {
                          const st = window.getComputedStyle(el);
                          return st && st.display !== 'none' && st.visibility !== 'hidden' && st.opacity !== '0';
                        } catch (e) { return true; }
                      })();

                      return {
                        href, id, cls, slideIndex, slideCls, carouselCls, isVisible, nearestHeading,
                        rect: {
                          x: Math.round(rect.x || 0),
                          y: Math.round(rect.y || 0),
                          w: Math.round(rect.width || 0),
                          h: Math.round(rect.height || 0),
                        }
                      };
                    }"""
                )
            except Exception:
                return ["Clicked element signature: unavailable"]

            def _c(v: Any, n: int = 120) -> str:
                try:
                    return (str(v or "")).strip().replace("\n", " ")[:n]
                except Exception:
                    return ""

            href_v = _c(sig.get("href"))
            id_v = _c(sig.get("id"))
            cls_v = _c(sig.get("cls"), 140)
            slide_idx = _c(sig.get("slideIndex"), 32)
            slide_cls = _c(sig.get("slideCls"), 140)
            car_cls = _c(sig.get("carouselCls"), 140)
            rect = sig.get("rect") or {}
            rect_s = f"({rect.get('x')},{rect.get('y')},{rect.get('w')},{rect.get('h')})"
            visible_s = "Yes" if bool(sig.get("isVisible")) else "No"

            heading_v = _c(sig.get("nearestHeading"), 120)
            lines = [
                f"Clicked element: href={href_v or 'N/A'} id={id_v or 'N/A'}",
                f"Clicked element class: {cls_v or 'N/A'}",
                f"Clicked element rect(x,y,w,h): {rect_s} visible={visible_s}",
            ]
            if heading_v:
                lines.append(f'Section: "{heading_v}"')
            if slide_idx or slide_cls:
                lines.append(f"Slide: index={slide_idx or 'N/A'} class={slide_cls or 'N/A'}")
            if car_cls:
                lines.append(f"Carousel/container class: {car_cls}")
            return lines[:8]

        # GA4 hit name: prefer eventName, then en/event_name (align with gtm.py-style strict CTA proof).
        def _ga4_hit_event_norm(ev: Dict[str, Any]) -> str:
            raw = (
                (ev.get("eventName") or ev.get("en") or ev.get("event_name") or "")
                .strip()
            )
            return _normalize_ga4_cta_event_name(raw)

        false_positive_names = set(GA4_CTA_BASELINE_EVENT_NAMES)

        def _baseline_norm_token(n: str) -> str:
            return _normalize_ga4_cta_event_name(n)

        false_positive_norm = {_baseline_norm_token(n) for n in false_positive_names}

        def _is_non_cta_baseline_ga4_norm(norm_name: str) -> bool:
            return _is_non_cta_baseline_ga4_event_name(norm_name)

        def _is_valid_cta_click_proof_norm(norm_name: str) -> bool:
            return is_ga4_cta_click_proof_event_name(norm_name)

        def filter_false_positive_events(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            """Drop scroll/page_view/engagement-style hits so they cannot count as CTA proof."""
            filtered: List[Dict[str, Any]] = []
            for event in events:
                n = _ga4_hit_event_norm(event)
                if not _is_non_cta_baseline_ga4_norm(n):
                    filtered.append(event)
            return filtered

        # Build a ranked candidate list, then click the best ones.
        candidates: List[Dict[str, Any]] = []
        seen_keys: set = set()

        if use_inventory_cta:
            button_sources = [
                (idx, pair[0], pair[1])
                for idx, pair in enumerate(inventory_pairs)
            ]
        else:
            button_sources = [
                (i, locator.nth(i), None)
                for i in range(total_found)
            ]

        for i, button, inv_item in button_sources:
            try:
                visible = await button.is_visible()
            except Exception:
                visible = False
            if not visible and use_inventory_cta:
                try:
                    await button.scroll_into_view_if_needed(timeout=2500)
                    await page.wait_for_timeout(150)
                    visible = await button.is_visible()
                except Exception:
                    visible = False
            if not visible:
                skipped_hidden += 1
                continue

            facts = await _element_facts(button)
            button_text = (facts.get("txt") or "").strip()
            if not button_text and inv_item and isinstance(inv_item, dict):
                button_text = inventory_control_label(inv_item)
            if not button_text:
                skipped_empty_text += 1
                continue

            text_lower = button_text.strip().lower()
            if is_number_only(button_text):
                continue
            if _looks_like_combined_cta_text(text_lower):
                skipped_duplicate += 1
                audit_log.info(f"Skipped merged CTA text node: '{button_text}'")
                continue

            class_lower = (facts.get("cls") or "").lower()
            href = (facts.get("href") or "").strip()
            href_low = href.lower()
            if href_low.startswith(("tel:", "mailto:")):
                continue
            if "wa.me" in href_low or "whatsapp.com" in href_low:
                continue
            role = (facts.get("role") or "").strip().lower()
            tag = (facts.get("tag") or "").strip().lower()
            type_attr = (facts.get("type") or "").strip().lower()
            data_cta = (facts.get("dataCta") or "").strip()
            in_nav = bool(facts.get("inNav"))
            in_footer = bool(facts.get("inFooter"))
            aria_haspopup = str(facts.get("ariaHaspopup") or "").strip().lower()
            nav_allowed = (
                in_nav
                and is_first_page
                and text_lower
                in {
                    "home",
                    "services",
                    "account",
                    "contact",
                }
            )
            
            # Skip obvious UI controls
            if _looks_like_ui_control(text_lower, class_lower):
                continue

            # Skip hidden/cloned elements (carousel duplicates, hidden responsive markup, etc.)
            should_skip_hidden, matched_class = await hidden_or_cloned_reason(button)
            if should_skip_hidden:
                skipped_hidden += 1
                audit_log.info(
                    f"Skipped hidden/cloned CTA: '{button_text}' — ancestor has class '{matched_class}'"
                )
                continue

            # Dedupe by label + href + card context (doctor name, section, etc.).
            card_context = await read_cta_card_context(button)
            if inv_item and isinstance(inv_item, dict):
                inv_ctx = inventory_card_context(inv_item)
                if inv_ctx:
                    card_context = inv_ctx
            try:
                from core.audit.engines.launch import read_cta_label_fields

                label_fields = await read_cta_label_fields(button)
                action_label = str(label_fields.get("action_label") or "").strip()
                section_heading = str(label_fields.get("section_heading") or "").strip()
                if section_heading:
                    card_context = section_heading
                elif not card_context and action_label:
                    card_context = ""
            except Exception:
                action_label = ""
            if not action_label:
                action_label = button_text
            inv_for_key = inv_item
            if inv_item and isinstance(inv_item, dict):
                inv_meta = inv_item.get("element_metadata") or {}
                inv_element = inv_item.get("element") or {}
                inv_class = str(inv_element.get("class") or inv_meta.get("class") or class_lower).lower()
            else:
                inv_class = class_lower
            if "team-card" in inv_class or "team-card" in class_lower:
                inv_for_key = {
                    "interaction_filter_key": "card_click",
                    "element": {"tag": tag, "class": facts.get("cls") or inv_class},
                    "element_metadata": {"section_heading": card_context},
                }
            interaction_filter_key = _aep_cta_subtype_key(
                inv_for_key,
                label=action_label,
                section=card_context,
                tag=tag,
                role=role,
                scoped_keys=cta_filter_keys,
            )
            inv_classified_key = str((inv_item or {}).get("interaction_filter_key") or "").strip().lower()
            if inv_classified_key and (
                not allowed_cta_keys or inv_classified_key in allowed_cta_keys
            ):
                interaction_filter_key = inv_classified_key
            inv_meta = (inv_item or {}).get("element_metadata") or {} if isinstance(inv_item, dict) else {}
            link_kind = str(inv_meta.get("link_kind") or "").strip().lower()
            interaction_kind = str(inv_meta.get("interaction_kind") or "").strip().lower()
            # Segregation overrides beat stale discovery keys (e.g. team-card stored as button_click).
            if "team-card" in inv_class or "team-card" in class_lower:
                interaction_filter_key = "card_click"
            elif (
                interaction_kind in {"hover_dropdown", "dropdown"}
                or aria_haspopup in {"true", "menu", "listbox"}
                or "nav-dropdown-toggle" in class_lower
                or "dropdown-toggle" in class_lower
                or "menu-toggle" in class_lower
            ):
                interaction_filter_key = "hover_dropdown"
            elif link_kind == "text_link" or interaction_kind == "text_link":
                interaction_filter_key = "text_link"
            elif (
                tag == "a"
                and (in_nav or in_footer)
                and interaction_filter_key in {"button_click", "cta", ""}
            ):
                interaction_filter_key = "text_link"
            scoped_allow = (
                in_nav
                and (not is_first_page)
                and allowed_cta_keys
                and interaction_filter_key in allowed_cta_keys
                and interaction_filter_key
                in {"logo_home", "text_link", "cta", "button_click", "card_click"}
            )
            if in_nav and (not is_first_page) and not scoped_allow:
                skipped_nav += 1
                continue
            if allowed_cta_keys and interaction_filter_key not in allowed_cta_keys:
                skipped_out_of_scope += 1
                continue
            if interaction_filter_key in {"hover_dropdown", "dropdown"}:
                skipped_out_of_scope += 1
                continue
            placement = await read_cta_placement(button)
            resolved_href = ""
            if href:
                try:
                    resolved_href = self._resolved_href_for_cta(url, href)
                except Exception:
                    resolved_href = href
            href_part = (resolved_href or href or "").strip().lower()
            if href_part:
                structural_sig = href_part
            else:
                cls_sig = re.sub(r"\s+", " ", class_lower).strip()
                cls_sig = "|".join(sorted(set([c for c in cls_sig.split(" ") if c][:4])))
                structural_sig = f"{tag}|{role}|{type_attr}|{data_cta}|{cls_sig}"
            dedupe_label = (action_label or button_text).strip().lower()
            discovery_id = str((inv_item or {}).get("discovery_id") or "").strip()
            if discovery_id:
                dedupe_key = f"inv::{discovery_id}"
            else:
                dedupe_key = cta_dedupe_key(dedupe_label, href_part, structural_sig, card_context)
            if dedupe_key in seen_keys:
                skipped_duplicate += 1
                audit_log.info(
                    f"Skipped duplicate CTA: '{button_text}'"
                    + (f" (context: {card_context})" if card_context else " (same text+href/context)")
                )
                continue

            score = _cta_score(text_lower, tag, role, type_attr, href, class_lower, data_cta)
            if use_inventory_cta and inv_item:
                score = max(score, 3)
            if interaction_filter_key == "card_click" or "team-card" in class_lower:
                score = max(score, 4)
            if inv_classified_key and (
                not allowed_cta_keys or inv_classified_key in allowed_cta_keys
            ):
                score = max(score, 3)
            # First page only: force-enable top nav links even though they score low by design.
            if nav_allowed and score < 3:
                score = 3
            if score < 3:
                skipped_low_score += 1
                continue

            seen_keys.add(dedupe_key)
            valid_href = _has_valid_href(resolved_href or href)
            inv_selector = discovery_selector(inv_item) if inv_item else ""
            candidates.append({
                "text": button_text,
                "raw_text": button_text,
                "action_label": action_label,
                "card_context": card_context,
                "placement": placement,
                "display_label": cta_display_label(action_label, card_context),
                "interaction_filter_key": interaction_filter_key,
                "href": href,
                "resolved_href": resolved_href,
                "class": facts.get("cls") or "",
                "score": score,
                "valid_href": valid_href,
                "tag": tag,
                "role": role,
                "locator_nth": i if not use_inventory_cta else None,
                "inventory_selector": inv_selector,
                "inventory_item": inv_item if use_inventory_cta else inv_for_key,
            })

        # Click the best-ranked CTAs first (more likely to be "real").
        # Prioritize highest-value CTAs (e.g., "Book a Discovery Call") before generic
        # score sorting so modal/page state changes do not hide them later.
        def _cta_priority_bucket(text: str) -> int:
            t = (text or "").strip().lower()
            if "book a discovery call" in t:
                return 3
            if any(k in t for k in ("book", "schedule", "demo", "talk", "contact", "start")):
                return 2
            return 1

        # Stable sort: priority, score desc, valid href first, then text/href
        candidates.sort(
            key=lambda x: (
                int(_cta_priority_bucket(x.get("text") or "")),
                int(x.get("score", 0)),
                1 if x.get("valid_href") else 0,
                (x.get("text") or "").strip().lower(),
                (x.get("resolved_href") or x.get("href") or "").strip().lower(),
            ),
            reverse=True,
        )
        book_appointment_before_cap = sum(
            1
            for c in candidates
            if normalize_book_appointment_label((c.get("text") or "").lower())
            == BOOK_APPOINTMENT_LABEL_KEY
        )
        candidates, skipped_book_appointment_cap = cap_book_appointment_cta_candidates(candidates)
        audit_log.info("CTA candidate selection:")
        audit_log.info(f"  Total candidates in DOM: {total_found}")
        audit_log.info(f"  Skipped (nav/header/menu): {skipped_nav}")
        audit_log.info(f"  Skipped (hidden/cloned): {skipped_hidden}")
        audit_log.info(f"  Skipped (duplicate text+href/context): {skipped_duplicate}")
        audit_log.info(f"  Skipped (low score): {skipped_low_score}")
        if skipped_empty_text:
            audit_log.info(f"  Skipped (empty label/text): {skipped_empty_text}")
        if skipped_out_of_scope:
            audit_log.info(f"  Skipped (out of interaction scope): {skipped_out_of_scope}")
        if skipped_book_appointment_cap:
            kept = min(book_appointment_before_cap, MAX_BOOK_APPOINTMENT_CTA_AUDITS)
            audit_log.info(
                f"  Capped Book Appointment audits: kept {kept} "
                f"of {book_appointment_before_cap} unique Book Appointment CTAs "
                f"(max {MAX_BOOK_APPOINTMENT_CTA_AUDITS})"
            )
            audit_log.info(f"  Skipped (Book Appointment cap): {skipped_book_appointment_cap}")
        
        max_cta_clicks = int(os.getenv("AUDIT_MAX_CTA_CLICKS", "60"))
        if len(candidates) > max_cta_clicks:
            audit_log.info(
                f"  Capped total CTA click audits from {len(candidates)} to {max_cta_clicks} "
                f"(max {max_cta_clicks}, highest priority/score first)"
            )
            candidates = candidates[:max_cta_clicks]

        audit_log.info(f"  Will click/audit: {len(candidates)}")

        original_url = page.url
        cta_timing = get_cta_audit_timing()
        for cta in candidates:
            text = (cta.get("raw_text") or cta.get("text") or "").strip() or "<no text>"
            card_context = (cta.get("card_context") or "").strip()
            action_label = (cta.get("action_label") or "").strip() or text
            label = (cta.get("display_label") or "").strip() or cta_display_label(action_label, card_context)
            filter_key = str(cta.get("interaction_filter_key") or "").strip() or "button_click"
            inv_item = cta.get("inventory_item") if isinstance(cta.get("inventory_item"), dict) else None
            element_metadata: Dict[str, Any] = {
                "control_label": action_label or label,
                "section_heading": card_context,
            }
            if inv_item:
                inv_meta = inv_item.get("element_metadata") or {}
                inv_element = inv_item.get("element") or {}
                for signal in ("link_kind", "placement_id", "nav_role", "interaction_kind"):
                    if inv_meta.get(signal) and not element_metadata.get(signal):
                        element_metadata[signal] = inv_meta[signal]
                for signal in ("tag", "href", "selector", "class"):
                    if inv_element.get(signal) and not element_metadata.get(signal):
                        element_metadata[signal] = inv_element[signal]
            else:
                element_metadata["tag"] = cta.get("tag") or ""
                element_metadata["class"] = cta.get("class") or ""
            cta_prescriptive_ctx = {
                "label": label,
                "section_heading": card_context,
                "interaction_filter_key": filter_key,
                "element_metadata": element_metadata,
                "href": (cta.get("resolved_href") or cta.get("href") or "").strip(),
                "ga4_events": [],
                "datalayer_pushes": [],
            }
            before_len = len(self.ga4_hits)
            click_t0 = 0
            queued_after_click = 0
            was_submit_cta = False
            saw_navigation_after_click = False
            saw_popup_after_click = False
            href = ""
            cls = ""
            href = (cta.get("href") or "").strip()
            cls = (cta.get("class") or "").strip()
            resolved_href = (cta.get("resolved_href") or "").strip()
            valid_href = bool(cta.get("valid_href"))

            try:
                # Re-locate the CTA fresh on the current page
                btn = None
                escaped_text = text.replace('"', '\\"')
                locator_nth = cta.get("locator_nth")
                inventory_selector = str(cta.get("inventory_selector") or "").strip()
                inventory_item = cta.get("inventory_item")

                if inventory_item:
                    try:
                        from util.inventory_utils import (
                            resolve_locator_from_discovery,
                        )

                        preferred = await resolve_locator_from_discovery(page, inventory_item)
                        if preferred is not None and await preferred.is_visible(timeout=400):
                            btn = preferred
                    except Exception:
                        pass

                if btn is None and inventory_selector and card_context:
                    try:
                        scoped = page.locator(inventory_selector).filter(has_text=card_context)
                        if await scoped.count() > 0 and await scoped.first.is_visible(timeout=400):
                            btn = scoped.first
                    except Exception:
                        pass

                if btn is None and inventory_selector:
                    try:
                        preferred = page.locator(inventory_selector).first
                        if await preferred.is_visible(timeout=400):
                            btn = preferred
                    except Exception:
                        pass

                # 1) Prefer the original ranked locator instance when still viable.
                try:
                    if isinstance(locator_nth, int):
                        preferred = locator.nth(locator_nth)
                        if await preferred.is_visible(timeout=400):
                            btn = preferred
                except Exception:
                    pass

                # 2) Resolve by href for anchor CTAs.
                if btn is None and href:
                    # Prefer visible href match (most stable), fall back to text match.
                    escaped_href = href.replace('"', '\\"')
                    href_matches = page.locator(f'a[href="{escaped_href}"], a[href*="{escaped_href}"]')
                    picked_href = None
                    try:
                        href_count = await href_matches.count()
                    except Exception:
                        href_count = 0
                    for idx in range(href_count):
                        cand = href_matches.nth(idx)
                        try:
                            if not await cand.is_visible(timeout=300):
                                continue
                            in_viewport = await cand.evaluate(
                                """(el) => {
                                    try {
                                      const r = el.getBoundingClientRect();
                                      const vw = window.innerWidth || document.documentElement.clientWidth || 0;
                                      const vh = window.innerHeight || document.documentElement.clientHeight || 0;
                                      return r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < vh && r.left < vw;
                                    } catch (e) { return false; }
                                }"""
                            )
                            if in_viewport:
                                picked_href = cand
                                break
                            if picked_href is None:
                                picked_href = cand
                        except Exception:
                            continue
                    btn = picked_href or href_matches.first
                # 3) Scan same-text candidates; match card context when many share one label.
                if btn is None:
                    all_matches = page.locator(
                        f'button:has-text("{escaped_text}"), a:has-text("{escaped_text}"), [role="button"]:has-text("{escaped_text}")'
                    )
                    picked = None
                    context_pick = None
                    try:
                        count = await all_matches.count()
                    except Exception:
                        count = 0
                    target_ctx = card_context.strip().lower()
                    for idx in range(count):
                        cand = all_matches.nth(idx)
                        try:
                            if not await cand.is_visible(timeout=200):
                                continue
                            in_viewport = await cand.evaluate(
                                """(el) => {
                                    try {
                                      const r = el.getBoundingClientRect();
                                      const vw = window.innerWidth || document.documentElement.clientWidth || 0;
                                      const vh = window.innerHeight || document.documentElement.clientHeight || 0;
                                      return r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < vh && r.left < vw;
                                    } catch (e) { return false; }
                                }"""
                            )
                            if target_ctx:
                                cand_ctx = (await read_cta_card_context(cand)).strip().lower()
                                if cand_ctx == target_ctx:
                                    context_pick = cand
                                    break
                            if in_viewport and picked is None:
                                picked = cand
                            elif picked is None:
                                picked = cand
                        except Exception:
                            continue
                    btn = context_pick or picked or all_matches.first

                # Capture signature for Excel/debugging before click (identifies which instance).
                sig_lines: List[str] = []
                try:
                    sig_lines = await _cta_click_signature(btn)
                except Exception:
                    sig_lines = []
                if card_context and not any("Section:" in ln for ln in sig_lines):
                    sig_lines = [f'Section: "{card_context}"'] + sig_lines
                placement_id = (cta.get("placement") or "").strip()
                if placement_id and not any(ln.startswith("Placement:") for ln in sig_lines):
                    sig_lines = [
                        f'Placement: "{cta_placement_display_label(placement_id)}"'
                    ] + sig_lines

                # Submit controls: verify click tracking without performing a real form submission.
                try:
                    if await self._cta_element_triggers_form_submit(btn):
                        was_submit_cta = True
                        await self._prevent_default_next_submit_for_cta_click(btn)
                except Exception:
                    pass

                # Install nav tracker (pushState/hash/popstate/history delta) to reduce SPA false ORPHANs.
                try:
                    await page.evaluate(
                        """() => {
                          try {
                            const w = window;
                            if (!w.__xdrNavTrackerInstalled) {
                              w.__xdrNavTrackerInstalled = true;
                              w.__xdrNavTrackerState = {
                                route_changes: 0,
                                hash_changes: 0,
                                popstate_changes: 0,
                                href_changes: 0,
                                baseline_href: String(location.href || ""),
                                baseline_history_len: (history && typeof history.length === "number") ? history.length : 0,
                              };
                              w.__xdrNavTrackerLastHref = String(location.href || "");
                              const updateHref = () => {
                                try {
                                  const cur = String(location.href || "");
                                  if (cur !== w.__xdrNavTrackerLastHref) {
                                    w.__xdrNavTrackerState.href_changes += 1;
                                    w.__xdrNavTrackerLastHref = cur;
                                  }
                                } catch (e) {}
                              };
                              const _push = history.pushState ? history.pushState.bind(history) : null;
                              if (_push) {
                                history.pushState = function(...args) {
                                  const out = _push(...args);
                                  try { w.__xdrNavTrackerState.route_changes += 1; updateHref(); } catch (e) {}
                                  return out;
                                };
                              }
                              const _replace = history.replaceState ? history.replaceState.bind(history) : null;
                              if (_replace) {
                                history.replaceState = function(...args) {
                                  const out = _replace(...args);
                                  try { w.__xdrNavTrackerState.route_changes += 1; updateHref(); } catch (e) {}
                                  return out;
                                };
                              }
                              w.addEventListener("hashchange", () => {
                                try { w.__xdrNavTrackerState.hash_changes += 1; updateHref(); } catch (e) {}
                              }, true);
                              w.addEventListener("popstate", () => {
                                try { w.__xdrNavTrackerState.popstate_changes += 1; updateHref(); } catch (e) {}
                              }, true);
                            }
                            w.__xdrNavTrackerState.route_changes = 0;
                            w.__xdrNavTrackerState.hash_changes = 0;
                            w.__xdrNavTrackerState.popstate_changes = 0;
                            w.__xdrNavTrackerState.href_changes = 0;
                            w.__xdrNavTrackerState.baseline_href = String(location.href || "");
                            w.__xdrNavTrackerState.baseline_history_len = (history && typeof history.length === "number") ? history.length : 0;
                            w.__xdrNavTrackerLastHref = String(location.href || "");
                          } catch (e) {}
                        }"""
                    )
                except Exception:
                    pass

                # Actively wait for a GA4 collect request after click (more reliable than passive logging)
                def _is_ga4_req(req) -> bool:
                    try:
                        pu = urlparse(req.url)
                        return self._is_ga4_collect(pu.hostname or "", pu.path)
                    except Exception:
                        return False

                # Bring CTA into viewport before click, then prefer regular click.
                try:
                    await btn.evaluate(
                        """(el) => {
                            try { el.scrollIntoView({behavior: 'instant', block: 'center', inline: 'center'}); } catch (e) {}
                        }"""
                    )
                except Exception:
                    pass
                try:
                    await btn.scroll_into_view_if_needed(timeout=1500)
                except Exception:
                    pass

                click_succeeded = False
                try:
                    async with page.expect_request(
                        _is_ga4_req, timeout=cta_timing.ga4_expect_timeout_ms
                    ):
                        try:
                            await btn.click(timeout=3000)
                            click_succeeded = True
                        except Exception as click_err:
                            raise click_err
                except Exception:
                    if not click_succeeded:
                        # Click failed/blocked: retry with force click
                        try:
                            async with page.expect_request(
                                _is_ga4_req, timeout=cta_timing.ga4_expect_retry_ms
                            ):
                                await btn.click(timeout=3000, force=True)
                                click_succeeded = True
                        except Exception:
                            # Last fallbacks
                            try:
                                await btn.click(timeout=3000)
                            except Exception:
                                await btn.click(timeout=3000, force=True)

                actually_clicked += 1
                # Adaptive post-click observation window:
                # - detect delayed GA4 collect hits
                # - also detect queued GTM/gtag events when network collection is delayed
                try:
                    click_t0 = await page.evaluate(
                        "() => (typeof performance !== 'undefined' && performance.now ? performance.now() : Date.now())"
                    )
                except Exception:
                    click_t0 = 0

                MAX_WAIT_MS = cta_timing.post_click_max_wait_ms
                STEP_MS = cta_timing.post_click_step_ms
                waited = 0
                while waited < MAX_WAIT_MS:
                    # Break wait loop ONLY if a new GA4 hit arrived AND it is a valid CTA click success proof
                    # (this prevents premature breakout on baseline hits like page_view/scroll).
                    new_ga4_hits = self.ga4_hits[before_len:]
                    has_valid_cta_hit = False
                    for h in new_ga4_hits:
                        try:
                            ev_norm = _ga4_hit_event_norm(h)
                            if _is_valid_cta_click_proof_norm(ev_norm):
                                has_valid_cta_hit = True
                                break
                        except Exception:
                            pass
                    if has_valid_cta_hit:
                        break

                    # Check for queued events (dataLayer/gtag) after click
                    try:
                        queued_after_click = await page.evaluate(
                            """(t0) => {
                              try {
                                const evs = Array.isArray(window.__xdrQueuedEvents) ? window.__xdrQueuedEvents : [];
                                const t = (typeof t0 === 'number') ? t0 : 0;
                                let n = 0;
                                for (const e of evs) {
                                  if (!e || typeof e.ts !== 'number') continue;
                                  if (e.ts >= t) n++;
                                }
                                return n;
                              } catch (e) { return 0; }
                            }""",
                            click_t0,
                        )
                    except Exception:
                        queued_after_click = 0

                    try:
                        navigated = page.url != original_url
                    except Exception:
                        navigated = False

                    # NEW: Smart fast breakout for untracked buttons.
                    # If we have waited at least 1500ms and seen no activity at all (no GA4 hit, no queued dataLayer/gtag, no navigation),
                    # we can safely stop waiting immediately.
                    if waited >= 1500 and not queued_after_click and not navigated:
                        break

                    # If we saw a queued event, still keep waiting a bit for the collector call to appear.
                    await page.wait_for_timeout(STEP_MS)
                    waited += STEP_MS

                # Best-effort: let the page settle; don't block long if it never reaches idle.
                try:
                    await page.wait_for_load_state("networkidle", timeout=2000)
                except Exception:
                    pass
                try:
                    saw_navigation_after_click = page.url != original_url
                except Exception:
                    saw_navigation_after_click = False
                try:
                    nav_snapshot = await page.evaluate(
                        """() => {
                          try {
                            const w = window;
                            const st = w.__xdrNavTrackerState || {};
                            const cur_hist = (history && typeof history.length === "number") ? history.length : 0;
                            return {
                              route_changes: Number(st.route_changes || 0),
                              hash_changes: Number(st.hash_changes || 0),
                              popstate_changes: Number(st.popstate_changes || 0),
                              href_changes: Number(st.href_changes || 0),
                              baseline_history_len: Number(st.baseline_history_len || 0),
                              current_history_len: Number(cur_hist || 0),
                            };
                          } catch (e) {
                            return {
                              route_changes: 0,
                              hash_changes: 0,
                              popstate_changes: 0,
                              href_changes: 0,
                              baseline_history_len: 0,
                              current_history_len: 0,
                            };
                          }
                        }"""
                    )
                except Exception:
                    nav_snapshot = {
                        "route_changes": 0,
                        "hash_changes": 0,
                        "popstate_changes": 0,
                        "href_changes": 0,
                        "baseline_history_len": 0,
                        "current_history_len": 0,
                    }
                saw_navigation_after_click = (
                    saw_navigation_after_click
                    or int(nav_snapshot.get("route_changes", 0)) > 0
                    or int(nav_snapshot.get("hash_changes", 0)) > 0
                    or int(nav_snapshot.get("popstate_changes", 0)) > 0
                    or int(nav_snapshot.get("href_changes", 0)) > 0
                    or int(nav_snapshot.get("current_history_len", 0)) > int(nav_snapshot.get("baseline_history_len", 0))
                )
                try:
                    saw_popup_after_click = len(list(getattr(page.context, "pages", []) or [])) > 1
                except Exception:
                    saw_popup_after_click = False
            except Exception:
                # If a specific CTA cannot be clicked, skip it and continue
                try:
                    await _restore_original_page(original_url)
                except Exception:
                    pass
                continue

            # If the CTA navigated / opened a new tab, restore original page before proceeding
            try:
                await _restore_original_page(original_url)
            except Exception:
                pass

            new_events_raw = self.ga4_hits[before_len:]
            cta_prescriptive_ctx["ga4_events"] = list(new_events_raw)

            # Filter out false positive events (scroll, page_view, page_scroll)
            new_events = filter_false_positive_events(list(new_events_raw))

            # If we received GA4 hits but none are linked to this CTA text, try to match via params.
            # This reduces flip-flop when a request is batched and the "first" event is not the CTA click.
            matched = [e for e in new_events if _event_matches_cta_text(e, text)]
            matched_proof = [
                e for e in matched if _is_valid_cta_click_proof_norm(_ga4_hit_event_norm(e))
            ]

            def _event_quality_score(ev: Dict[str, Any]) -> Tuple[int, int, int, int]:
                """
                Prefer click-style events over link-style when multiple events match CTA text.
                Returns (is_preferred_click_style, is_any_click_proof, has_cta_details_param, has_any_params).
                """
                nn = _ga4_hit_event_norm(ev)
                try:
                    params = ev.get("parameters", {}) or {}
                except Exception:
                    params = {}
                is_preferred = 1 if is_ga4_cta_preferred_click_style_event_name(nn) else 0
                is_proof = 1 if is_ga4_cta_click_proof_event_name(nn) else 0
                # Many sites store CTA text in custom params like ep.event_details / ep.link_text / ep.event_label
                has_cta_details = 1 if any(k in params for k in ("ep.event_details", "ep.link_text", "ep.event_label", "ep.label")) else 0
                has_any_params = 1 if bool(params) else 0
                return (is_preferred, is_proof, has_cta_details, has_any_params)

            def _append_gtm_cta_tracked_scenario(
                event_name: str,
                *,
                evidence_prefix: str,
                param_matched: bool = False,
            ) -> None:
                norm = _normalize_ga4_cta_event_name(str(event_name or ""))
                status = ga4_cta_proof_tracking_status(norm) or "PASS"
                if is_ga4_cta_link_style_event_name(norm):
                    details = (
                        f'CTA "{label}" click produced GA4 event "{event_name}" '
                        f'(link-style name such as custom_link; preferred click-style naming is e.g. cta_click).'
                    )
                    recommendation = (
                        "CTA tracking is firing, but use a dedicated click-style GA4 event name "
                        '(e.g. cta_click) instead of link-style names like custom_link for consistent button reporting.'
                    )
                elif param_matched:
                    details = (
                        f'CTA "{label}" click produced GA4 event "{event_name}" (matched via ep.* params)'
                    )
                    recommendation = "CTA click is correctly tracked via GA4; verify reporting in GA4."
                else:
                    details = f'CTA "{label}" click produced GA4 event "{event_name}"'
                    recommendation = "CTA click is correctly tracked via GA4; verify reporting in GA4."
                _append_gtm_cta_scenario({
                    "scenario_id": "gtm_cta_tracking",
                    "scenario_title": "GTM CTA tracking via GA4",
                    "status": status,
                    "evidence": [evidence_prefix] + (sig_lines or []),
                    "details": details,
                    "recommendation": recommendation,
                })

            if matched_proof:
                # Choose the best match (e.g., Banner_Click) instead of the first batched event.
                matched_proof.sort(key=_event_quality_score, reverse=True)
                first = matched_proof[0]
                event_name = first.get("eventName") or first.get("en") or "unknown_event"
                _append_gtm_cta_tracked_scenario(
                    str(event_name),
                    evidence_prefix=f'CTA "{label}" matched GA4 event "{event_name}" via parameters',
                    param_matched=True,
                )
                continue

            # NOTE: Navigation-only GA4 page_view attribution is NOT treated as CTA tracking.
            # If no CTA-specific GA4 event is captured/matched for this click, we fall through
            # to WARN/FAIL logic below.

            if not new_events:
                # Raw scroll-family hits with CTA text in ep.* are misleading; flag like gtm.py (not PASS).
                try:
                    scroll_cta_mis = [
                        e
                        for e in new_events_raw
                        if _event_matches_cta_text(e, text)
                        and "scroll" in _ga4_hit_event_norm(e)
                    ]
                except Exception:
                    scroll_cta_mis = []
                if scroll_cta_mis:
                    audit_log.warning(
                        f'GA4 "scroll" event includes CTA parameters for "{text}"; use a click event name for the CTA tag.'
                    )
                    _append_gtm_cta_scenario({
                        "scenario_id": "gtm_cta_scroll_event_name_mismatch",
                        "scenario_title": "GTM CTA tracking — scroll event name with click parameters",
                        "status": "WARN",
                        "evidence": [
                            f'CTA "{label}" click produced a scroll-style GA4 event (e.g. scroll, scroll_25) with CTA context in ep.*.',
                        ] + (sig_lines or []),
                        "details": (
                            f'CTA "{label}" did not produce a non-scroll GA4 event; the scroll hit includes CTA-related parameters, '
                            "which usually means the GA4 Event Name field is mapped to scroll or a scroll trigger is firing on click."
                        ),
                        "recommendation": (
                            "In GTM, set the GA4 Event tag Event Name to a dedicated click event (e.g. cta_click). "
                            "Ensure the trigger is Click, not Scroll Depth; disable scroll in GA4 Enhanced Measurement if it masks CTA clicks."
                        ),
                    })
                    continue

                # If GA4 network collection is blocked/delayed (CMP/adblock/new tab),
                # fall back to queued gtag/dataLayer evidence captured in-page.
                try:
                    queued_after_click = await page.evaluate(
                        """(t0) => {
                          try {
                            const evs = Array.isArray(window.__xdrQueuedEvents) ? window.__xdrQueuedEvents : [];
                            const t = (typeof t0 === 'number') ? t0 : 0;
                            let n = 0;
                            for (const e of evs) {
                              if (!e || typeof e.ts !== 'number') continue;
                              if (e.ts >= t) n++;
                            }
                            return n;
                          } catch (e) { return 0; }
                        }""",
                        click_t0,
                    )
                except Exception:
                    queued_after_click = 0

                queued_events: List[Dict[str, Any]] = []
                if queued_after_click and int(queued_after_click) > 0:
                    try:
                        queued_events = await page.evaluate(
                            """(t0) => {
                              try {
                                const evs = Array.isArray(window.__xdrQueuedEvents) ? window.__xdrQueuedEvents : [];
                                const t = (typeof t0 === 'number') ? t0 : 0;
                                const out = [];
                                for (const e of evs) {
                                  if (!e || typeof e.ts !== 'number') continue;
                                  if (e.ts >= t) out.push(e);
                                }
                                // Return last few for compact evidence
                                return out.slice(-12);
                              } catch (e) { return []; }
                            }""",
                            click_t0,
                        )
                    except Exception:
                        queued_events = []

                matched_queued, queued_evidence = _queued_matches_cta_text(queued_events or [], text)
                if matched_queued:
                    _append_gtm_cta_scenario({
                        "scenario_id": "gtm_cta_tracking",
                        "scenario_title": "GTM CTA tracking via GA4",
                        "status": "PASS",
                        "evidence": [
                            f'CTA "{label}" matched queued tracking evidence (no GA4 collect observed)',
                            queued_evidence,
                        ] + (sig_lines or []),
                        "details": (
                            f'CTA "{label}" click produced queued GTM/gtag activity, but no GA4 collect hit was detected '
                            f"within the audit window."
                        ),
                        "recommendation": (
                            "CTA tracking logic is firing in-page. If GA4 collection is expected, verify consent/CMP gating, "
                            "adblock, and whether the CTA opens a new tab (collection may occur in a different page context)."
                        ),
                    })
                    continue

                # STRICT MODE: If no GA4 collect hit is observed, treat as FAIL (even for submit-style controls).
                if was_submit_cta and (not queued_after_click or int(queued_after_click) <= 0):
                    _append_gtm_cta_scenario({
                        "scenario_id": "gtm_cta_tracking_missing",
                        "scenario_title": "GTM CTA tracking not configured",
                        "status": "FAIL",
                        "reason_code": "no_tracking_request",
                        "evidence": [
                            f'CTA "{label}" appears to be a form submit control; click was tested without submitting the form.',
                            "No GA4 collect hit was detected within the audit window for this click.",
                        ] + (sig_lines or []),
                        "details": f'CTA "{label}" was clicked but no GA4 collect hit was detected',
                        "recommendation": (
                            "Configure GTM/GA4 to emit a dedicated event on submit attempt/click with form context, "
                            "and verify consent/adblock is not blocking collection."
                        ),
                    })
                    continue

                # Conservative policy: avoid ORPHAN classification unless extremely high confidence.
                # In ambiguous automation flows (SPA routing, overlays, duplicate CTA instances), this
                # can false-positive. Fall back to standard missing-tracking status instead.
                if valid_href and (not was_submit_cta) and (not saw_navigation_after_click) and (not saw_popup_after_click):
                    _append_gtm_cta_scenario({
                        "scenario_id": "gtm_cta_tracking_missing",
                        "scenario_title": "GTM CTA tracking not configured",
                        "status": "FAIL",
                        "reason_code": "no_tracking_request",
                        "evidence": [
                            (
                                f'CTA "{label}" has navigation intent '
                                f'("{resolved_href or href}") but no reliable redirect signal was detected during audit.'
                            )
                        ] + (sig_lines or []),
                        "details": (
                            f'CTA "{label}" click did not produce a detectable GA4 collect hit and navigation could not be confirmed with confidence.'
                        ),
                        "recommendation": (
                            "Verify CTA click behavior in runtime and ensure a dedicated GA4 CTA event fires "
                            "(for example cta_click with link_text/link_url context)."
                        ),
                    })
                    continue

                if queued_after_click and int(queued_after_click) > 0:
                    # STRICT MODE: queued activity without observed GA4 collect is still FAIL.
                    _append_gtm_cta_scenario({
                        "scenario_id": "gtm_cta_tracking_delayed_collect",
                        "scenario_title": "GTM CTA tracking (queued, collect delayed)",
                        "status": "FAIL",
                        "reason_code": "delayed_collect",
                        "evidence": [f'CTA "{label}" click queued tracking but no GA4 collect hit was detected within the audit window'] + (sig_lines or []),
                        "details": f'CTA "{label}" was clicked; dataLayer/gtag activity was observed but GA4 network collection did not appear in time',
                        "recommendation": (
                            "GA4/GTM may be loading late or blocked by consent/adblock. Verify GTM container load timing and consent gating; "
                            "ensure the GA4 tag fires on this CTA and that GA4 collection requests are not blocked."
                        ),
                    })
                else:
                    if was_submit_cta:
                        _append_gtm_cta_scenario({
                            "scenario_id": "gtm_cta_tracking_missing",
                            "scenario_title": "GTM CTA tracking not configured",
                            "status": "FAIL",
                            "reason_code": "no_tracking_request",
                            "evidence": [
                                f'CTA "{label}" appears to be a form submit control; click was tested without submitting the form.',
                                "No GA4 collect hit was detected within the audit window for this click.",
                            ] + (sig_lines or []),
                            "details": f'CTA "{label}" was clicked but no GA4 collect hit was detected',
                            "recommendation": "Configure a GA4 event on submit attempt/click and verify GA4 collection is not blocked.",
                        })
                        continue
                    _append_gtm_cta_scenario({
                        "scenario_id": "gtm_cta_tracking_missing",
                        "scenario_title": "GTM CTA tracking not configured",
                        "status": "FAIL",
                        "reason_code": "no_tracking_request",
                        "evidence": [f'CTA "{label}" click produced no GA4 event'] + (sig_lines or []),
                        "details": f'CTA "{label}" was clicked but no GA4 collect hit was detected',
                        "recommendation": (
                            "Configure a GTM tag to send a GA4 event with CTA context when this button is clicked. "
                            + (
                                f'Recommended GTM: Trigger=Click - Just Links (Some Link Clicks) where Click URL contains "{href}". '
                                f'(CTA element class="{cls}" if you need a backup filter.) '
                                'GA4 Event name="cta_click" with params link_text={{Click Text}}, link_url={{Click URL}}, section, position.'
                                if href
                                else "Recommended GTM: Trigger=Click - Just Links / All Elements on this CTA; GA4 Event name=\"cta_click\" with link_text/link_url params."
                            )
                        ),
                    })
                continue

            proof_hits = [
                e for e in new_events if _is_valid_cta_click_proof_norm(_ga4_hit_event_norm(e))
            ]
            if not proof_hits:
                observed_norms = [_ga4_hit_event_norm(e) for e in new_events[:5]]
                audit_log.info(
                    f"GTM CTA strict proof: no click/download/submit GA4 event after click for CTA={text!r}; "
                    f"observed_non_baseline={observed_norms}"
                )
                miss_code = (
                    "tracking_not_interaction" if new_events else "no_tracking_request"
                )
                miss_detail = (
                    f'CTA "{label}" was clicked but only non-click GA4 event(s) were observed '
                    f"({', '.join(observed_norms) or 'none'}); expected click-style CTA proof."
                    if new_events
                    else f'CTA "{label}" was clicked but no qualifying GA4 collect hit for CTA tracking was detected'
                )
                _append_gtm_cta_scenario({
                    "scenario_id": "gtm_cta_tracking_missing",
                    "scenario_title": "GTM CTA tracking not configured",
                    "status": "FAIL",
                    "reason_code": miss_code,
                    "evidence": [
                        f'CTA "{label}" click produced no click-style GA4 event (scroll/page_view-only or non-click names do not count).',
                    ] + (sig_lines or []),
                    "details": miss_detail,
                    "recommendation": (
                        "Configure a GTM GA4 Event tag with a click-style event name (e.g. cta_click, link_click) on CTA trigger; "
                        "do not rely on scroll or page_view as the primary CTA signal."
                    ),
                })
                continue

            proof_hits.sort(key=_event_quality_score, reverse=True)
            first = proof_hits[0]
            event_name = first.get("eventName") or first.get("en") or "unknown_event"
            params = first.get("parameters", {})

            # Issue 3: Flag unknown_event as WARN
            if event_name == "unknown_event" or not str(event_name).strip():
                _append_gtm_cta_scenario({
                    "scenario_id": "gtm_cta_tracking_unknown_event",
                    "scenario_title": "GTM CTA tracking - unknown event name",
                    "status": "WARN",
                    "reason_code": "unknown_event",
                    "evidence": [f'CTA "{label}" click produced GA4 event but event name is unknown or blank'],
                    "details": f'CTA "{label}" click produced GA4 event but event name is unknown_event or blank',
                    "recommendation": "GA4 event fired but event name is not configured in GTM",
                })
                continue

            has_label = any(k in params for k in ("ep.link_text", "ep.section", "ep.position"))
            proof_norm = _normalize_ga4_cta_event_name(str(event_name or ""))

            # PASS for click-style names; WARN (Mistracked) for link-style (e.g. custom_link).
            # Submit controls: INFO — tracking verified without a real form submission.
            status = ga4_cta_proof_tracking_status(proof_norm) or "FAIL"
            if status in ("PASS", "WARN") and was_submit_cta:
                status = "INFO"
            if status == "INFO":
                details = (
                    f'CTA "{label}" is a form submit control; click produced GA4 event "{event_name}". '
                    f"Native form submission was not performed during the audit."
                )
                recommendation = (
                    "Submit-style CTA: GA4 activity observed on click. Confirm live form-submit tracking; "
                    "consider a dedicated cta_click event or separate marketing button vs. send/submit for clearer reporting."
                )
                if not has_label:
                    recommendation += (
                        " Add descriptive event parameters (e.g., link_text/section/position) where possible."
                    )
            elif status == "WARN" and is_ga4_cta_link_style_event_name(proof_norm):
                details = (
                    f'CTA "{label}" click produced GA4 event "{event_name}" '
                    f'(link-style name such as custom_link; preferred click-style naming is e.g. cta_click).'
                )
                recommendation = (
                    "CTA tracking is firing, but use a dedicated click-style GA4 event name "
                    '(e.g. cta_click) instead of link-style names like custom_link for consistent button reporting.'
                )
                if not has_label:
                    recommendation += (
                        " Add descriptive event parameters (e.g., link_text/section/position) where possible."
                    )
            else:
                details = f'CTA "{label}" click produced GA4 event "{event_name}"'
                recommendation = (
                    "Add descriptive event parameters (e.g., link_text/section/position) to improve reporting."
                    if not has_label
                    else "CTA click is correctly tracked via GA4; verify reporting in GA4."
                )
            cta_prescriptive_ctx["ga4_events"] = list(proof_hits or new_events_raw)
            _append_gtm_cta_scenario({
                "scenario_id": "gtm_cta_tracking",
                "scenario_title": "GTM CTA tracking via GA4",
                "status": status,
                "evidence": [
                    f'CTA "{label}" click produced GA4 event "{event_name}"'
                ],
                "details": details,
                "recommendation": recommendation,
            })

        # Summary logs so audit output explains filtering/click coverage clearly
        logger.info("CTA audit complete:")
        logger.info(f"  Total CTAs found in DOM: {total_found}")
        logger.info(f"  Skipped (duplicate text): {skipped_duplicate}")
        logger.info(f"  Skipped (hidden/cloned): {skipped_hidden}")
        logger.info(f"  Actually clicked and audited: {actually_clicked}")

        # Safety net: dedupe by full CTA identity (label + card context), keep best outcome.
        status_rank = {"PASS": 4, "WARN": 3, "ORPHAN": 2, "FAIL": 1, "INFO": 0}
        scenario_rank = {
            "gtm_cta_tracking": 3,
            "gtm_cta_tracking_unknown_event": 2,
            "gtm_cta_orphan": 2,
            "gtm_cta_tracking_missing": 1,
        }

        def _score(x: Dict[str, Any]) -> Tuple[int, int]:
            return (
                status_rank.get((x.get("status") or "").upper(), -1),
                scenario_rank.get(x.get("scenario_id") or "", 0),
            )

        best_by_identity: Dict[str, Dict[str, Any]] = {}
        for s in scenarios:
            ev_blob = "\n".join(str(x) for x in (s.get("evidence") or []) if x)
            key = cta_scenario_identity_key(ev_blob, str(s.get("details") or ""))
            if not key:
                key = f"{s.get('scenario_id','')}::{s.get('details','')}"
            prev = best_by_identity.get(key)
            if prev is None or _score(s) > _score(prev):
                best_by_identity[key] = s

        return self._apply_interaction_filter_keys(list(best_by_identity.values()))

    async def _run_gtm_form_checks(self, url: str) -> List[Dict[str, Any]]:
        """Detect GA4 form lifecycle events (load, start, validation, complete) on visible forms."""
        scenarios: List[Dict[str, Any]] = []
        page = self.page
        if not page:
            return scenarios

        from core.platform.gtm.form_audit import (
            build_gtm_form_phase_scenario,
            gtm_fill_form_for_complete,
            gtm_submit_form,
            gtm_wait_for_ga4,
            simulate_form_start_on_field,
        )
        from core.platform.gtm.form_events import (
            GTM_FORM_PHASE_COMPLETE,
            GTM_FORM_PHASE_LOAD,
            GTM_FORM_PHASE_START,
            GTM_FORM_PHASE_VALIDATION,
            detect_form_phase_in_hits,
            extract_ga4_form_label,
            find_form_phase_events,
            first_form_phase_event_name,
        )
        from core.interaction.discovery.platform_utils import prescriptive_probe_context

        prescriptive_mode, platform = prescriptive_probe_context(
            getattr(self, "discovery_mode", "off") or "off",
            self.audit_type or "launch",
        )
        ga4_hits_before_forms = len(self.ga4_hits)
        page_label = self._page_label(url)

        # Do not click CTAs to open modals before form detection: single-page audits should only
        # evaluate forms already visible in the DOM (avoids false form_start rows for modal-only flows).

        # Prefer real <form> tags. Fall back to broader detection only when no visible <form> is found.
        # Also: number forms based on the visible forms we actually test (avoids confusing "Form #6" when
        # the user sees only one form on the page).
        forms = page.locator("form")
        count = await forms.count()
        visible_form_indices: List[int] = []
        for fi in range(count):
            try:
                if await forms.nth(fi).is_visible():
                    visible_form_indices.append(fi)
            except Exception:
                continue

        if not visible_form_indices:
            forms = page.locator("form, [role='form'], [data-form], [data-testid*='form']")
            count = await forms.count()
            for fi in range(count):
                try:
                    if await forms.nth(fi).is_visible():
                        visible_form_indices.append(fi)
                except Exception:
                    continue

        if not visible_form_indices:
            return scenarios

        # Aggregate form-start coverage across all visible forms on the page.
        # This avoids confusing reports where one form is correctly tracked but another isn't.
        visible_forms = len(visible_form_indices)
        forms_with_start = 0
        start_missing_forms: List[int] = []
        start_mismatch_forms: List[Dict[str, Any]] = []
        # Track per-form start detection so we can reconcile later phases (some sites emit "form_start" on submit)
        start_detected_forms: set = set()
        # Track form identities for Excel/UI clarity
        forms_identity: List[Dict[str, Any]] = []

        async def _describe_form(form_locator, first_field_locator=None) -> Dict[str, str]:
            """
            Best-effort human-readable identity for a form container.
            Returned keys are safe to embed in Excel evidence.
            """
            try:
                info = await form_locator.evaluate(
                    """(el) => {
                      const s = (x) => (typeof x === 'string' ? x : '');
                      const id = s(el.getAttribute && el.getAttribute('id'));
                      const name = s(el.getAttribute && el.getAttribute('name'));
                      const action = s(el.getAttribute && el.getAttribute('action'));
                      const cls = s(el.getAttribute && el.getAttribute('class'));
                      const aria = s(el.getAttribute && el.getAttribute('aria-label'));
                      // Try to find a nearby section heading for context
                      const findHeading = () => {
                        let cur = el;
                        for (let i = 0; i < 6 && cur; i++) {
                          const prev = cur.previousElementSibling;
                          if (prev) {
                            const h = prev.querySelector && prev.querySelector('h1,h2,h3,h4,h5,h6');
                            const txt = (h && (h.innerText || h.textContent)) || '';
                            if (txt && String(txt).trim().length >= 3) return String(txt).trim().slice(0, 80);
                          }
                          cur = cur.parentElement;
                        }
                        return '';
                      };
                      const heading = findHeading();
                      return { id, name, action, className: cls, ariaLabel: aria, heading };
                    }"""
                )
            except Exception:
                info = {"id": "", "name": "", "action": "", "className": "", "ariaLabel": "", "heading": ""}

            field = {"tag": "", "type": "", "name": "", "id": "", "placeholder": "", "ariaLabel": ""}
            if first_field_locator is not None:
                try:
                    field = await first_field_locator.evaluate(
                        """(el) => {
                          const s = (x) => (typeof x === 'string' ? x : '');
                          return {
                            tag: s((el.tagName || '')).toLowerCase(),
                            type: s(el.getAttribute && el.getAttribute('type')).toLowerCase(),
                            name: s(el.getAttribute && el.getAttribute('name')),
                            id: s(el.getAttribute && el.getAttribute('id')),
                            placeholder: s(el.getAttribute && el.getAttribute('placeholder')),
                            ariaLabel: s(el.getAttribute && el.getAttribute('aria-label')),
                          };
                        }"""
                    )
                except Exception:
                    field = field

            def _compact(s: str) -> str:
                try:
                    return (s or "").strip().replace("\n", " ")[:120]
                except Exception:
                    return ""

            return {
                "form_id": _compact(info.get("id", "")),
                "form_name": _compact(info.get("name", "")),
                "form_action": _compact(info.get("action", "")),
                "form_aria": _compact(info.get("ariaLabel", "")),
                "form_heading": _compact(info.get("heading", "")),
                "form_class": _compact(info.get("className", "")),
                "first_field": _compact(
                    " ".join(
                        [
                            f"<{field.get('tag') or ''}>",
                            f"type={field.get('type') or ''}",
                            f"name={field.get('name') or ''}",
                            f"id={field.get('id') or ''}",
                            f'placeholder="{field.get("placeholder") or ""}"',
                            f'aria-label="{field.get("ariaLabel") or ""}"',
                        ]
                    )
                ),
            }

        # --- formLoad: page-load GA4 hits captured before any form interaction ---
        load_hits = list(self.ga4_hits[:ga4_hits_before_forms])
        load_detected = detect_form_phase_in_hits(load_hits, GTM_FORM_PHASE_LOAD)
        load_evidence = [
            f"Forms detected: {len(visible_form_indices)}",
            f"GA4 formLoad events on page load: {len(find_form_phase_events(load_hits, GTM_FORM_PHASE_LOAD))}",
        ]
        if load_detected:
            load_name = first_form_phase_event_name(load_hits, GTM_FORM_PHASE_LOAD)
            if load_name:
                load_evidence.append(f"Observed event: {load_name}")
        scenarios.append(
            build_gtm_form_phase_scenario(
                phase=GTM_FORM_PHASE_LOAD,
                page_label=page_label,
                detected=load_detected,
                evidence=load_evidence,
                forms_detected=len(visible_form_indices),
            )
        )

        # Iterate over visible forms only (renumbered 1..N for reporting)
        for display_index, fi in enumerate(visible_form_indices, start=1):
            form = forms.nth(fi)
            before_start_len = len(self.ga4_hits)

            try:
                first_field = form.locator(
                    "input:not([type='hidden']):not([type='submit']):not([type='button']), "
                    "textarea, select"
                ).first
                try:
                    desc = await _describe_form(form, first_field)
                except Exception:
                    desc = await _describe_form(form, None)

                detected_label = ""
                if await first_field.is_visible() and not await first_field.is_disabled():
                    await simulate_form_start_on_field(
                        form,
                        first_field,
                        page,
                        hits_accessor=lambda: self.ga4_hits[before_start_len:],
                        phase=GTM_FORM_PHASE_START,
                    )
                    start_events = self.ga4_hits[before_start_len:]
                    matched = find_form_phase_events(start_events, GTM_FORM_PHASE_START)
                    if matched:
                        forms_with_start += 1
                        start_detected_forms.add(display_index)
                        detected_label = extract_ga4_form_label(matched[0])
                    elif not start_events:
                        start_missing_forms.append(display_index)
                    else:
                        observed = [e.get("eventName") or "unknown_event" for e in start_events]
                        start_mismatch_forms.append(
                            {"form_index": display_index, "observed_events": observed}
                        )

                try:
                    forms_identity.append(
                        {
                            "display_index": display_index,
                            "tracked": "Yes" if display_index in start_detected_forms else "No",
                            "ga4_label": detected_label or "",
                            **(desc or {}),
                        }
                    )
                except Exception:
                    pass
            except Exception:
                pass

        # --- formStart summary ---
        if visible_forms > 0:
            start_detected = forms_with_start > 0
            start_evidence: List[str] = [
                f"Forms detected: {visible_forms}",
                f"Forms with GA4 formStart: {forms_with_start}",
            ]
            if start_missing_forms:
                start_evidence.append(f"Forms with no GA4 events on start: {start_missing_forms}")
            if start_mismatch_forms:
                start_evidence.append(f"Forms with non-matching start events: {start_mismatch_forms}")
            scenarios.append(
                build_gtm_form_phase_scenario(
                    phase=GTM_FORM_PHASE_START,
                    page_label=page_label,
                    detected=start_detected,
                    evidence=start_evidence,
                    forms_detected=visible_forms,
                )
            )

            # --- formValidationError + formComplete on primary visible form ---
            primary_form = forms.nth(visible_form_indices[0])
            before_validation = len(self.ga4_hits)
            try:
                await gtm_submit_form(primary_form)
                await gtm_wait_for_ga4(
                    page,
                    hits_accessor=lambda: self.ga4_hits[before_validation:],
                    phase=GTM_FORM_PHASE_VALIDATION,
                )
            except Exception:
                pass
            validation_hits = self.ga4_hits[before_validation:]
            validation_detected = detect_form_phase_in_hits(
                validation_hits, GTM_FORM_PHASE_VALIDATION
            )
            validation_evidence = [
                f"Forms detected: {visible_forms}",
                f"GA4 formValidationError after incomplete submit: "
                f"{len(find_form_phase_events(validation_hits, GTM_FORM_PHASE_VALIDATION))}",
            ]
            if validation_detected:
                val_name = first_form_phase_event_name(
                    validation_hits, GTM_FORM_PHASE_VALIDATION
                )
                if val_name:
                    validation_evidence.append(f"Observed event: {val_name}")
            scenarios.append(
                build_gtm_form_phase_scenario(
                    phase=GTM_FORM_PHASE_VALIDATION,
                    page_label=page_label,
                    detected=validation_detected,
                    evidence=validation_evidence,
                    forms_detected=visible_forms,
                )
            )

            before_complete = len(self.ga4_hits)
            try:
                await gtm_fill_form_for_complete(primary_form)
                await gtm_submit_form(primary_form)
                await gtm_wait_for_ga4(
                    page,
                    hits_accessor=lambda: self.ga4_hits[before_complete:],
                    phase=GTM_FORM_PHASE_COMPLETE,
                )
            except Exception:
                pass
            complete_hits = self.ga4_hits[before_complete:]
            complete_detected = detect_form_phase_in_hits(
                complete_hits, GTM_FORM_PHASE_COMPLETE
            )
            complete_evidence = [
                f"Forms detected: {visible_forms}",
                f"GA4 formComplete/formSubmitted after filled submit: "
                f"{len(find_form_phase_events(complete_hits, GTM_FORM_PHASE_COMPLETE))}",
            ]
            if complete_detected:
                complete_name = first_form_phase_event_name(
                    complete_hits, GTM_FORM_PHASE_COMPLETE
                )
                if complete_name:
                    complete_evidence.append(f"Observed event: {complete_name}")
            scenarios.append(
                build_gtm_form_phase_scenario(
                    phase=GTM_FORM_PHASE_COMPLETE,
                    page_label=page_label,
                    detected=complete_detected,
                    evidence=complete_evidence,
                    forms_detected=visible_forms,
                )
            )

            if prescriptive_mode:
                from core.interaction.probes.prescriptive_probe import enrich_form_scenario_prescriptive
                from core.platform.gtm.form_events import GTM_FORM_PHASE_CANONICAL_EVENT

                first_form_label = "Form 1"
                first_form_heading = ""
                if forms_identity:
                    first = forms_identity[0] or {}
                    first_form_heading = str(first.get("form_heading") or "").strip()
                    ga4_label = str(first.get("ga4_label") or "").strip()
                    form_id = str(first.get("form_id") or first.get("form_name") or "").strip()
                    form_aria = str(first.get("form_aria") or "").strip()
                    display_index = int(first.get("display_index") or 1)
                    first_form_label = (
                        ga4_label or form_id or form_aria or f"Form {display_index}"
                    )

                phase_slices = {
                    GTM_FORM_PHASE_LOAD: load_hits,
                    GTM_FORM_PHASE_START: list(self.ga4_hits[ga4_hits_before_forms:]),
                    GTM_FORM_PHASE_VALIDATION: validation_hits,
                    GTM_FORM_PHASE_COMPLETE: complete_hits,
                }
                for index, scenario in enumerate(scenarios):
                    phase_key = None
                    for pk, sid in {
                        GTM_FORM_PHASE_LOAD: "gtm_form_load",
                        GTM_FORM_PHASE_START: "gtm_form_start",
                        GTM_FORM_PHASE_VALIDATION: "gtm_form_validation_error",
                        GTM_FORM_PHASE_COMPLETE: "gtm_form_complete",
                    }.items():
                        if scenario.get("scenario_id") == sid:
                            phase_key = pk
                            break
                    if not phase_key:
                        continue
                    phase_events = find_form_phase_events(
                        phase_slices.get(phase_key, []),
                        phase_key,
                    )
                    scenarios[index] = enrich_form_scenario_prescriptive(
                        scenario,
                        form_index=1,
                        phase=GTM_FORM_PHASE_CANONICAL_EVENT.get(phase_key, "formStart"),
                        hits=[],
                        ga4_events=phase_events or phase_slices.get(phase_key, []),
                        platform=platform,
                        form_label=first_form_label,
                        section_heading=first_form_heading,
                    )

        return scenarios
    
    async def _detect_adobe_analytics(self, url: str) -> Dict[str, Any]:
        """Detect Adobe Analytics implementation using the analytics_code.py logic"""
        self.audit_logger.info(f"Starting Adobe Analytics detection for {url}")
        
        # Ensure URL has protocol
        if not url.startswith(('http://', 'https://')):
            url = f"https://{url}"
            self.audit_logger.info(f"Added protocol to URL: {url}")

        await self._apply_tracking_consent_cookies(url)
        
        # Track page load start time
        page_load_start = datetime.now()
        self._reset_live_beacon_state()
        self._page_load_start = page_load_start
        
        # Lists to store detection results
        ss_calls = []
        ss_call_timestamps = []
        websdk_calls: List[str] = []
        launch_scripts = []
        dtm_scripts = []
        # De-dupe containers: same Launch/DTM file may be requested multiple times
        # (retries, redirects, iframes, preloads). We want unique script assets in reports.
        launch_script_keys = set()
        dtm_script_keys = set()
        all_requests = []
        rsids_found = set()
        pagenames_found = []
        alloy_versions_found: List[str] = []
        beacon_seen_event: asyncio.Event = asyncio.Event()

        def _dedupe_key(u: str) -> str:
            """Normalize URL for de-duping repeated requests (strip query/hash)."""
            try:
                base = (u or "").split("#", 1)[0]
                base = base.split("?", 1)[0]
                return base.strip()
            except Exception:
                return (u or "").strip()

        async def _wait_for_beacon(*, timeout_seconds: float, phase: str) -> bool:
            """Wait until an Adobe beacon/WebSDK call is observed."""
            if beacon_seen_event.is_set():
                return True
            try:
                await asyncio.wait_for(beacon_seen_event.wait(), timeout=timeout_seconds)
                self.audit_logger.info(f"Beacon detected during phase '{phase}'")
                return True
            except asyncio.TimeoutError:
                self.audit_logger.info(
                    f"No beacon detected within {timeout_seconds:.1f}s during phase '{phase}'"
                )
                return False

        def _detect_challenge_signals(
            *,
            final_url: str,
            page_title: str,
            request_urls: List[str],
            total_requests: int,
            has_tracking: bool,
            has_container: bool,
        ) -> Dict[str, Any]:
            """
            Best-effort anti-bot/interstitial detection.
            When challenge pages are loaded, analytics tags are often absent and should be WARN, not hard FAIL.
            """
            lower_url = (final_url or "").lower()
            lower_title = (page_title or "").lower()
            req_urls = request_urls or []
            lower_req_urls = [u.lower() for u in req_urls]

            challenge_signals: List[str] = []

            title_markers = (
                "just a moment",
                "attention required",
                "checking your browser",
                "access denied",
                "bot verification",
                "challenge",
            )
            for marker in title_markers:
                if marker in lower_title:
                    challenge_signals.append(f"title:{marker}")

            url_markers = (
                "/cdn-cgi/challenge",
                "cf-chl",
                "cloudflare",
                "/captcha",
                "/challenge",
            )
            for marker in url_markers:
                if marker in lower_url:
                    challenge_signals.append(f"url:{marker}")

            # Request-level hints commonly seen on interstitial pages.
            request_markers = (
                "/cdn-cgi/",
                "cloudflareinsights.com",
                "radar.cloudflare.com",
                "cdn-cgi/rum",
            )
            marker_hits = 0
            for req_url in lower_req_urls[:40]:
                if any(marker in req_url for marker in request_markers):
                    marker_hits += 1
            if marker_hits >= 3:
                challenge_signals.append(f"requests:cloudflare_like={marker_hits}")

            suspiciously_low_requests = total_requests > 0 and total_requests <= 35
            if suspiciously_low_requests and not has_tracking and not has_container and marker_hits > 0:
                challenge_signals.append("requests:low_volume_without_tracking")

            challenge_detected = len(challenge_signals) > 0 and not has_tracking
            reason = (
                "Likely anti-bot/interstitial response captured instead of full destination page"
                if challenge_detected
                else None
            )
            return {
                "challenge_detected": challenge_detected,
                "challenge_reason": reason,
                "challenge_signals": challenge_signals,
            }
        
        # Capture ALL network requests and responses
        async def handle_request(request):
            url_str = request.url
            resource_type = request.resource_type
            all_requests.append({'url': url_str, 'type': resource_type})

            def _extract_pagename_from_querystring(payload: str) -> List[str]:
                """Best-effort parse for PageName-like fields from querystring payloads."""
                if not payload or not isinstance(payload, str):
                    return []
                try:
                    parsed = parse_qs(payload, keep_blank_values=False)
                except Exception:
                    return []

                candidates: List[str] = []
                for key in ("pageName", "gn"):
                    values = parsed.get(key, [])
                    for v in values:
                        if isinstance(v, str) and v.strip():
                            candidates.append(v.strip())
                return candidates

            def _extract_pagename_from_websdk_json(payload: str) -> List[str]:
                """Best-effort parse for WebSDK xdm.web.webPageDetails.name."""
                if not payload or not isinstance(payload, str):
                    return []
                payload_str = payload.strip()
                if not payload_str:
                    return []
                # Avoid expensive parsing for clearly non-JSON payloads
                if not (payload_str.startswith("{") or payload_str.startswith("[")):
                    return []
                try:
                    data = json.loads(payload_str)
                except Exception:
                    return []

                def _get_nested_name(obj: Any) -> Optional[str]:
                    if not isinstance(obj, dict):
                        return None
                    xdm = obj.get("xdm")
                    if not isinstance(xdm, dict):
                        return None
                    web = xdm.get("web")
                    if not isinstance(web, dict):
                        return None
                    details = web.get("webPageDetails")
                    if not isinstance(details, dict):
                        return None
                    name = details.get("name")
                    if isinstance(name, str) and name.strip():
                        return name.strip()
                    return None

                found: List[str] = []
                if isinstance(data, dict):
                    name = _get_nested_name(data)
                    if name:
                        found.append(name)
                elif isinstance(data, list):
                    for item in data:
                        name = _get_nested_name(item)
                        if name:
                            found.append(name)
                return found
            
            # Log Adobe Analytics related requests
            if '/b/ss/' in url_str:
                self.audit_logger.info(f"Adobe Analytics beacon detected: {url_str[:100]}...")
            elif 'launch-' in url_str and '.js' in url_str:
                self.audit_logger.info(f"Adobe Launch script detected: {url_str}")
            elif 'satelliteLib-' in url_str and '.js' in url_str:
                self.audit_logger.info(f"Adobe DTM script detected: {url_str}")
            
            # Check for /b/ss/ API calls (Adobe Analytics beacon ONLY)
            if '/b/ss/' in url_str:
                timestamp = datetime.now()
                post_data = ""
                try:
                    if request.method and request.method.upper() == "POST":
                        post_data = request.post_data or ""
                except Exception:
                    post_data = ""
                ss_calls.append(url_str)
                ss_call_timestamps.append((url_str, timestamp, post_data))
                self._record_live_ss_beacon(url_str, post_data)
                beacon_seen_event.set()
                
                # Extract RSID from URL path
                try:
                    match = re.search(r'/b/ss/([^/]+)/', url_str)
                    if match:
                        rsid = match.group(1)
                        rsid_list = [r.strip() for r in rsid.split(',')]
                        rsids_found.update(rsid_list)
                except Exception as e:
                    # Silently continue if regex extraction fails
                    pass
                
                # Extract pageName from query parameters
                try:
                    if 'pageName=' in url_str:
                        pagename_match = re.search(r'pageName=([^&]+)', url_str)
                        if pagename_match:
                            pagename = pagename_match.group(1)
                            pagenames_found.append(pagename)
                    elif 'gn=' in url_str:
                        gn_match = re.search(r'gn=([^&]+)', url_str)
                        if gn_match:
                            pagename = gn_match.group(1)
                            pagenames_found.append(pagename)

                    # Also attempt to extract from POST body (common when requests are POST-only)
                    if request.method and request.method.upper() == "POST":
                        post_data = request.post_data
                        if post_data:
                            pagenames_found.extend(_extract_pagename_from_querystring(post_data))
                except Exception as e:
                    # Silently continue if regex extraction fails
                    pass

            # WebSDK / Edge Network calls (common for Adobe Experience Platform Web SDK)
            # Examples: edge.adobedc.net/ee/, /collect, /interact
            is_websdk_call = (
                ("edge.adobedc.net" in url_str)
                or ("/ee/" in url_str)
                or ("/interact" in url_str)
            )
            if is_websdk_call:
                websdk_calls.append(url_str)
                beacon_seen_event.set()
                try:
                    if request.method and request.method.upper() == "POST":
                        post_data = request.post_data
                        if post_data:
                            pagenames_found.extend(_extract_pagename_from_websdk_json(post_data))
                            # Best-effort: extract Alloy implementationDetails.version from /ee payloads
                            # Example: implementationDetails: { name: ".../alloy/reactor", version: "2.31.1+2.34.1", environment: "browser" }
                            if "/ee" in url_str:
                                try:
                                    payload = json.loads(post_data)
                                    impl = None
                                    if isinstance(payload, dict):
                                        if isinstance(payload.get("implementationDetails"), dict):
                                            impl = payload.get("implementationDetails")
                                        elif isinstance(payload.get("meta"), dict) and isinstance(payload["meta"].get("implementationDetails"), dict):
                                            impl = payload["meta"].get("implementationDetails")
                                    if isinstance(impl, dict):
                                        ver = impl.get("version")
                                        if isinstance(ver, str) and ver.strip():
                                            alloy_versions_found.append(ver.strip())
                                except Exception:
                                    pass
                except Exception:
                    pass
            
            # Check for Adobe Launch Container (prod + env builds like -development.min.js)
            if is_launch_script_url(url_str):
                key = _dedupe_key(url_str)
                if key and key not in launch_script_keys:
                    launch_script_keys.add(key)
                    launch_scripts.append(url_str)
            
            # Check for DTM (Dynamic Tag Management)
            if re.search(r'satelliteLib-[a-zA-Z0-9]+(?:\.min)?\.js', url_str):
                key = _dedupe_key(url_str)
                if key and key not in dtm_script_keys:
                    dtm_script_keys.add(key)
                    dtm_scripts.append(url_str)

            # GA4 via GTM - capture all GA4 collect hits (regional hosts, /g/collect and /mp/collect)
            try:
                parsed = urlparse(url_str)
                if self._is_ga4_collect(parsed.hostname or "", parsed.path):
                    try:
                        post_data = ""
                        if request.method and request.method.upper() == "POST":
                            post_data = request.post_data or ""
                    except Exception:
                        post_data = ""

                    self._append_ga4_collect_events(
                        request_url=url_str,
                        query=parsed.query,
                        post_data=post_data,
                        fallback_url=url,
                    )
            except Exception:
                # GA4 parsing is best-effort; ignore failures
                pass
        
        async def handle_response(response):
            """
            Handle response events from the page.
            
            TODO: Implement response handling logic if needed for future enhancements.
            Currently a placeholder for potential response monitoring functionality.
            """
            pass
        
        self.page.on("request", handle_request)
        self.page.on("response", handle_response)
        
        try:
            # Check for cancellation before navigation
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled before page navigation")
                return self._create_cancelled_result(url)
            
            # Navigate to the page
            self.audit_logger.info(f"Navigating to page: {url}")
            await self.page.goto(url, wait_until="domcontentloaded", timeout=30000)  # Reduced from 60s → 30s
            self.audit_logger.info("Page navigation completed successfully")
            
            # Check for cancellation after navigation
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled after page navigation")
                return self._create_cancelled_result(url)
            
            # Wait for network to settle
            try:
                await self.page.wait_for_load_state("networkidle", timeout=8000)  # Reduced from 15s → 8s
            except Exception as e:
                # Network may not settle within timeout, continue anyway
                logger.debug(f"Network did not settle within timeout: {e}")
                pass

            # Wait a bit for early beacons (some sites fire on initial load)
            await _wait_for_beacon(timeout_seconds=4.0, phase="post-navigation")  # Reduced from 8s → 4s
            
            # Check for cancellation after network settles
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled after network settled")
                return self._create_cancelled_result(url)
            
            # Small delay for late-loading tags/CMP rendering
            await asyncio.sleep(1)  # Reduced from 2s → 1s (late-loading tags delay)
            
            # Check for cancellation after sleep
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled after sleep")
                return self._create_cancelled_result(url)
            
            # Try to accept cookies silently
            self.audit_logger.info("Handling cookie consent...")
            try:
                cookie_selectors = [
                    'button:has-text("Accept")',
                    'button:has-text("accept")',
                    'button:has-text("Agree")',
                    'button:has-text("I agree")',
                    'button:has-text("Allow")',
                    '[id*="accept"]',
                    '[class*="accept"]',
                    '.cookie-accept',
                    '#cookie-accept'
                ]
                
                for selector in cookie_selectors:
                    try:
                        button = self.page.locator(selector).first
                        if await button.is_visible(timeout=500):
                            await button.click()
                            await asyncio.sleep(1)  # Reduced from 2s → 1s after cookie accept
                            break
                    except Exception as e:
                        # Continue trying other selectors if this one fails
                        continue
            except Exception as e:
                # Silently continue if cookie consent handling fails
                logger.debug(f"Error handling cookie consent: {e}")
                pass
            
            # Simulate user interactions
            self.audit_logger.info("Simulating user interactions...")
            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight / 3)")
            await asyncio.sleep(1)  # Reduced from 2s → 1s after first scroll
            
            # Check for cancellation after first scroll
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled during user interactions")
                return self._create_cancelled_result(url)
            
            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
            await asyncio.sleep(1)  # Reduced from 2s → 1s after second scroll
            
            # Check for cancellation after second scroll
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled during user interactions")
                return self._create_cancelled_result(url)
            
            await self.page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(1)  # Reduced from 2s → 1s after third scroll
            
            # Check for cancellation after third scroll
            if self.audit_session_id and self._is_audit_cancelled(self.audit_session_id):
                self.audit_logger.info("Audit cancelled during user interactions")
                return self._create_cancelled_result(url)
            
            try:
                await self.page.mouse.move(100, 100)
                await self.page.mouse.move(500, 500)
            except Exception as e:
                # Mouse movement is optional, continue if it fails
                logger.debug(f"Error moving mouse: {e}")
                pass
            
            # Wait for beacons after interactions (click/scroll-triggered beacons)
            await _wait_for_beacon(timeout_seconds=6.0, phase="post-interactions")  # Reduced from 12s → 6s
            
            # Check JavaScript window object for Adobe Analytics
            self.audit_logger.info("Checking JavaScript objects...")
            js_check = await self.page.evaluate("""
                () => {
                    return {
                        hasS: typeof window.s !== 'undefined',
                        hasSatellite: typeof window._satellite !== 'undefined',
                        hasAppMeasurement: typeof window.AppMeasurement !== 'undefined',
                        sVersion: window.s && window.s.version ? window.s.version : null,
                        satelliteVersion: window._satellite && window._satellite.buildInfo ? window._satellite.buildInfo.buildDate : null,
                        aep_org_id: (window._satellite && window._satellite.company && window._satellite.company.orgId) ? window._satellite.company.orgId : null
                    }
                }
            """)
            
            # Search through all requests for beacon patterns
            for req in all_requests:
                req_url = req['url']
                if '/b/ss/' in req_url and req_url not in ss_calls:
                    ss_calls.append(req_url)
            
            # Determine results
            has_adobe = (
                len(ss_calls) > 0
                or len(websdk_calls) > 0
                or js_check['hasS']
                or js_check['hasAppMeasurement']
            )
            has_container = len(launch_scripts) > 0 or js_check['hasSatellite']
            has_dtm = len(dtm_scripts) > 0

            page_title = ""
            try:
                page_title = await self.page.title()
            except Exception:
                page_title = ""
            final_url = self.page.url if self.page else url
            challenge_meta = _detect_challenge_signals(
                final_url=final_url,
                page_title=page_title,
                request_urls=[req.get("url", "") for req in all_requests[:40]],
                total_requests=len(all_requests),
                has_tracking=(len(ss_calls) > 0) or (len(websdk_calls) > 0),
                has_container=has_container,
            )

            challenge_screenshot_path = None
            if challenge_meta.get("challenge_detected"):
                try:
                    screenshot_dir = os.path.join(
                        os.path.dirname(__file__),
                        "..",
                        "logs",
                        "system",
                        "challenge_screenshots",
                    )
                    screenshot_dir = os.path.abspath(screenshot_dir)
                    os.makedirs(screenshot_dir, exist_ok=True)
                    screenshot_name = f"challenge_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid4().hex[:8]}.png"
                    challenge_screenshot_path = os.path.join(screenshot_dir, screenshot_name)
                    await self.page.screenshot(path=challenge_screenshot_path, full_page=True)
                except Exception as screenshot_error:
                    logger.debug(f"Failed to capture challenge screenshot: {screenshot_error}")
                    challenge_screenshot_path = None
            
            # Analyze multiple server calls
            server_call_analysis = self._analyze_multiple_server_calls(ss_call_timestamps, page_load_start)
            
            self.audit_logger.info("Detection Results:")
            self.audit_logger.info(f"  - Adobe Analytics beacons (/b/ss/): {len(ss_calls)} found")
            self.audit_logger.info(f"  - Adobe WebSDK calls (Edge): {len(websdk_calls)} found")
            self.audit_logger.info(f"  - Adobe Analytics JS objects: s={js_check['hasS']}, AppMeasurement={js_check['hasAppMeasurement']}")
            self.audit_logger.info(f"  - Adobe Launch scripts: {len(launch_scripts)} found")
            self.audit_logger.info(f"  - Adobe DTM scripts: {len(dtm_scripts)} found")
            self.audit_logger.info(f"  - RSIDs found: {len(rsids_found)} - {list(rsids_found)}")
            # Deduplicate pagenames for logging (after all beacons collected)
            unique_pagenames_log = list(dict.fromkeys(pagenames_found))  # Preserves order, removes duplicates
            if len(unique_pagenames_log) < len(pagenames_found):
                self.audit_logger.info(f"  - PageNames found: {len(unique_pagenames_log)} unique (from {len(pagenames_found)} total beacons) - {unique_pagenames_log}")
            else:
                self.audit_logger.info(f"  - PageNames found: {len(pagenames_found)} - {pagenames_found}")
            self.audit_logger.info(f"  - Total network requests: {len(all_requests)}")
            if challenge_meta.get("challenge_detected"):
                self.audit_logger.warning(
                    f"  - Challenge/interstitial detected: {challenge_meta.get('challenge_signals', [])}"
                )
            
            # Log sample of network requests for debugging
            if all_requests:
                self.audit_logger.info("Sample network requests:")
                for i, req in enumerate(all_requests[:10]):  # Show first 10 requests
                    self.audit_logger.info(f"  {i+1}. {req['type']}: {req['url'][:80]}...")
                if len(all_requests) > 10:
                    self.audit_logger.info(f"  ... and {len(all_requests) - 10} more requests")
            
            return {
                "adobe_analytics_beacons": (len(ss_calls) > 0) or (len(websdk_calls) > 0),
                "adobe_analytics_js": js_check['hasS'] or js_check['hasAppMeasurement'],
                "adobe_launch": has_container,
                "adobe_dtm": has_dtm,
                "beacon_urls": ss_calls + websdk_calls,
                "ss_beacon_urls": ss_calls,
                "websdk_urls": websdk_calls,
                "js_objects": js_check,
                "launch_scripts": launch_scripts,
                "dtm_scripts": dtm_scripts,
                "rsids_found": list(rsids_found),
                "pagenames_found": pagenames_found,
                "aep_org_id": js_check.get("aep_org_id") if isinstance(js_check, dict) else None,
                "alloy_versions": ",".join(list(dict.fromkeys(alloy_versions_found))) if alloy_versions_found else None,
                "multiple_server_call_analysis": server_call_analysis,
                "total_requests": len(all_requests),
                "final_url": final_url,
                "page_title": page_title,
                "challenge_detected": challenge_meta.get("challenge_detected", False),
                "challenge_reason": challenge_meta.get("challenge_reason"),
                "challenge_signals": challenge_meta.get("challenge_signals", []),
                "challenge_debug": {
                    "final_url": final_url,
                    "page_title": page_title,
                    "request_count": len(all_requests),
                    "sample_requests": all_requests[:20],
                    "screenshot_path": challenge_screenshot_path,
                },
            }
            
        except Exception as e:
            self.audit_logger.error(f"Error during Adobe Analytics detection: {str(e)}")
            return {
                "adobe_analytics_beacons": False,
                "adobe_analytics_js": False,
                "adobe_launch": False,
                "adobe_dtm": False,
                "beacon_urls": [],
                "ss_beacon_urls": [],
                "websdk_urls": [],
                "js_objects": {},
                "launch_scripts": [],
                "dtm_scripts": [],
                "rsids_found": [],
                "pagenames_found": [],
                "aep_org_id": None,
                "alloy_versions": None,
                "multiple_server_call_analysis": None,
                "total_requests": 0,
                "final_url": url,
                "page_title": None,
                "challenge_detected": False,
                "challenge_reason": None,
                "challenge_signals": [],
                "challenge_debug": {
                    "final_url": url,
                    "page_title": None,
                    "request_count": 0,
                    "sample_requests": [],
                    "screenshot_path": None,
                },
            }
    
    def _analyze_multiple_server_calls(
        self,
        ss_call_timestamps: List[Tuple[str, datetime, str]],
        page_load_start: datetime,
    ) -> Dict[str, Any]:
        """Analyze page-view beacon patterns; ignore s.tl() link hits."""
        if not ss_call_timestamps:
            return {
                'has_issue': False,
                'severity': 'NONE',
                'message': 'No Adobe Analytics beacons detected',
            }

        beacon_details: List[Dict[str, Any]] = []
        page_view_beacons: List[Dict[str, Any]] = []
        link_beacons: List[Dict[str, Any]] = []

        for i, (url, timestamp, post_data) in enumerate(ss_call_timestamps):
            time_since_load = (timestamp - page_load_start).total_seconds()
            if i > 0:
                prev_timestamp = ss_call_timestamps[i - 1][1]
                time_since_prev = (timestamp - prev_timestamp).total_seconds()
            else:
                time_since_prev = 0

            classification = classify_ss_beacon(url, post_data)
            detail = {
                'beacon_number': i + 1,
                'time_since_load': round(time_since_load, 2),
                'time_since_previous': round(time_since_prev, 2) if i > 0 else 0,
                'tracking_method': classification.get('method'),
                'beacon_kind': classification.get('kind'),
                'link_type': classification.get('link_type'),
                'interaction': classification.get('interaction') or '',
                'pageName': classification.get('pageName') or '',
                'url_snippet': url[:100] + '...' if len(url) > 100 else url,
            }
            beacon_details.append(detail)
            if classification.get('kind') == BEACON_KIND_PAGE_VIEW:
                page_view_beacons.append(detail)
            elif classification.get('kind') == BEACON_KIND_INTERACTION:
                link_beacons.append(detail)

        if len(page_view_beacons) <= 1:
            return {
                'has_issue': False,
                'severity': 'NONE',
                'message': (
                    'Single page-view beacon detected - optimal configuration'
                    if len(page_view_beacons) == 1
                    else 'No duplicate page-view beacons detected'
                ),
                'total_beacons': len(ss_call_timestamps),
                'page_view_beacons': len(page_view_beacons),
                'link_beacons': len(link_beacons),
                'beacon_details': beacon_details,
            }

        early_page_views = [
            beacon for beacon in page_view_beacons if beacon['time_since_load'] <= 3.0
        ]

        analysis: Dict[str, Any] = {
            'has_issue': True,
            'total_beacons': len(ss_call_timestamps),
            'page_view_beacons': len(page_view_beacons),
            'link_beacons': len(link_beacons),
            'beacon_details': beacon_details,
            'severity': 'WARNING',
            'recommendations': [],
        }

        if len(early_page_views) > 1:
            analysis['severity'] = 'CRITICAL'
            analysis['root_cause'] = 'Multiple s.t() page-view beacons on initial load'
            analysis['recommendations'] = [
                'CRITICAL ISSUE: Multiple page-view beacons (s.t) firing on initial load',
                'Root Cause: s.t() is being called multiple times in your implementation',
                'Check for:',
                '  1. Duplicate Adobe Launch rules (multiple "Page Load" rules)',
                '  2. s.t() called in both custom code AND Launch rule',
                '  3. Multiple script tags loading AppMeasurement',
                '  4. SPA (Single Page App) not properly handling route changes',
                'Action: Review Adobe Launch rules and remove duplicate s.t() calls',
            ]
        else:
            analysis['root_cause'] = 'Multiple page-view beacons detected after initial load'
            analysis['recommendations'] = [
                f'Found {len(page_view_beacons)} page-view beacon(s) (s.t) and {len(link_beacons)} link beacon(s) (s.tl)',
                'Verify duplicate page-view beacons are intentional virtual page views',
                'Link tracking (s.tl) beacons are expected for clicks, scrolls, and other interactions',
                'If unexpected duplicate page views occur, review SPA route-change rules and manual s.t() calls',
            ]

        return analysis
    
    def _map_scenario_to_prd_category(self, scenario_id: str, scenario_title: str) -> str:
        """
        Map scenario to PRD category for weighted scoring
        
        Categories:
        - Tag Presence Audit (1.5×): Core library presence checks
        - Library Validation (1.4×): Version and configuration validation
        - Interaction Tracking Audit (1.2×): Button/CTA click tracking
        - Form & Engagement Tracking Audit (1.2×): Form and scroll tracking
        - Error Detection (1.3×): 404 and error page tracking
        - Tracking Stability Audit (1.1×): JS errors and beacon failures (empty for now)
        - Tag Firing Behavior (1.3×): Duplicate events and multiple report suites
        """
        id_lower = scenario_id.lower()
        title_lower = scenario_title.lower()
        
        # Tag Presence Audit (1.5×)
        if id_lower in ['adobe_analytics_beacons', 'adobe_analytics_js', 'adobe_launch', 'gtm_tag_presence']:
            return 'Tag Presence Audit'

        # GTM / GA4 mappings
        if id_lower == 'ga4_page_view_coverage' or id_lower == 'gtm_library_validation':
            return 'Library Validation'
        if id_lower == 'ga4_duplicate_events':
            return 'Tag Firing Behavior'
        if id_lower == 'ga4_business_events_presence':
            return 'Interaction Tracking Audit'
        if id_lower == 'ga4_events_without_parameters':
            return 'Tracking Stability Audit'
        if id_lower == 'ga4_multiple_properties':
            return 'Library Validation'
        if id_lower == 'gtm_error_detection':
            return 'Error Detection'
        if id_lower.startswith('gtm_cta_') or id_lower == 'gtm_cta_tracking':
            return 'Interaction Tracking Audit'
        if id_lower.startswith('gtm_form_') or id_lower == 'gtm_form_tracking':
            return 'Form & Engagement Tracking Audit'
        
        # Library Validation (1.4×)
        if id_lower in ['adobe_dtm', 'rsid_detection', 'pagename_detection']:
            return 'Library Validation'
        
        # Interaction Tracking Audit (1.2×)
        if id_lower.startswith("scoped_interaction_not_found_") or id_lower.startswith(
            "aep_scoped_no_target_"
        ):
            return "Interaction Tracking Audit"
        if id_lower in {'button_click_tracking', 'button_tracking_summary'}:
            return 'Interaction Tracking Audit'
        if id_lower in {
            'click_to_phone_tracking',
            'click_to_whatsapp_tracking',
            'dropdown_menu_tracking',
            'location_interaction_tracking',
            'click_to_top_tracking',
        } or id_lower.startswith('cta_interaction_'):
            return 'Interaction Tracking Audit'
        
        # Form & Engagement Tracking Audit (1.2×)
        if id_lower.startswith('form_tracking_') or id_lower == 'scroll_depth_tracking':
            return 'Form & Engagement Tracking Audit'
        
        # Error Detection (1.3×)
        if id_lower == '404_tracking' or id_lower == 'page404_error_tagging' or '404' in title_lower or 'error page' in title_lower:
            return 'Error Detection'
        
        # Tracking Stability Audit (1.1×) - Empty for now, but in scoring
        # No scenarios map here yet
        
        # Tag Firing Behavior (1.3×)
        if id_lower in ['multiple_server_calls', 'multiple_report_suite']:
            return 'Tag Firing Behavior'
        
        # Default fallback
        return 'Tag Presence Audit'
    
    def _calculate_weighted_score(self, scenario_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Calculate weighted health score based on PRD categories
        
        Formula: Σ(Category Score × Weight) / Σ(Weight) × 100
        
        Status Points:
        - PASS = 1.0 (100% credit)
        - WARN = 0.5 (50% credit)
        - INFO = 0.0 (Neutral, doesn't affect score)
        - FAIL = 0.0 (0% credit)
        
        Returns:
            Dict with health_score, category_scores, and total_weight
        """
        # Category weights from PRD
        CATEGORY_WEIGHTS = {
            'Tag Presence Audit': 1.5,
            'Library Validation': 1.4,
            'Interaction Tracking Audit': 1.2,
            'Form & Engagement Tracking Audit': 1.2,
            'Error Detection': 1.3,
            'Tracking Stability Audit': 1.1,
            'Tag Firing Behavior': 1.3
        }
        
        # Status to points mapping
        STATUS_POINTS = {
            'PASS': 1.0,   # 100% credit
            'WARN': 0.5,   # 50% credit
            'ORPHAN': 0.0, # 0% credit (broken/disconnected CTA path)
            'INFO': 0.0,   # 0% credit (neutral)
            'FAIL': 0.0    # 0% credit
        }
        
        # Group scenarios by category
        category_scenarios = {}
        for scenario in scenario_results:
            category = self._map_scenario_to_prd_category(
                scenario.get('scenario_id', ''),
                scenario.get('scenario_title', '')
            )
            if category not in category_scenarios:
                category_scenarios[category] = []
            category_scenarios[category].append(scenario)
        
        # Calculate category scores
        category_scores = {}
        total_weight = 0
        weighted_sum = 0.0
        
        for category, scenarios in category_scenarios.items():
            if category not in CATEGORY_WEIGHTS:
                continue  # Skip unknown categories
            
            weight = CATEGORY_WEIGHTS[category]
            total_weight += weight
            
            # Calculate average score for this category
            category_points = 0.0
            total_scenarios = len(scenarios)
            
            for scenario in scenarios:
                status = scenario.get('status', 'FAIL')
                points = STATUS_POINTS.get(status, 0.0)
                category_points += points
            
            # Average score for category (0.0 to 1.0)
            category_score = category_points / total_scenarios if total_scenarios > 0 else 0.0
            
            # Count statuses
            passed = sum(1 for s in scenarios if s.get('status') == 'PASS')
            warned = sum(1 for s in scenarios if s.get('status') == 'WARN')
            failed = sum(1 for s in scenarios if s.get('status') == 'FAIL')
            orphaned = sum(1 for s in scenarios if s.get('status') == 'ORPHAN')
            info = sum(1 for s in scenarios if s.get('status') == 'INFO')
            
            category_scores[category] = {
                'score': category_score,
                'score_percentage': round(category_score * 100, 2),
                'total': total_scenarios,
                'passed': passed,
                'warned': warned,
                'failed': failed,
                'orphaned': orphaned,
                'info': info,
                'weight': weight
            }
            
            # Add to weighted sum
            weighted_sum += category_score * weight
        
        # Calculate overall score
        overall_score = (weighted_sum / total_weight * 100) if total_weight > 0 else 0
        
        return {
            'health_score': int(round(overall_score)),
            'category_scores': category_scores,
            'total_weight': total_weight,
            'weighted_sum': weighted_sum
        }

    def _generate_ga4_scenarios(self, ga4_events: List[Dict[str, Any]], current_url: str) -> List[Dict[str, Any]]:
        """
        Generate GA4 / GTM scenarios from captured GA4 hits for the current page.
        """
        scenarios: List[Dict[str, Any]] = []

        def _normalize(u: str) -> str:
            try:
                parsed = urlparse(u)
                host = (parsed.hostname or "").lower()
                if host.startswith("www."):
                    host = host[4:]
                path = parsed.path or "/"
                if path != "/" and path.endswith("/"):
                    path = path[:-1]
                return f"{host}{path}"
            except Exception:
                return u.strip().lower().lstrip("www/")

        normalized_current = _normalize(current_url)
        page_meta = self._ga4_page_element_metadata(current_url)

        events_for_page: List[Dict[str, Any]] = []
        measurement_ids: set[str] = set()

        for e in ga4_events:
            mid = e.get("measurementId")
            if mid and mid != "unknown":
                measurement_ids.add(mid)

            page_url = e.get("pageUrl") or current_url
            if _normalize(page_url) == normalized_current:
                events_for_page.append(e)

        # page_view coverage
        has_page_view = any(ev.get("eventName") == "page_view" for ev in events_for_page)
        scenarios.append({
            "scenario_id": "ga4_page_view_coverage",
            "scenario_title": "GA4 page_view coverage",
            "status": "PASS" if has_page_view else "FAIL",
            "evidence": [] if has_page_view else [f"Missing GA4 page_view on {current_url}"],
            "details": "GA4 page_view detected on this page" if has_page_view else "GA4 page_view event is not detected on this page",
            "ui_details": (
                "The page_view call fired when this page loaded."
                if has_page_view
                else "While loading this page, the page_view call did not occur."
            ),
            "element_metadata": dict(page_meta),
            "recommendation": (
                "Ensure GA4 page_view fires for this template via GTM triggers."
                if not has_page_view
                else "Keep GA4 page_view firing consistently on this page."
            ),
        })

        # duplicate events — use initial page-load /g/collect requests only (scroll reload excluded)
        dup_source = getattr(self, "_page_load_ga4_hits", None) or ga4_events
        page_load_events_for_page: List[Dict[str, Any]] = []
        for e in dup_source:
            page_url = e.get("pageUrl") or current_url
            if _normalize(page_url) == normalized_current:
                page_load_events_for_page.append(e)

        dup_evidence = self._duplicate_ga4_collect_evidence(
            page_load_events_for_page,
            current_url,
        )
        if dup_evidence:
            dup_gap_details = self._duplicate_ga4_gap_details(page_load_events_for_page)
            scenarios.append({
                "scenario_id": "ga4_duplicate_events",
                "scenario_title": "Duplicate GA4 events via GTM",
                "status": "WARN",
                "evidence": dup_evidence,
                "gap_details": dup_gap_details,
                "details": "Some GA4 events are firing more than once per page load.",
                "ui_details": "A duplicate page_view call occurred while loading this page.",
                "element_metadata": dict(page_meta),
                "recommendation": "Review GTM triggers for the reported events and ensure each event fires only once per page load unless intentional.",
            })

        # business events
        biz_hits = [e for e in events_for_page if e.get("eventName") in BUSINESS_EVENTS]
        scenarios.append({
            "scenario_id": "ga4_business_events_presence",
            "scenario_title": "Business events tracked via GA4 & GTM",
            "status": "PASS" if biz_hits else "INFO",
            "evidence": [
                f'{e.get("eventName")} on {e.get("pageUrl")} params={json.dumps(e.get("parameters", {}))}'
                for e in biz_hits
            ][:10],
            "details": "Business events (e.g., purchase, add_to_cart, form_submit) detected on this page"
            if biz_hits
            else "No business events detected in GA4 on this page",
            "element_metadata": dict(page_meta),
            "recommendation": (
                "Configure GTM to send key business events (e.g., add_to_cart, purchase, form_submit) to GA4 from this page."
                if not biz_hits
                else "Verify that all key conversion and engagement events for this page are mapped correctly to GA4."
            ),
        })

        # events without ep.* parameters
        bare_events = [
            e for e in events_for_page
            if e.get("eventName") != "page_view" and not e.get("parameters")
        ]
        if bare_events:
            missing_gap_details: List[Dict[str, Any]] = []
            for e in bare_events[:10]:
                event_name = str(e.get("eventName") or "").strip()
                params = e.get("parameters") if isinstance(e.get("parameters"), dict) else {}
                missing_keys = [
                    str(k)
                    for k in params.keys()
                    if str(k).startswith("ep.") and not params.get(k)
                ]
                if not missing_keys:
                    missing_keys = ["ep.*"]
                missing_gap_details.append(
                    {
                        "kind": "missing_parameters",
                        "event_name": event_name,
                        "parameters": missing_keys,
                    }
                )
            scenarios.append({
                "scenario_id": "ga4_events_without_parameters",
                "scenario_title": "GA4 events missing custom parameters",
                "status": "WARN",
                "evidence": [
                    f'{e.get("eventName")} on {e.get("pageUrl")} (no ep.* parameters)'
                    for e in bare_events
                ][:10],
                "gap_details": missing_gap_details,
                "details": "Some GA4 events fire without custom event parameters (ep.*), limiting reporting detail.",
                "ui_details": "On this page load call, the custom event parameter is missing.",
                "element_metadata": dict(page_meta),
                "recommendation": "Add meaningful ep.* parameters (e.g., ep.value, ep.item_id, ep.form_id) to non-page_view events so GA4 reports have useful context.",
            })

        # multiple GA4 properties
        if len(measurement_ids) > 1:
            scenarios.append({
                "scenario_id": "ga4_multiple_properties",
                "scenario_title": "Multiple GA4 properties via GTM",
                "status": "WARN",
                "evidence": [f"Measurement IDs: {', '.join(sorted(measurement_ids))}"],
                "gap_details": [
                    {"measurement_id": mid, "name": mid}
                    for mid in sorted(measurement_ids)
                ],
                "details": "Multiple distinct GA4 measurement IDs detected in GA4 traffic.",
                "ui_details": "On this page load, more than one measurement ID is in use.",
                "element_metadata": dict(page_meta),
                "recommendation": "Confirm that using multiple GA4 properties is intentional. If not, consolidate to a single property or scope each property to specific domains/environments.",
            })

        return scenarios
    
    def _generate_scenario_results(self, detection_results: Dict[str, Any], cta_results: Optional[Dict[str, Any]] = None, scroll_results: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Generate scenario results based on detection results"""
        scenarios = []
        challenge_detected = bool(detection_results.get("challenge_detected", False))
        challenge_reason = detection_results.get("challenge_reason") or "Automated session likely hit anti-bot/interstitial content."
        
        # Adobe Analytics Beacons
        scenarios.append({
            "scenario_id": "adobe_analytics_beacons",
            "scenario_title": "Adobe Analytics Beacons Detection",
            "status": (
                "PASS"
                if detection_results['adobe_analytics_beacons']
                else ("WARN" if challenge_detected else "FAIL")
            ),
            # Strictly use /b/ss/ calls for Adobe Analytics beacons (Launch/AppMeasurement).
            "evidence": (
                detection_results.get('ss_beacon_urls', [])
                if detection_results['adobe_analytics_beacons']
                else (detection_results.get("challenge_signals", []) if challenge_detected else [])
            ),
            "details": (
                f"Found {len(detection_results.get('ss_beacon_urls', []))} Adobe Analytics beacons"
                if detection_results['adobe_analytics_beacons']
                else (
                    f"Beacon detection inconclusive due to challenge/interstitial response. {challenge_reason}"
                    if challenge_detected
                    else "No Adobe Analytics beacons found"
                )
            ),
            "recommendation": (
                "Adobe Analytics beacons are properly configured"
                if detection_results['adobe_analytics_beacons']
                else (
                    "Re-run this page with lower concurrency or retry manually; likely anti-bot/interstitial response."
                    if challenge_detected
                    else "Implement Adobe Analytics beacon tracking"
                )
            )
        })
        
        # Adobe Analytics JavaScript
        scenarios.append({
            "scenario_id": "adobe_analytics_js",
            "scenario_title": "Adobe Analytics JavaScript Objects",
            "status": (
                "PASS"
                if detection_results['adobe_analytics_js']
                else ("WARN" if challenge_detected else "FAIL")
            ),
            "evidence": (
                [
                    f"window.s: {detection_results['js_objects'].get('hasS', False)}",
                    f"AppMeasurement: {detection_results['js_objects'].get('hasAppMeasurement', False)}",
                ]
                if detection_results['adobe_analytics_js']
                else (detection_results.get("challenge_signals", []) if challenge_detected else [])
            ),
            "details": (
                f"JavaScript objects detected: s={detection_results['js_objects'].get('hasS', False)}, AppMeasurement={detection_results['js_objects'].get('hasAppMeasurement', False)}"
                if detection_results['adobe_analytics_js']
                else (
                    f"JavaScript object detection inconclusive due to challenge/interstitial response. {challenge_reason}"
                    if challenge_detected
                    else "No Adobe Analytics JavaScript objects found"
                )
            ),
            "recommendation": (
                "Adobe Analytics JavaScript is properly loaded"
                if detection_results['adobe_analytics_js']
                else (
                    "Re-run this page with lower concurrency or retry manually; likely anti-bot/interstitial response."
                    if challenge_detected
                    else "Load Adobe Analytics JavaScript library"
                )
            )
        })
        
        launch_script_count = len(detection_results.get("launch_scripts") or [])
        js_objects = detection_results.get("js_objects") or {}
        launch_via_satellite = bool(js_objects.get("hasSatellite"))
        # Adobe Launch Container
        scenarios.append({
            "scenario_id": "adobe_launch",
            "scenario_title": "Adobe Launch Container",
            "status": (
                "PASS"
                if detection_results['adobe_launch']
                else ("WARN" if challenge_detected else "FAIL")
            ),
            "evidence": (
                detection_results['launch_scripts']
                if detection_results['adobe_launch']
                else (detection_results.get("challenge_signals", []) if challenge_detected else [])
            ),
            "details": (
                (
                    f"Found {launch_script_count} Launch script(s)"
                    if launch_script_count > 0
                    else "Adobe Launch container detected via _satellite (Launch script loaded at runtime)"
                    if launch_via_satellite
                    else "Adobe Launch container detected"
                )
                if detection_results['adobe_launch']
                else (
                    f"Launch container detection inconclusive due to challenge/interstitial response. {challenge_reason}"
                    if challenge_detected
                    else "No Adobe Launch container found"
                )
            ),
            "recommendation": (
                "Adobe Launch container is properly configured"
                if detection_results['adobe_launch']
                else (
                    "Re-run this page with lower concurrency or retry manually; likely anti-bot/interstitial response."
                    if challenge_detected
                    else "Implement Adobe Launch container"
                )
            )
        })
        
        # Adobe DTM (Legacy)
        scenarios.append({
            "scenario_id": "adobe_dtm",
            "scenario_title": "Adobe DTM (Legacy)",
            "status": "FAIL" if detection_results['adobe_dtm'] else "PASS",
            "evidence": detection_results['dtm_scripts'] if detection_results['adobe_dtm'] else [],
            "details": f"Found {len(detection_results['dtm_scripts'])} DTM scripts - DTM is deprecated" if detection_results['adobe_dtm'] else "No Adobe DTM detected - using modern implementation",
            "recommendation": "Migrate from Adobe DTM to Adobe Launch" if detection_results['adobe_dtm'] else "Adobe DTM not detected - good"
        })
        
        # Multiple Server Call Analysis
        if detection_results['multiple_server_call_analysis'] and detection_results['multiple_server_call_analysis']['has_issue']:
            msc = detection_results['multiple_server_call_analysis']
            scenarios.append({
                "scenario_id": "multiple_server_calls",
                "scenario_title": "Multiple Server Call Analysis",
                "status": "FAIL" if msc['severity'] == 'CRITICAL' else "WARN",
                "evidence": [
                    f"Total beacons: {msc['total_beacons']}",
                    f"Page-view beacons (s.t): {msc.get('page_view_beacons', 0)}",
                    f"Link beacons (s.tl): {msc.get('link_beacons', 0)}",
                ],
                "details": f"Root cause: {msc['root_cause']}",
                "recommendation": "; ".join(msc['recommendations'][:2])
            })
        else:
            msc = detection_results.get('multiple_server_call_analysis') or {}
            page_view_count = msc.get('page_view_beacons', 0)
            link_count = msc.get('link_beacons', 0)
            scenarios.append({
                "scenario_id": "multiple_server_calls",
                "scenario_title": "Multiple Server Call Analysis",
                "status": "PASS",
                "evidence": [
                    f"Page-view beacons (s.t): {page_view_count}",
                    f"Link beacons (s.tl): {link_count}",
                ],
                "details": msc.get(
                    'message',
                    'No duplicate page-view beacons detected',
                ),
                "recommendation": "Adobe Analytics page-view beacon configuration is optimal"
            })
        
        # RSID Detection
        scenarios.append({
            "scenario_id": "rsid_detection",
            "scenario_title": "RSID Detection and Validation",
            "status": "PASS" if len(detection_results['rsids_found']) > 0 else "FAIL",
            "evidence": detection_results['rsids_found'],
            "details": f"Found {len(detection_results['rsids_found'])} RSID(s): {', '.join(detection_results['rsids_found'])}" if detection_results['rsids_found'] else "No RSID found in beacons",
            "recommendation": "RSID is properly configured" if detection_results['rsids_found'] else "Add RSID to Adobe Analytics configuration"
        })

        # Multiple Report Suite (MRS) Detection - explicit per-URL scenario
        try:
            rsids = detection_results.get('rsids_found', []) or []
            mrs_status = "FAIL" if len(rsids) > 1 else "PASS"
            mrs_details = (
                f"Multiple report suites detected on the same page: {', '.join(rsids)}"
                if len(rsids) > 1
                else "Single (or no) report suite detected"
            )
            # normalize url: ensure https, strip fragments/query
            normalized_url = (
                detection_results.get("url")
                or detection_results.get("page_url")
                or detection_results.get("final_url")
                or ""
            )
            if normalized_url and not normalized_url.startswith(("http://", "https://")):
                normalized_url = f"https://{normalized_url}"
            mrs_evidence = [
                f"RSIDs: {', '.join(rsids) if rsids else 'none'}",
                f"__METADATA_SOURCE_URL__:{normalized_url}__"
            ]

            scenarios.append({
                "scenario_id": "multiple_report_suite",
                "scenario_title": "Multiple Report Suite",
                "status": mrs_status,
                "evidence": mrs_evidence,
                "details": mrs_details,
                "recommendation": "Ensure only one report suite is active per page" if mrs_status == "FAIL" else "No action required",
                "source_url": normalized_url
            })
        except Exception:
            # Do not block audit if MRS scenario creation fails
            pass
        
        # PageName Detection
        # Deduplicate pagenames AFTER all beacons have been analyzed
        # This happens at scenario creation time, not during beacon collection
        all_pagenames = detection_results['pagenames_found']  # Contains all pagenames from all beacons
        
        # Deduplicate while preserving order (first occurrence kept)
        unique_pagenames = []
        seen_pagenames = set()
        for pagename in all_pagenames:
            # Normalize pagename for comparison (strip whitespace, handle URL encoding)
            normalized = pagename.strip() if pagename else ""
            if normalized and normalized not in seen_pagenames:
                unique_pagenames.append(normalized)
                seen_pagenames.add(normalized)
        
        # Calculate counts
        unique_count = len(unique_pagenames)
        total_count = len(all_pagenames)
        
        # Build details string showing unique count and names
        if unique_pagenames:
            details_text = f"Found {unique_count} unique PageName(s)"
            if total_count > unique_count:
                details_text += f" (from {total_count} total beacon(s))"
            details_text += f": {', '.join(unique_pagenames)}"
        else:
            details_text = "No PageName found in beacons"
        
        scenarios.append({
            "scenario_id": "pagename_detection",
            "scenario_title": "PageName Detection and Validation",
            "status": "PASS" if unique_count > 0 else "FAIL",
            "evidence": all_pagenames,  # Keep all pagenames in evidence for debugging
            "details": details_text,  # Display only unique pagenames
            "recommendation": "PageName is properly configured" if unique_count > 0 else "Add PageName to Adobe Analytics configuration"
        })
        
        # Button Click Tracking (CTA Analysis)
        if cta_results:
            # Create a summary scenario for Button Click Tracking
            success_rate = (cta_results['successful_interactions'] / cta_results['total_interactions'] * 100) if cta_results['total_interactions'] > 0 else 0
            summary_evidence = [
                f"Total interactions: {cta_results['total_interactions']}",
                f"Successful interactions: {cta_results['successful_interactions']}",
                f"Success rate: {success_rate:.1f}%",
                f"Link tracking calls: {cta_results['tracking_calls_with_link_params']}",
            ]
            # Surface per-CTA placement + section headings for UI metadata.
            for sc in (cta_results.get("cta_scenarios") or []):
                if sc.get("csv_only"):
                    continue
                cta_label = ""
                section_label = ""
                placement_label = ""
                det = str(sc.get("details") or "")
                te = re.search(r"Target Element:\s*(.+)", det, re.IGNORECASE)
                if te:
                    qm = re.search(r'"([^"]+)"', te.group(1))
                    if qm:
                        cta_label = qm.group(1).strip()
                if not cta_label:
                    dm = re.search(r'CTA\s+"([^"]+)"', det, re.IGNORECASE)
                    if dm:
                        cta_label = dm.group(1).strip()
                for ev in (sc.get("evidence") or []):
                    evs = str(ev)
                    pm = re.search(r'Placement:\s*"([^"]+)"', evs, re.IGNORECASE)
                    if pm and not placement_label:
                        placement_label = pm.group(1).strip()
                    pm2 = re.search(r'\[placement="([^"]+)"\]', evs, re.IGNORECASE)
                    if pm2 and not placement_label:
                        placement_label = cta_placement_display_label(pm2.group(1).strip())
                    sm = re.search(r'\[section="([^"]+)"\]', evs, re.IGNORECASE)
                    if sm and not section_label:
                        section_label = sm.group(1).strip()
                    sm2 = re.search(r'Section:\s*"([^"]+)"', evs, re.IGNORECASE)
                    if sm2 and not section_label:
                        section_label = sm2.group(1).strip()
                parts = []
                if placement_label:
                    parts.append(f'Placement: "{placement_label}"')
                if cta_label and section_label:
                    parts.append(f'CTA: "{cta_label}" | Section: "{section_label}"')
                elif section_label:
                    parts.append(f'Section: "{section_label}"')
                elif cta_label:
                    parts.append(f'CTA: "{cta_label}"')
                if parts:
                    summary_evidence.append(" | ".join(parts))
            scenarios.append({
                "scenario_id": "button_click_tracking",
                "scenario_title": "Button Click Tracking",
                "status": "PASS" if success_rate >= 70 else "WARN" if success_rate >= 40 else "FAIL",
                "evidence": summary_evidence[:12],
                "details": f"Button click tracking analysis completed with {success_rate:.1f}% success rate",
                "recommendation": "Button click tracking is working properly" if success_rate >= 70 else "Implement button click tracking properly",
                **(
                    {
                        "probed_interaction_keys": list(
                            cta_results.get("probed_interaction_keys") or []
                        )
                    }
                    if cta_results.get("probed_interaction_keys")
                    else {}
                ),
            })
        else:
            scope_runner = getattr(self, "interaction_scope_runner", None)
            if should_emit_click_tracking_scenario(scope_runner):
                scenarios.append({
                    "scenario_id": "button_click_tracking",
                    "scenario_title": "Button Click Tracking",
                    "status": "WARN",
                    "evidence": ["CTA tracking analysis returned no results (engine did not run or failed silently)"],
                    "details": "CTA tracking analysis could not be performed in the automated session; this is not a confirmed tracking failure.",
                    "recommendation": "Re-run with a stable session (consent accepted/authenticated) or validate link/click tracking manually for this page."
                })
        
        # Scroll Depth Tracking
        scope_runner = getattr(self, "interaction_scope_runner", None)
        if scroll_results or should_emit_scroll_tracking_scenario(scope_runner):
            scenarios.append(self._build_scroll_depth_scenario(scroll_results))
        extra_scroll = getattr(self, "_scroll_subtype_scenario_results", None) or []
        if extra_scroll:
            scenarios.extend(self._finalize_scroll_subtype_scenarios(extra_scroll))
        
        return scenarios

    def _gtm_session_scroll_evidence_for_audit_url(self, url: str) -> Dict[str, Any]:
        """Scroll-like GA4 hits from the full GTM audit session for this page URL (normalized)."""
        try:
            from core.interaction.scroll_engine import session_scroll_evidence_from_ga4_hits

            nt = self._normalize_url_for_cta_dr_match(url)
            return session_scroll_evidence_from_ga4_hits(
                self.ga4_hits or [],
                normalized_target=nt,
                normalize_url=self._normalize_url_for_cta_dr_match,
            )
        except Exception as ex:
            logger.debug("GTM session scroll evidence aggregation failed: %s", ex)
            return {
                "scroll_hit_count": 0,
                "sample_event_names": [],
                "ga4_session_scroll_percents": [],
            }

    def _build_scroll_depth_scenario(
        self,
        scroll_results: Optional[Dict[str, Any]],
        session_ga4_scroll_evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Build a normalized scroll depth scenario from analyzer output."""
        if not scroll_results:
            return {
                "scenario_id": "scroll_depth_tracking",
                "scenario_title": "Scroll Depth Tracking",
                "status": "WARN",
                "evidence": ["Scroll depth analysis returned no results (engine did not run or failed silently)"],
                "details": "Scroll depth analysis could not be performed in the automated session; this is not a confirmed tracking failure.",
                "recommendation": "Re-run with a stable session (consent accepted/authenticated) or validate scroll tracking manually for this page."
            }

        audit_mode = (
            scroll_results.get("audit_mode")
            or ("gtm" if self.audit_type == "gtm" else "adobe_launch")
        ).strip().lower()
        scroll_result = scroll_results.get('result')
        scroll_events = scroll_results.get('scroll_events_count', 0)
        aa_scroll = scroll_results.get('adobe_analytics_scroll_count', 0)
        aa_pev2_scroll = scroll_results.get('adobe_analytics_scroll_pev2_count', 0)
        websdk_scroll = scroll_results.get('websdk_scroll_count', 0)
        ga4_scroll = scroll_results.get('ga4_scroll_count', 0)
        ga4_percents = scroll_results.get('ga4_scroll_percents', []) or []
        aa_percents = scroll_results.get('adobe_aa_scroll_percents', []) or []
        ws_ms_summary = (scroll_results.get("websdk_scroll_milestones_summary") or "").strip()
        ga4_ms_summary = (scroll_results.get("ga4_scroll_milestones_summary") or "").strip()
        aa_ms_summary = (scroll_results.get("adobe_aa_scroll_milestones_summary") or "").strip()
        dl_ms_summary = (scroll_results.get("datalayer_scroll_milestones_summary") or "").strip()
        aa_all_ms = bool(scroll_results.get("adobe_aa_scroll_milestones_all_met"))
        if scroll_result == "PASS":
            status = "PASS"
        elif scroll_result == "WARN":
            status = "WARN"
        elif scroll_result == "INFO":
            status = "INFO"
        else:
            status = "FAIL"

        session_ev = session_ga4_scroll_evidence or {}
        session_uplift = False
        if (
            status == "FAIL"
            and audit_mode == "gtm"
            and int(session_ev.get("scroll_hit_count") or 0) > 0
        ):
            status = "WARN"
            session_uplift = True

        if status == "PASS":
            details = "Scroll depth analysis completed"
            if audit_mode == "gtm" and ga4_ms_summary:
                details = f"{details}. {ga4_ms_summary}"
            elif aa_pev2_scroll > 0 and aa_ms_summary:
                details = f"{details}. {aa_ms_summary}"
            elif websdk_scroll > 0 and ws_ms_summary:
                details = f"{details}. {ws_ms_summary}"
        elif status == "INFO" and audit_mode == "adobe_launch":
            details = (
                "Adobe Launch scroll depth tracking is Not Present for this page "
                "(no Adobe Analytics /b/ss/ scroll beacon observed). "
                "GA4/GTM signals are ignored for Launch audits."
            )
        elif status == "WARN":
            if session_uplift:
                details = (
                    "GA4 scroll-style events were captured for this page URL earlier in the audit session "
                    "(initial load, forms, or CTA interactions), but no qualifying scroll beacons were observed "
                    "during the dedicated automated scroll milestone pass. "
                    "This is classified as mistracked (tracking present or timing/consent mismatch), "
                    "not as missing tracking (dark data)."
                )
                sess_ms = (session_ev.get("ga4_scroll_milestones_summary") or "").strip()
                if sess_ms:
                    details = f"{details} Session GA4 milestone coverage: {sess_ms}."
                sp = session_ev.get("ga4_session_scroll_percents") or []
                if sp:
                    details = f"{details} Parsed depth values from session hits: {', '.join(sp)}."
            elif audit_mode == "adobe_launch":
                details = (
                    "Scroll depth analysis completed; not all 25/50/75/100% milestones were "
                    "observed in Adobe Analytics pev2 scroll hits."
                )
            else:
                details = "Scroll depth analysis completed; not all 25/50/75/100% milestones were observed in GA4 payloads."
            if audit_mode == "gtm" and ga4_ms_summary:
                details = f"{details} {ga4_ms_summary}"
            elif audit_mode == "adobe_launch" and aa_pev2_scroll > 0 and aa_ms_summary:
                details = f"{details} Adobe AA pev2 depth: {aa_ms_summary}."
            elif aa_pev2_scroll > 0 and aa_ms_summary:
                details = f"{details} {aa_ms_summary}"
            elif websdk_scroll > 0 and ws_ms_summary:
                details = f"{details} {ws_ms_summary}"
        else:
            if audit_mode == "gtm" and ga4_scroll > 0:
                details = (
                    "Scroll-classified GA4 hits were seen but no 25/50/75/100% depth milestones were confirmed. "
                    + (ga4_ms_summary or "Milestone summary unavailable.")
                )
            elif audit_mode == "adobe_launch" and aa_pev2_scroll > 0 and not aa_all_ms:
                details = (
                    "Scroll-classified Adobe /b/ss/ pev2 hits were seen but not all "
                    "25/50/75/100% depth milestones were confirmed. "
                    + (aa_ms_summary or "Milestone summary unavailable.")
                )
            elif audit_mode == "adobe_launch" and aa_scroll > 0 and aa_pev2_scroll == 0:
                details = (
                    "Scroll depth analysis: Adobe /b/ss/ calls were seen while scrolling, "
                    "but no beacon had pev2 indicating a scroll hit (e.g. pev2=scroll 75). "
                    f"AA /b/ss/ calls={aa_scroll}, pev2 scroll hits={aa_pev2_scroll}."
                )
            elif audit_mode == "adobe_launch":
                details = (
                    "Scroll depth analysis: no Adobe Analytics scroll-depth beacons were detected "
                    "after automated scrolling. "
                    f"Adobe Analytics scroll calls={aa_scroll}, pev2 scroll hits={aa_pev2_scroll}."
                )
            else:
                details = (
                    "Scroll depth analysis failed: no scroll-depth tracking beacons were detected "
                    "after automated scrolling. "
                    f"Scroll events captured={scroll_events}, "
                    f"Adobe Analytics scroll calls={aa_scroll}, "
                    f"Web SDK scroll calls={websdk_scroll}."
                    f" GA4 scroll calls={ga4_scroll}."
                )

        if status == "PASS":
            ui_details = "Scroll depth milestones were captured while scrolling this page."
        elif status == "INFO":
            ui_details = "Adobe Launch scroll depth tracking is Not Present on this page."
        elif status == "WARN":
            ui_details = (
                "Scroll calls were observed, but scroll depth milestones (25%, 50%, 75%, and 100%) "
                "were not all captured."
            )
        else:
            ui_details = "No scroll tracking call occurred while scrolling this page."

        if audit_mode == "adobe_launch":
            evidence = [
                f"Scroll events: {scroll_events}",
                f"Adobe Analytics: {aa_scroll}",
                f"Adobe Analytics pev2 scroll: {aa_pev2_scroll}",
                f"Adobe AA scroll percents: {', '.join(str(p) for p in aa_percents) if aa_percents else 'N/A'}",
            ]
        else:
            evidence = [
                f"Scroll events: {scroll_events}",
                f"Adobe Analytics: {aa_scroll}",
                f"Adobe Analytics pev2 scroll: {aa_pev2_scroll}",
                f"Adobe AA scroll percents: {', '.join(str(p) for p in aa_percents) if aa_percents else 'N/A'}",
                f"WebSDK: {websdk_scroll}",
                f"GA4: {ga4_scroll}",
                f"GA4 percents: {', '.join([str(p) for p in ga4_percents]) if ga4_percents else 'N/A'}",
            ]
        if session_uplift and int(session_ev.get("scroll_hit_count") or 0) > 0:
            evidence.append(
                "Session uplift: scroll-classified GA4 hit(s) matched this page URL outside the scroll-only window."
            )
            evidence.append(
                f"Session GA4 scroll hits (same URL): {int(session_ev.get('scroll_hit_count') or 0)}"
            )
            sn = session_ev.get("sample_event_names") or []
            if sn:
                evidence.append(f"Sample session event names: {', '.join(str(x) for x in sn)}")
            sperc = session_ev.get("ga4_session_scroll_percents") or []
            if sperc:
                evidence.append(f"Session parsed GA4 depth values: {', '.join(str(x) for x in sperc)}")
        if audit_mode == "gtm":
            if ga4_ms_summary:
                evidence.append(f"GA4 depth milestones: {ga4_ms_summary}")
        elif audit_mode == "adobe_launch":
            if aa_ms_summary:
                evidence.append(f"Adobe AA pev2 depth milestones: {aa_ms_summary}")
            if dl_ms_summary:
                evidence.append(f"Data layer scroll depth milestones: {dl_ms_summary}")
        else:
            if aa_pev2_scroll > 0 and aa_ms_summary:
                evidence.append(f"Adobe AA pev2 depth milestones: {aa_ms_summary}")
            elif websdk_scroll > 0 and ws_ms_summary:
                evidence.append(f"WebSDK depth milestones: {ws_ms_summary}")

        rec_pass = "Scroll tracking is working properly"
        rec_info = (
            "No Adobe Launch scroll depth implementation was detected for this interaction. "
            "Configure a Launch rule on the site's adobeDataLayer scroll event if tracking is required."
        )
        rec_warn = (
            "Scroll depth events did not cover all milestones; ensure scroll percentage "
            "(25%, 50%, 75%, and 100%) is sent in the data layer and reflected in Adobe "
            "Analytics pev2 scroll hits (e.g. pev2=scroll 75) as users scroll."
            if audit_mode == "adobe_launch"
            else "GA4 scroll events did not cover all depth milestones; ensure percent_scrolled "
            "(or equivalent) is sent for 25%, 50%, 75%, and 100% as users scroll."
        )
        rec_fail = "Implement or fix scroll depth tracking"
        if status == "PASS":
            recommendation = rec_pass
        elif status == "INFO":
            recommendation = rec_info
        elif status == "WARN":
            recommendation = rec_warn
        else:
            recommendation = rec_fail

        scenario = {
            "scenario_id": "scroll_depth_tracking",
            "scenario_title": "Scroll Depth Tracking",
            "status": status,
            "evidence": evidence,
            "details": details,
            "ui_details": ui_details,
            "recommendation": recommendation,
        }

        from core.interaction.discovery.platform_utils import prescriptive_probe_context

        prescriptive_mode, platform = prescriptive_probe_context(
            getattr(self, "discovery_mode", "off") or "off",
            self.audit_type or "launch",
        )
        if prescriptive_mode:
            from core.interaction.probes.prescriptive_probe import enrich_scroll_scenario_prescriptive

            scenario = enrich_scroll_scenario_prescriptive(
                scenario,
                scroll_events=scroll_results.get("scroll_events") or [],
                datalayer_pushes=self._audit_data_layer_pushes or [],
                platform=platform,
            )
            # Site adobeDataLayer scroll exists but Launch did not send AA → healable FAIL.
            # No Adobe site event and no AA → Not Present (INFO); never elevate via GA4.
            if audit_mode == "adobe_launch":
                expected_event = str(scenario.get("expected_event_name") or "").strip()
                event_source = str(scenario.get("expected_event_source") or "").strip()
                has_site_adobe_event = bool(expected_event) and event_source == "site_crawled"
                current_status = str(scenario.get("status") or "").upper()
                if has_site_adobe_event and aa_pev2_scroll == 0 and current_status == "INFO":
                    scenario["status"] = "FAIL"
                    scenario["details"] = (
                        f"Site pushes adobeDataLayer event '{expected_event}' on scroll, "
                        "but no Adobe Launch Analytics /b/ss/ pev2 scroll beacon was observed."
                    )
                    scenario["ui_details"] = (
                        "Scroll data-layer event is present, but Adobe Launch did not send "
                        "an Analytics scroll tracking request."
                    )
                    scenario["recommendation"] = (
                        f"Wire an Adobe Launch rule to adobeDataLayer event '{expected_event}' "
                        "and send an Analytics link beacon with scroll depth."
                    )
                elif (
                    not has_site_adobe_event
                    and aa_scroll == 0
                    and aa_pev2_scroll == 0
                    and current_status == "FAIL"
                ):
                    scenario["status"] = "INFO"
                    scenario["details"] = (
                        "Adobe Launch scroll depth tracking is Not Present for this page "
                        "(no adobeDataLayer scroll event and no Adobe Analytics scroll beacon). "
                        "GA4/GTM signals are ignored for Launch audits."
                    )
                    scenario["ui_details"] = (
                        "Adobe Launch scroll depth tracking is Not Present on this page."
                    )
                    scenario["recommendation"] = rec_info
        else:
            from core.interaction.tracking_evidence import attach_observed_tracking_evidence

            scroll_beacons = [
                {
                    "url": str(event.get("url") or ""),
                    "post_data": str(event.get("post_data") or ""),
                }
                for event in (scroll_results.get("scroll_events") or [])
                if isinstance(event, dict) and str(event.get("url") or "").strip()
                and (
                    audit_mode != "adobe_launch"
                    or str(event.get("type") or "") != "GA4"
                )
            ]
            if scroll_beacons:
                scenario = attach_observed_tracking_evidence(scenario, beacons=scroll_beacons)

        return scenario

    def _finalize_scroll_subtype_scenarios(
        self, subtype_scenarios: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        from core.interaction.probes.prescriptive_probe import (
            enrich_scroll_subtype_scenarios_prescriptive,
        )

        return enrich_scroll_subtype_scenarios_prescriptive(
            subtype_scenarios,
            page_datalayer_pushes=self._audit_data_layer_pushes or [],
            discovery_mode=getattr(self, "discovery_mode", "off") or "off",
            audit_type=self.audit_type or "launch",
        )
    
    def _generate_evidence_summary(self, detection_results: Dict[str, Any], url: str) -> Dict[str, Any]:
        """Generate evidence summary"""
        return {
            "total_pages_scanned": 1,
            "scanning_time": "30s",
            "total_issues_found": len([s for s in self._generate_scenario_results(detection_results) if s['status'] == 'FAIL']),
            "tags_detected": len(detection_results['beacon_urls']),
            "active_tags": len(detection_results['beacon_urls']),
            "failed_tags": 0,
            "coverage_rate": 100 if detection_results['adobe_analytics_beacons'] else 0,
            "last_audit": datetime.now().strftime("%b %d, %Y"),
            "data_quality": 100 if detection_results['adobe_analytics_beacons'] else 0,
            "tag_load_speed": 2.0,
            "error_rate": 0,
            "total_events_tracked": len(detection_results['beacon_urls']) * 100,
            "missing_parameters": 0,
            "analytics_tool": "Adobe Analytics",
            "tracking_id": detection_results['rsids_found'][0] if detection_results['rsids_found'] else "N/A",
            "data_layer_configured": detection_results['adobe_launch'],
            "custom_events": len(detection_results['beacon_urls']) - 1 if len(detection_results['beacon_urls']) > 1 else 0,
            "tag_manager": "Adobe Launch" if detection_results['adobe_launch'] else "Adobe DTM" if detection_results['adobe_dtm'] else "Direct Implementation"
        }
    
    def _generate_recommendations(self, detection_results: Dict[str, Any], health_score: int) -> List[str]:
        """Generate recommendations based on detection results"""
        recommendations = []
        challenge_detected = bool(detection_results.get("challenge_detected", False))
        
        if challenge_detected:
            recommendations.append(
                "Some pages likely returned anti-bot/interstitial content. Re-run with lower concurrency and verify those pages manually before treating as implementation failures."
            )

        if not detection_results['adobe_analytics_beacons'] and not challenge_detected:
            recommendations.append("Implement Adobe Analytics beacon tracking")
        
        if not detection_results['adobe_analytics_js'] and not challenge_detected:
            recommendations.append("Load Adobe Analytics JavaScript library")
        
        if not detection_results['adobe_launch'] and not detection_results['adobe_dtm'] and not challenge_detected:
            recommendations.append("Consider implementing Adobe Launch for better tag management")
        
        if detection_results['adobe_dtm']:
            recommendations.append("Migrate from Adobe DTM to Adobe Launch (DTM is deprecated)")
        
        if detection_results['multiple_server_call_analysis'] and detection_results['multiple_server_call_analysis']['has_issue']:
            recommendations.extend(detection_results['multiple_server_call_analysis']['recommendations'][:3])
        
        if not detection_results['rsids_found'] and not challenge_detected:
            recommendations.append("Add RSID to Adobe Analytics configuration")
        
        if not detection_results['pagenames_found'] and not challenge_detected:
            recommendations.append("Add PageName to Adobe Analytics configuration")
        
        if health_score < 80:
            recommendations.append("Overall Adobe Analytics implementation needs improvement")
        
        return recommendations
    
    def _generate_cta_recommendations(self, cta_results: Dict[str, Any]) -> List[str]:
        """Generate CTA-specific recommendations"""
        recommendations = []
        
        # Check if any button click tracking scenarios have failures or warnings
        if cta_results.get('cta_scenarios'):
            has_failures = any(
                scenario.get('status') in ['FAIL', 'WARN', 'ORPHAN'] 
                for scenario in cta_results['cta_scenarios']
            )
            
            if has_failures:
                recommendations.append("Implement button click tracking properly")
        
        return recommendations
    
    def _generate_technical_details(self, detection_results: Dict[str, Any]) -> Dict[str, Any]:
        """Generate technical details"""
        return {
            "audit_type": "launch",
            "aep_org_id": detection_results.get("aep_org_id"),
            "alloy_versions": detection_results.get("alloy_versions"),
            "challenge_detected": detection_results.get("challenge_detected", False),
            "challenge_reason": detection_results.get("challenge_reason"),
            "challenge_signals": detection_results.get("challenge_signals", []),
            "challenge_retry_attempted": detection_results.get("challenge_retry_attempted", False),
            "challenge_debug": detection_results.get("challenge_debug", {}),
            "adobe_analytics_detection": {
                "beacons_found": len(detection_results['beacon_urls']),
                "js_objects_detected": detection_results['js_objects'],
                "launch_container": detection_results['adobe_launch'],
                "dtm_container": detection_results['adobe_dtm']
            },
            "beacon_analysis": {
                "total_beacons": len(detection_results['beacon_urls']),
                "rsids": detection_results['rsids_found'],
                "pagenames": detection_results['pagenames_found'],
                "parsed_beacons": (detection_results.get("parsed_beacons") or [])[:20],
                "launch_libraries": detection_results.get("launch_libraries") or [],
            },
            "multiple_server_call_analysis": detection_results['multiple_server_call_analysis'],
            "recommendations": self._generate_recommendations(detection_results, 0)
        }
    
    async def _run_interaction_probes(self, url: str) -> List[Dict[str, Any]]:
        """Run P3 interaction probes (phone, WhatsApp, dropdown, location, click-to-top)."""
        try:
            from core.interaction.probes.runner import run_interaction_probes

            page = self.page
            if page and url:
                try:
                    normalize = lambda u: (u or "").replace("https://", "").replace("http://", "").rstrip("/").lower()
                    if normalize(page.url) != normalize(url):
                        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                        await page.wait_for_timeout(500)
                except Exception as exc:
                    if self.audit_logger:
                        self.audit_logger.warning(
                            "Could not restore page URL before interaction probes (%s): %s",
                            url,
                            exc,
                        )

            scope_runner = getattr(self, "interaction_scope_runner", None)
            scenarios = await run_interaction_probes(
                page,
                audit_logger=self.audit_logger,
                scope_runner=scope_runner,
                audit_type=self.audit_type,
                discovery_mode=getattr(self, "discovery_mode", "off") or "off",
                interaction_inventory=getattr(self, "_interaction_inventory", None),
                include_hover=False,
            )
            for scenario in scenarios:
                if isinstance(scenario, dict) and not scenario.get("source_url"):
                    scenario["source_url"] = url
            return self._apply_interaction_filter_keys(scenarios)
        except Exception as exc:
            self.audit_logger.warning(f"Interaction probes failed: {exc}")
            logger.warning("Interaction probes failed for %s: %s", url, exc)
            return []

    async def _run_hover_probe(self, url: str) -> List[Dict[str, Any]]:
        """Run hover probe before CTA/form stages mutate the page."""
        try:
            from core.interaction.discovery.platform_utils import prescriptive_probe_context
            from core.interaction.probes.hover_probe import run_hover_probe

            from core.audit.interaction_scope import (
                scoped_hover_subtype_keys,
                should_run_generic_hover,
            )
            from core.interaction.probes.hover_subtype_probes import run_hover_subtype_probes

            scope_runner = getattr(self, "interaction_scope_runner", None)
            prescriptive_mode, platform = prescriptive_probe_context(
                getattr(self, "discovery_mode", "off") or "off",
                self.audit_type or "launch",
            )
            inventory = getattr(self, "_interaction_inventory", None)
            scenarios: List[Dict[str, Any]] = []

            subtype_keys = scoped_hover_subtype_keys(scope_runner)
            if subtype_keys:
                scenarios.extend(
                    await run_hover_subtype_probes(
                        self.page,
                        subtype_keys=subtype_keys,
                        audit_logger=self.audit_logger,
                        prescriptive_mode=prescriptive_mode,
                        platform=platform,
                        interaction_inventory=inventory,
                    )
                )
            elif not scope_runner or not scope_runner.is_scoped:
                scenarios.extend(
                    await run_hover_subtype_probes(
                        self.page,
                        audit_logger=self.audit_logger,
                        prescriptive_mode=prescriptive_mode,
                        platform=platform,
                        interaction_inventory=inventory,
                    )
                )

            if should_run_generic_hover(scope_runner):
                scenarios.extend(
                    await run_hover_probe(
                        self.page,
                        audit_logger=self.audit_logger,
                        audit_type=self.audit_type,
                        prescriptive_mode=prescriptive_mode,
                        platform=platform,
                        interaction_inventory=inventory,
                    )
                )
            return self._apply_interaction_filter_keys(scenarios)
        except Exception as exc:
            self.audit_logger.warning(f"Hover probe failed: {exc}")
            logger.warning("Hover probe failed for %s: %s", url, exc)
            return []

    async def _run_internal_search_probe(self, url: str) -> List[Dict[str, Any]]:
        """Run internal site search probe for GTM and Launch audits."""
        try:
            from core.interaction.discovery.platform_utils import prescriptive_probe_context
            from core.interaction.probes.internal_search_probe import run_internal_search_probe

            scope_runner = getattr(self, "interaction_scope_runner", None)
            ga4_before = len(self.ga4_hits) if self.audit_type == "gtm" else 0
            prescriptive_mode, platform = prescriptive_probe_context(
                getattr(self, "discovery_mode", "off") or "off",
                self.audit_type or "launch",
            )
            scenarios = await run_internal_search_probe(
                self.page,
                audit_logger=self.audit_logger,
                audit_type=self.audit_type or "launch",
                ga4_hits=self.ga4_hits if self.audit_type == "gtm" else None,
                ga4_hits_before=ga4_before,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                interaction_inventory=getattr(self, "_interaction_inventory", None),
            )
            return self._apply_interaction_filter_keys(scenarios)
        except Exception as exc:
            self.audit_logger.warning(f"Internal search probe failed: {exc}")
            logger.warning("Internal search probe failed for %s: %s", url, exc)
            return []

    async def _run_cta_tracking_analysis(self, url: str) -> Optional[Dict[str, Any]]:
        """Run CTA tracking analysis using the CTA tracking engine"""
        try:
            self.audit_logger.info("Starting CTA tracking analysis...")
            
            # Import CTA tracking engine
            from core.interaction.discovery.platform_utils import prescriptive_probe_context
            from core.interaction.cta_engine import run_cta_tracking_analysis
            
            # Run CTA tracking analysis
            normalize = lambda u: (u or "").replace("https://", "").replace("http://", "").rstrip("/")
            include_nav_ctas = normalize(url) == normalize(self.base_url or url)
            prescriptive_mode, platform = prescriptive_probe_context(
                getattr(self, "discovery_mode", "off") or "off",
                self.audit_type or "launch",
            )
            from core.audit.interaction_scope import scoped_cta_filter_keys

            scope_runner = getattr(self, "interaction_scope_runner", None)
            cta_results = await run_cta_tracking_analysis(
                url,
                self.audit_logger,
                self.audit_session_id,
                include_nav_ctas=include_nav_ctas,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                shared_page=self.page,
                interaction_inventory=getattr(self, "_interaction_inventory", None),
                cta_filter_keys=scoped_cta_filter_keys(scope_runner),
            )
            
            self.audit_logger.info(f"CTA tracking analysis completed: {cta_results['successful_interactions']} successful interactions")
            
            return cta_results
            
        except Exception as e:
            self.audit_logger.error(f"CTA tracking analysis failed: {str(e)}")
            logger.error(f"CTA tracking analysis failed: {str(e)}")
            return None
    
    async def _run_form_tracking_analysis(self, url: str) -> Optional[Dict[str, Any]]:
        """Run form tracking analysis using the form tracking engine"""
        try:
            self.audit_logger.info("Starting form tracking analysis...")
            
            # Import form tracking engine
            from core.interaction.form_engine import run_form_tracking_analysis
            
            # Ensure URL has protocol
            if not url.startswith(('http://', 'https://')):
                url = f"https://{url}"
            
            # Navigate page to URL if not already there
            current_url = self.page.url
            # Normalize URLs for comparison
            normalized_current = current_url.replace('https://', '').replace('http://', '').rstrip('/')
            normalized_target = url.replace('https://', '').replace('http://', '').rstrip('/')
            
            if normalized_current != normalized_target and not normalized_current.startswith(normalized_target):
                self.audit_logger.info(f"Navigating to URL: {url}")
                await self.page.goto(url, wait_until="load", timeout=30000)  # Reduced from 60s → 30s
                # Wait for page to be fully loaded
                try:
                    await self.page.wait_for_load_state("networkidle", timeout=6000)  # Reduced from 10s → 6s
                except Exception as e:
                    # Network may not settle within timeout, continue anyway
                    logger.debug(f"Network did not settle within timeout: {e}")
                    pass
                await asyncio.sleep(1)  # Reduced from 2s → 1s
            else:
                self.audit_logger.info(f"Page already at target URL: {current_url}")
                # Small delay to ensure page is fully settled
                await asyncio.sleep(1)
            
            # Run form tracking analysis using existing page
            from core.interaction.discovery.platform_utils import prescriptive_probe_context

            prescriptive_mode, platform = prescriptive_probe_context(
                getattr(self, "discovery_mode", "off") or "off",
                self.audit_type or "launch",
            )
            form_results = await run_form_tracking_analysis(
                url,
                self.page,
                self.audit_logger,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
            )
            
            self.audit_logger.info(f"Form tracking analysis completed: {form_results['passed_scenarios']}/{form_results['total_scenarios']} scenarios passed")
            
            return form_results
            
        except Exception as e:
            self.audit_logger.error(f"Form tracking analysis failed: {str(e)}")
            logger.error(f"Form tracking analysis failed: {str(e)}")
            return None

    async def _run_scroll_depth_analysis(self, url: str) -> Optional[Dict[str, Any]]:
        """Run scroll depth analysis using the scroll depth analyzer on the existing page"""
        from core.interaction.scroll_engine import run_scroll_depth_analysis
        from core.interaction.scroll_probes.scroll_subtype_probes import (
            run_scroll_subtype_audits,
            scroll_subtype_keys_for_scope,
        )

        self.audit_logger.info("Starting scroll depth analysis...")

        try:
            # Ensure URL has protocol
            if not url.startswith(('http://', 'https://')):
                url = f"https://{url}"

            # GTM: always reload target URL before scroll capture; same tab after CTA/form can block one-shot scroll tags.
            # Others: only navigate when the Playwright page URL does not match the audit target.
            try:
                current_url = self.page.url
            except Exception:
                current_url = ''
            normalized_current = current_url.replace('https://', '').replace('http://', '').rstrip('/')
            normalized_target = url.replace('https://', '').replace('http://', '').rstrip('/')
            force_fresh_scroll_navigation = self.audit_type == "gtm"
            if force_fresh_scroll_navigation or (
                normalized_current != normalized_target
                and not normalized_current.startswith(normalized_target)
            ):
                nav_reason = "fresh_session" if force_fresh_scroll_navigation else "url_mismatch"
                self.audit_logger.info(
                    f"Navigating to URL for scroll analysis: {url} (reason={nav_reason})"
                )
                await self.page.goto(url, wait_until="load", timeout=30000)  # Reduced from 60s → 30s
                try:
                    await self.page.wait_for_load_state("networkidle", timeout=6000)  # Reduced from 10s → 6s
                except Exception:
                    pass
                await asyncio.sleep(1)  # Reduced from 2s → 1s

            # Scroll depth analyzer is shared between Adobe and GTM audits; pass mode so
            # GTM audits validate GA4 milestones instead of requiring Adobe beacons.
            mode = (
                "gtm"
                if self.audit_type == "gtm"
                else "aep_websdk"
                if self.audit_type == "aep_websdk"
                else "adobe_launch"
            )
            self._scroll_subtype_scenario_results = []
            scope_runner = getattr(self, "interaction_scope_runner", None)
            scope_keys = (
                set(scope_runner.interaction_scope or [])
                if scope_runner and scope_runner.is_scoped
                else None
            )
            run_vertical = (
                scope_keys is None or "scroll" in scope_keys
            )
            results = None
            if run_vertical:
                try:
                    await self._merge_data_layer_pushes_from_page()
                    results = await run_scroll_depth_analysis(
                        self.page, url, self.audit_logger, audit_mode=mode
                    )
                    if results is not None:
                        from core.interaction.scroll_engine import merge_scroll_datalayer_milestones

                        results = merge_scroll_datalayer_milestones(
                            results, self._audit_data_layer_pushes or []
                        )
                except Exception as vertical_exc:
                    self.audit_logger.error(
                        f"Vertical scroll depth analysis failed: {vertical_exc}"
                    )
                    logger.error(f"Vertical scroll depth analysis failed: {vertical_exc}")

            subtype_keys = scroll_subtype_keys_for_scope(scope_keys)
            if scope_keys is not None:
                subtype_keys = {k for k in subtype_keys if k in scope_keys}
            if subtype_keys:
                try:
                    self._scroll_subtype_scenario_results = await run_scroll_subtype_audits(
                        self.page,
                        url=url,
                        audit_logger=self.audit_logger,
                        subtype_keys=subtype_keys,
                        audit_mode=mode,
                    )
                except Exception as subtype_exc:
                    self.audit_logger.error(
                        f"Scroll subtype analysis failed: {subtype_exc}"
                    )
                    logger.error(f"Scroll subtype analysis failed: {subtype_exc}")

            if results is not None:
                self.audit_logger.info(
                    f"Scroll depth analysis completed: result={results.get('result')} events={results.get('scroll_events_count', 0)}"
                )
            elif self._scroll_subtype_scenario_results:
                self.audit_logger.info(
                    "Scroll depth analysis: vertical scroll skipped or failed; "
                    f"{len(self._scroll_subtype_scenario_results)} subtype probe(s) completed"
                )
            return results
        except Exception as e:
            self.audit_logger.error(f"Scroll depth analysis failed: {str(e)}")
            logger.error(f"Scroll depth analysis failed: {str(e)}")
            return None

    async def _reconcile_late_detection_signals(self, detection_results: Dict[str, Any]) -> Dict[str, Any]:
        """Merge late runtime signals (post-detection) into detection results."""
        if not isinstance(detection_results, dict):
            return detection_results
        if not self.page:
            return detection_results

        ss_beacons = list(detection_results.get("ss_beacon_urls") or [])
        launch_scripts = list(detection_results.get("launch_scripts") or [])
        rsids_found = set(detection_results.get("rsids_found") or [])
        pagenames_found = list(detection_results.get("pagenames_found") or [])
        js_objects = detection_results.get("js_objects") or {}

        # Merge beacons captured after the initial detection snapshot (interaction probes, etc.).
        for req_url in self._live_ss_beacon_urls or []:
            if req_url not in ss_beacons:
                ss_beacons.append(req_url)
        rsids_found.update(self._live_rsids or [])
        pagenames_found.extend(self._live_pagenames or [])

        try:
            late_runtime = await self.page.evaluate("""
                () => {
                    const resources = performance.getEntriesByType('resource')
                        .map((r) => (r && r.name) ? String(r.name) : '')
                        .filter(Boolean);
                    const scripts = Array.from(document.querySelectorAll('script[src]'))
                        .map((s) => s.getAttribute('src') || '')
                        .filter(Boolean);
                    return {
                        resources,
                        scripts,
                        hasS: typeof window.s !== 'undefined',
                        hasSatellite: typeof window._satellite !== 'undefined',
                        hasAppMeasurement: typeof window.AppMeasurement !== 'undefined'
                    };
                }
            """)
        except Exception as reconcile_error:
            logger.debug("Late signal reconciliation skipped: %s", reconcile_error)
            late_runtime = {
                "resources": [],
                "scripts": [],
                "hasS": bool(js_objects.get("hasS")),
                "hasSatellite": bool(js_objects.get("hasSatellite")),
                "hasAppMeasurement": bool(js_objects.get("hasAppMeasurement")),
            }

        candidate_urls = []
        candidate_urls.extend(late_runtime.get("resources") or [])
        candidate_urls.extend(late_runtime.get("scripts") or [])

        for req_url in candidate_urls:
            if not isinstance(req_url, str):
                continue
            if "/b/ss/" in req_url and req_url not in ss_beacons:
                ss_beacons.append(req_url)
                try:
                    match = re.search(r'/b/ss/([^/]+)/', req_url)
                    if match:
                        rsid = match.group(1)
                        rsid_list = [r.strip() for r in rsid.split(',')]
                        rsids_found.update(rsid_list)
                except Exception:
                    pass
            if is_launch_script_url(req_url) and req_url not in launch_scripts:
                launch_scripts.append(req_url)

        for req_url in ss_beacons:
            rsids_found.update(_extract_rsids_from_ss_beacon_url(req_url))
            pagenames_found.extend(_extract_pagenames_from_ss_beacon_url(req_url))

        from core.audit.beacon_store import merge_parsed_beacons_for_urls

        parsed_beacons = merge_parsed_beacons_for_urls(
            list(self._live_parsed_ss_beacons or []),
            ss_beacons,
            post_data_by_url=dict(self._live_ss_post_data_by_url or {}),
        )

        from core.platform.launch.library_registry import build_launch_libraries_from_urls

        dtm_urls = list(detection_results.get("dtm_scripts") or [])
        launch_libraries = build_launch_libraries_from_urls(launch_scripts + dtm_urls)

        detection_results["ss_beacon_urls"] = ss_beacons
        detection_results["parsed_beacons"] = parsed_beacons
        detection_results["launch_libraries"] = launch_libraries
        detection_results["beacon_urls"] = ss_beacons + (detection_results.get("websdk_urls") or [])
        detection_results["launch_scripts"] = launch_scripts
        detection_results["rsids_found"] = list(rsids_found)
        detection_results["pagenames_found"] = pagenames_found
        detection_results["adobe_analytics_beacons"] = bool(ss_beacons) or bool(detection_results.get("websdk_urls"))
        if self._live_ss_call_timestamps and self._page_load_start:
            detection_results["multiple_server_call_analysis"] = self._analyze_multiple_server_calls(
                self._live_ss_call_timestamps,
                self._page_load_start,
            )
        detection_results["adobe_launch"] = bool(launch_scripts) or bool(late_runtime.get("hasSatellite")) or bool(js_objects.get("hasSatellite"))
        detection_results["adobe_analytics_js"] = (
            bool(late_runtime.get("hasS"))
            or bool(late_runtime.get("hasAppMeasurement"))
            or bool(js_objects.get("hasS"))
            or bool(js_objects.get("hasAppMeasurement"))
        )
        detection_results["total_requests"] = max(int(detection_results.get("total_requests") or 0), len(late_runtime.get("resources") or []))

        self.audit_logger.info(
            f"Late signal reconciliation: "
            f"beacons={len(detection_results.get('ss_beacon_urls') or [])} "
            f"launch_scripts={len(detection_results.get('launch_scripts') or [])} "
            f"rsids={len(detection_results.get('rsids_found') or [])}"
        )
        return detection_results
    
    async def _run_404_tracking_analysis(self, base_url: str) -> Optional[Dict[str, Any]]:
        """Run 404 tracking analysis using the 404 tracking engine"""
        try:
            self.audit_logger.info("Starting 404 error page tagging analysis...")
            
            # Import 404 tracking engine
            from core.interaction.page404_engine import run_404_tracking_analysis
            
            # Ensure URL has protocol
            if not base_url.startswith(('http://', 'https://')):
                base_url = f"https://{base_url}"
            
            # Run 404 tracking analysis (this creates its own browser instance)
            # Note: The 404 tracking engine uses its own browser, so we don't pass self.page
            page404_mode = "gtm" if self.audit_type == "gtm" else "adobe"
            result = await run_404_tracking_analysis(
                base_url, self.audit_logger, audit_mode=page404_mode
            )
            
            if result:
                self.audit_logger.info(f"404 tracking analysis completed: {result.get('status', 'UNKNOWN')}")
            else:
                self.audit_logger.warning("404 tracking analysis returned no result")
            
            return result
            
        except Exception as e:
            self.audit_logger.error(f"404 tracking analysis failed: {str(e)}")
            logger.error(f"404 tracking analysis failed: {str(e)}")
            return None

    async def _cleanup(self):
        """Cleanup browser resources with event loop check."""
        await self._cleanup_browser()
        if not self.owns_browser:
            return
        try:
            if self.playwright:
                await self.playwright.stop()
                self.playwright = None
        except Exception as e:
            logger.error(f"Error stopping Playwright during cleanup: {e}")
    
    def _is_audit_cancelled(self, audit_session_id: str) -> bool:
        """Check if the audit has been cancelled"""
        try:
            from core.audit.orchestrator import ComprehensiveAuditService
            return ComprehensiveAuditService.is_audit_cancelled(audit_session_id)
        except Exception:
            # In lightweight/local contexts, optional backend deps (DB models, etc.) may be unavailable.
            # Cancellation is a best-effort safety check; default to "not cancelled".
            return False
    
    def _create_cancelled_result(self, url: str) -> Dict[str, Any]:
        """Create a cancelled audit result"""
        return {
            "audit_session_id": None,
            "url": url,
            "overall_status": "CANCELLED",
            "health_score": 0,
            "total_scenarios": 0,
            "passed_scenarios": 0,
            "failed_scenarios": 0,
            "warning_scenarios": 0,
            "scenario_results": [],
            "evidence_summary": {},
            "technical_details": {},
            "recommendations": ["Audit was cancelled by user"],
            "cancelled": True
        }
    
    async def _cleanup_browser(self):
        """Clean up browser resources."""
        if not _has_running_event_loop():
            logger.warning("No running event loop - skipping async browser cleanup")
            return

        try:
            if self.page:
                await self.page.close()
                self.page = None
        except Exception as e:
            logger.error(f"Error closing audit page during cleanup: {e}")

        try:
            if self.context:
                await self.context.close()
                self.context = None
        except Exception as e:
            logger.error(f"Error closing audit context during cleanup: {e}")

        if not self.owns_browser:
            lease = getattr(self, "_browser_lease", None)
            if lease is not None:
                try:
                    from core.browser.pool import audit_browser_pool

                    await audit_browser_pool.checkin(lease)
                except Exception as e:
                    logger.error(f"Error returning audit browser lease to pool: {e}")
                self._browser_lease = None
                self.browser = None
                self.playwright = None
            return

        try:
            if self.browser:
                await self.browser.close()
                self.browser = None
        except Exception as e:
            logger.error(f"Error closing audit browser during cleanup: {e}")


class LaunchAuditEngine(AdvancedAnalyticsAuditEngine):
    """Adobe Launch / Analytics presence audit (``audit_type`` fixed to ``launch``)."""

    def __init__(
        self,
        db: Optional[Session] = None,
        shared_browser=None,
        shared_context=None,
        audit_type: str = "launch",
    ):
        del audit_type
        super().__init__(db, shared_browser, shared_context, audit_type="launch")
