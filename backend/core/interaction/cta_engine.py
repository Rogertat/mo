import asyncio
import hashlib
import json
import os
from playwright.async_api import async_playwright
import re
import random
from urllib.parse import urlparse, parse_qs, unquote
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any, Tuple
import time
import logging
from types import SimpleNamespace
from core.platform.launch.analytics_beacon import (
    check_link_tracking_in_payload,
    classify_ss_beacon,
)
from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url
from core.browser.web_proxy_settings import get_web_proxy_enabled, get_web_proxy_entries_raw
from core.interaction.probes.probe_config import WHATSAPP_HOSTS, WHATSAPP_SCHEMES
from core.interaction.probes.link_utils import resolve_link_kind
from env_defaults import env_audit_attempt_max_secs, env_audit_cta_adaptive_wait_enabled
from core.constants.discovery import SITE_CTA_BUTTON_SELECTOR, SITE_CTA_LINK_SELECTOR


LABEL_BUTTON_CLICK = "Button Click"
SCHEME_HTTPS = "https://"
SCHEME_HTTP = "http://"
LABEL_BUTTON_CLICK_TRACKING = "Button Click Tracking"
LABEL_IMPLEMENT_BUTTON_CLICK_TRACKING_PROPERLY = "Implement button click tracking properly"
CTA_2 = "<cta>"

logger = logging.getLogger(__name__)
LAUNCH_CTA_POST_CLICK_MAX_SECS = 3.0
CTA_ATTEMPT_MAX_SECS = env_audit_attempt_max_secs()


def _cta_adaptive_wait_enabled() -> bool:
    return env_audit_cta_adaptive_wait_enabled()


async def _wait_for_cta_tracking(predicate, *, max_seconds: float, step_seconds: float = 0.1):
    """Compatibility wait helper kept for timing-contract tests."""
    deadline = time.monotonic() + max(0.0, float(max_seconds))
    if not _cta_adaptive_wait_enabled():
        while time.monotonic() < deadline:
            await asyncio.sleep(max(0.01, float(step_seconds)))
        return SimpleNamespace(satisfied=False, reason="fixed_wait")

    while time.monotonic() < deadline:
        if predicate():
            return SimpleNamespace(satisfied=True, reason="predicate_satisfied")
        await asyncio.sleep(max(0.01, float(step_seconds)))
    return SimpleNamespace(satisfied=False, reason="timeout")


CTA_LOCATOR_SELECTOR = (
    "button, input[type='button'], input[type='submit'], [role='button'], "
    "a.button, a.btn, a[class*='btn'], a[class*='button'], a[class*='cta'], "
    f"{SITE_CTA_BUTTON_SELECTOR}, {SITE_CTA_LINK_SELECTOR}, "
    "a[role='link'], a[href], [onclick], [data-action], [data-click], "
    "[data-track-click], [data-track], [data-adobe-id], [data-analytics-id], "
    "[data-tracking], [data-analytics]"
)

# ============================================================================
# CONFIGURATION
# ============================================================================
NUM_WORKERS = 2  # Number of parallel browser instances
MAX_ITERATIONS = 4  # Total iterations to distribute across workers
QUEUE_JOIN_TIMEOUT_SECONDS = 900

# Fix 2: bound how many CTAs the AEP path clicks. The AEP CTA loop (run_cta_tracking_analysis_with_page)
# previously iterated EVERY discovered CTA with no cap and no stage timeout, so on a large site it could
# run for minutes or stall the audit — unlike the Launch path, which is bounded. Main-content CTAs are
# ordered first, so the cap keeps the important ones. Configurable via AUDIT_MAX_AEP_CTA_CLICKS (0 = no
# cap). The stage is ALSO time-bounded in the audit preset (CTA_ANALYSIS_TIMEOUT_SECONDS).
DEFAULT_MAX_AEP_CTA_CLICKS = 100


def _env_max_aep_cta_clicks() -> int:
    try:
        return int(os.getenv("AUDIT_MAX_AEP_CTA_CLICKS", str(DEFAULT_MAX_AEP_CTA_CLICKS)))
    except (TypeError, ValueError):
        return DEFAULT_MAX_AEP_CTA_CLICKS


def _apply_cta_cap(buttons: List[Any], cap: int, audit_logger=None) -> List[Any]:
    """Return at most ``cap`` CTAs, preserving the main-content-first ordering. ``cap`` <= 0
    disables the cap. Logs when it trims (no silent truncation)."""
    if cap and cap > 0 and len(buttons) > cap:
        if audit_logger:
            audit_logger.info(
                "AEP CTA: capping to %s of %s discovered CTAs (AUDIT_MAX_AEP_CTA_CLICKS)",
                cap, len(buttons),
            )
        return buttons[:cap]
    return buttons


def specialized_exit_link_filter_key(href: str) -> str:
    """tel:/WhatsApp hrefs are owned by phone/whatsapp probes — not CTA text_link rows."""
    kind = resolve_link_kind(
        str(href or ""),
        whatsapp_hosts=tuple(WHATSAPP_HOSTS),
        whatsapp_schemes=tuple(WHATSAPP_SCHEMES),
    )
    if kind == "tel":
        return "click_phone"
    if kind == "whatsapp":
        return "click_whatsapp"
    return ""


async def _locator_href(el) -> str:
    try:
        href = await el.get_attribute("href")
        if href:
            return str(href)
    except Exception:
        pass
    try:
        href = await el.evaluate(
            """(node) => {
              const a = node && (node.closest ? node.closest('a[href]') : null);
              return (a && a.getAttribute('href')) || '';
            }"""
        )
        return str(href or "")
    except Exception:
        return ""


# The click-family subtype keys the CTA engine can attribute a row to. Matches the CTA-family
# set in interaction_probes.inventory_utils (_CTA_FILTER_KEYS) plus popup, which discovery
# classifies via interaction_kind.
_AEP_CTA_SUBTYPE_KEYS = frozenset(
    {"cta", "button_click", "text_link", "logo_home", "card_click", "hero_banner", "popup"}
)

# Deterministic click priority (lower index = higher priority). Used for round-robin planning
# and for ordering scoped "click all matched" runs.
CTA_SUBTYPE_PRIORITY: Tuple[str, ...] = (
    "logo_home",
    "button_click",
    "card_click",
    "hero_banner",
    "popup",
    "text_link",
    "cta",
)

# Safety cap when a scoped audit clicks every matched CTA candidate (accuracy mode).
DEFAULT_MAX_SCOPED_CTA_CLICKS = 200


def _env_max_scoped_cta_clicks() -> int:
    try:
        return int(
            os.getenv("AUDIT_MAX_SCOPED_CTA_CLICKS", str(DEFAULT_MAX_SCOPED_CTA_CLICKS))
        )
    except (TypeError, ValueError):
        return DEFAULT_MAX_SCOPED_CTA_CLICKS


def _entry_interaction_filter_key(entry: Any) -> str:
    _, inv_item = _unpack_cta_button_entry(entry)
    if isinstance(inv_item, dict):
        key = str(inv_item.get("interaction_filter_key") or "").strip().lower()
        if key:
            return key
    return "cta"


def _entry_stable_sort_key(entry: Any, index: int) -> Tuple[Any, ...]:
    """Stable, DOM-independent ordering so the same control is picked every run."""
    _, inv_item = _unpack_cta_button_entry(entry)
    label = ""
    href = ""
    selector = ""
    discovery_id = ""
    if isinstance(inv_item, dict):
        element = inv_item.get("element") if isinstance(inv_item.get("element"), dict) else {}
        meta = (
            inv_item.get("element_metadata")
            if isinstance(inv_item.get("element_metadata"), dict)
            else {}
        )
        label = str(
            element.get("text")
            or meta.get("control_label")
            or meta.get("action_label")
            or ""
        ).strip().lower()
        href = str(element.get("href") or "").strip().lower()
        selector = str(element.get("selector") or "").strip().lower()
        discovery_id = str(inv_item.get("discovery_id") or "").strip().lower()
    return (label, href, selector, discovery_id, index)


def _subtype_priority_rank(key: str) -> int:
    key_l = str(key or "").strip().lower() or "cta"
    try:
        return CTA_SUBTYPE_PRIORITY.index(key_l)
    except ValueError:
        return len(CTA_SUBTYPE_PRIORITY) + 1


def plan_cta_clicks(
    entries: List[Any],
    *,
    cta_filter_keys: Optional[List[str]] = None,
    max_iterations: int = MAX_ITERATIONS,
    max_scoped_clicks: Optional[int] = None,
) -> List[Any]:
    """
    Build a deterministic CTA click plan.

    - Scoped (``cta_filter_keys`` set): click **all** matched in-scope candidates
      (accuracy mode), capped by ``AUDIT_MAX_SCOPED_CTA_CLICKS``.
    - Unscoped: round-robin across subtypes in ``CTA_SUBTYPE_PRIORITY`` until
      ``max_iterations`` (default 4), stable-sorted within each subtype.
    """
    if not entries:
        return []

    scoped: Optional[set[str]] = None
    if cta_filter_keys is not None:
        scoped = {
            str(k).strip().lower()
            for k in cta_filter_keys
            if str(k).strip()
        }
        # Empty list still means "scoped but nothing allowed" — plan nothing.
        if cta_filter_keys is not None and not scoped:
            return []

    groups: Dict[str, List[Tuple[int, Any]]] = {}
    for index, entry in enumerate(entries):
        key = _entry_interaction_filter_key(entry)
        if scoped is not None and key not in scoped:
            continue
        groups.setdefault(key, []).append((index, entry))

    if not groups:
        return []

    for key, pairs in groups.items():
        pairs.sort(key=lambda pair: _entry_stable_sort_key(pair[1], pair[0]))

    ordered_keys = sorted(groups.keys(), key=_subtype_priority_rank)

    if scoped is not None:
        cap = (
            max_scoped_clicks
            if max_scoped_clicks is not None
            else _env_max_scoped_cta_clicks()
        )
        planned: List[Any] = []
        for key in ordered_keys:
            for _, entry in groups[key]:
                planned.append(entry)
                if cap > 0 and len(planned) >= cap:
                    return planned
        return planned

    # Unscoped: fair round-robin until max_iterations.
    queues: Dict[str, List[Any]] = {
        key: [entry for _, entry in groups[key]] for key in ordered_keys
    }
    planned = []
    limit = max(0, int(max_iterations or 0))
    while len(planned) < limit:
        progressed = False
        for key in ordered_keys:
            if len(planned) >= limit:
                break
            queue = queues.get(key) or []
            if not queue:
                continue
            planned.append(queue.pop(0))
            progressed = True
        if not progressed:
            break
    return planned


def _tag_based_click_key(tag: str, role: str) -> str:
    """Generic click key from the element's tag/role (the registry's default click family)."""
    tag_low = str(tag or "").strip().lower()
    role_low = str(role or "").strip().lower()
    if tag_low in ("button", "input") or role_low == "button":
        return "button_click"
    if tag_low == "a":
        return "text_link"
    return ""


def _aep_cta_subtype_key(
    inventory_item: Optional[Dict[str, Any]],
    label: str = "",
    section: str = "",
    *,
    tag: str = "",
    role: str = "",
    scoped_keys: Optional[List[str]] = None,
    card_shaped: bool = False,
) -> str:
    """interaction_filter_key for one AEP CTA row.

    Resolution ladder: the discovery inventory's classified key (button_click / text_link /
    logo_home / card_click / hero_banner / popup / cta) -> the inventory interaction_kind -> the
    registry resolver over the discovery signals (placement_id / link_kind / nav_role, so a
    hero-placement link keys hero_banner and a header logo keys logo_home) -> a label keyword
    fallback -> the element's tag (button/input -> button_click, a -> text_link) -> "cta".

    When the audit is SCOPED (``scoped_keys``), a resolved key outside the scope is remapped to an
    in-scope click-family equivalent when the element plausibly matches (tag-derived key, else the
    umbrella "cta") — so a button_click-scoped audit that clicked 10 buttons reports 10 button_click
    rows instead of dropping everything as out-of-scope. Previously every AEP CTA row was hardcoded
    "cta", which made every subtype-scoped AEP audit come back empty (Obs O3, 2026-07-01)."""
    item = inventory_item if isinstance(inventory_item, dict) else {}
    resolved = ""

    key = str(item.get("interaction_filter_key") or "").strip().lower()
    if key in _AEP_CTA_SUBTYPE_KEYS:
        resolved = key

    meta = item.get("element_metadata") or {}
    if not resolved:
        kind = str(meta.get("interaction_kind") or "").strip().lower()
        if kind in _AEP_CTA_SUBTYPE_KEYS:
            resolved = kind

    if not resolved:
        # Same mapping tables the taxonomy merge uses, fed with the discovery signals.
        try:
            element = item.get("element") or {}
            merged = {}
            for signal in ("link_kind", "placement_id", "nav_role"):
                value = meta.get(signal) or element.get(signal)
                if value:
                    merged[signal] = value
            if merged:
                from core.audit.interaction_filter_service import get_audit_interaction_filters

                via_resolver = get_audit_interaction_filters(None).resolve_filter_key("", merged)
                if via_resolver in _AEP_CTA_SUBTYPE_KEYS:
                    resolved = via_resolver
        except Exception:
            resolved = resolved or ""

    if not resolved:
        haystack = f"{label} {section}".lower()
        if "hero" in haystack or "banner" in haystack:
            resolved = "hero_banner"
        elif "logo" in haystack:
            resolved = "logo_home"
        elif "popup" in haystack or "modal" in haystack:
            resolved = "popup"

    element_tag = tag or str((item.get("element") or {}).get("tag") or "")
    if not resolved and card_shaped:
        # DOM card rung (fix plan F6): before this, card_click was reachable ONLY through
        # discovery classification — a card_click-scoped audit on a page whose cards carry no
        # discovery signals reported 'not found on page' despite real cards being present.
        # card_shaped mirrors the classifier's own rules (card/tile class tokens on the element
        # or a close ancestor, or an <article> container).
        resolved = "card_click"
    if not resolved:
        resolved = _tag_based_click_key(element_tag, role) or "cta"

    # Never remap dropdown openers into button_click CTAs.
    kind = str((item.get("element_metadata") or {}).get("interaction_kind") or "").strip().lower()
    meta = item.get("element_metadata") or {}
    element = item.get("element") or {}
    cls = str(element.get("class") or meta.get("class") or "").lower()
    aria_haspopup = str(meta.get("aria_haspopup") or element.get("aria_haspopup") or "").lower()
    placement = str(meta.get("placement_id") or element.get("placement_id") or "").lower()
    parent = str(meta.get("parent_container") or element.get("parent_container") or "").lower()
    if (
        resolved in {"hover_dropdown", "dropdown"}
        or kind in {"hover_dropdown", "dropdown"}
        or aria_haspopup in {"true", "menu", "listbox"}
        or "nav-dropdown-toggle" in cls
        or "dropdown-toggle" in cls
        or "menu-toggle" in cls
    ):
        return "hover_dropdown"

    # Footer / nav destination anchors stay text_link even if a stale key said button_click.
    if element_tag == "a" and (
        placement == "footer"
        or parent == "footer"
        or "footer" in cls
        or str(meta.get("link_kind") or "").lower() == "text_link"
    ):
        if resolved in {"button_click", "cta", ""}:
            resolved = "text_link"

    if scoped_keys:
        scoped = {str(k).strip().lower() for k in scoped_keys if str(k).strip()}
        if resolved not in scoped:
            if resolved in {"hover_dropdown", "dropdown"}:
                return resolved
            tag_key = _tag_based_click_key(element_tag, role)
            if card_shaped and "card_click" in scoped:
                resolved = "card_click"
            elif tag_key and tag_key in scoped:
                resolved = tag_key
            elif "cta" in scoped and resolved in ("button_click", "text_link", "cta"):
                resolved = "cta"
    return resolved

# ============================================================================
# DATA STRUCTURES
# ============================================================================
@dataclass
class WorkerResult:
    """Result from a single worker"""
    worker_id: int
    iteration: int
    success: bool
    button_info: str
    tracking_calls: int
    has_link_tracking: bool
    link_type: Optional[str]
    error: Optional[str]
    navigation_occurred: bool
    popup_detected: bool
    timeout_occurred: bool
    link_beacons: List[Dict[str, str]] = field(default_factory=list)
    inventory_item: Optional[Dict[str, Any]] = None
    datalayer_pushes: List[Dict[str, Any]] = field(default_factory=list)
    datalayer_candidates: List[Dict[str, Any]] = field(default_factory=list)
    capture_window: Dict[str, Any] = field(default_factory=dict)
    selector_info: Dict[str, Any] = field(default_factory=dict)
    miss_reason_code: Optional[str] = None
    miss_reason: Optional[str] = None


async def _snapshot_heal_proof_pushes(page) -> List[Dict[str, Any]]:
    """Read captured adobeDataLayer/dataLayer pushes from the audit hook."""
    try:
        pushes = await page.evaluate(
            "() => Array.isArray(window.__healProofPushes) "
            "? window.__healProofPushes.map((p) => p) : []"
        )
        if isinstance(pushes, list):
            return [dict(item) for item in pushes if isinstance(item, dict)]
    except Exception:
        pass
    return []


async def _snapshot_heal_proof_capture_state(page) -> Dict[str, Any]:
    """Read namespace-aware capture entries and sequence for one interaction boundary."""
    try:
        state = await page.evaluate(
            """() => {
              if (typeof window.__healProofResyncLayers === "function") {
                window.__healProofResyncLayers();
              }
              return {
                sequence: Number(window.__healProofCaptureSequence || 0),
                monotonic_ms:
                  window.performance && typeof window.performance.now === "function"
                    ? window.performance.now()
                    : 0,
                entries: Array.isArray(window.__healProofCaptureEntries)
                  ? window.__healProofCaptureEntries.map((entry) => entry)
                  : [],
              };
            }"""
        )
        return dict(state) if isinstance(state, dict) else {}
    except Exception:
        return {}


def _capture_entry_delta(before: Dict[str, Any], after: Dict[str, Any]) -> List[Dict[str, Any]]:
    start = int(before.get("sequence") or 0)
    end = int(after.get("sequence") or 0)
    entries = after.get("entries") if isinstance(after.get("entries"), list) else []
    return [
        dict(entry)
        for entry in entries
        if isinstance(entry, dict)
        and start <= int(entry.get("index", -1)) < end
        and entry.get("capture_kind") != "existing"
        and isinstance(entry.get("payload"), dict)
    ]


def _datalayer_push_delta(
    before: List[Dict[str, Any]],
    after: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if not after:
        return []
    start = len(before or [])
    if start <= 0:
        return list(after)
    return list(after[start:])


def _unpack_cta_button_entry(entry) -> Tuple[Any, Optional[Dict[str, Any]]]:
    if isinstance(entry, tuple) and len(entry) >= 2:
        return entry[0], entry[1]
    return entry, None


def _pack_cta_button_entry(locator, inventory_item: Optional[Dict[str, Any]] = None):
    if inventory_item is not None:
        return (locator, inventory_item)
    return locator


async def _filter_cta_button_entries(entries, filter_fn, page=None):
    filtered = []
    for entry in entries:
        button, inventory_item = _unpack_cta_button_entry(entry)
        if page is not None:
            result = await filter_fn([button], page)
        else:
            result = await filter_fn([button])
        if result:
            filtered.append(_pack_cta_button_entry(button, inventory_item))
    return filtered


async def _cta_element_fingerprint(locator) -> str:
    try:
        from core.interaction.element_selector import build_element_selector

        # Prefer the durable unique CSS address so identical siblings in the same
        # container do not collapse during DOM/inventory merge.
        info = await build_element_selector(locator)
        selector = str((info or {}).get("selector") or "").strip()
        if selector:
            return f"sel|{selector}"

        fp = await locator.evaluate(
            """
            (el) => {
              const tag = (el.tagName || '').toLowerCase();
              const href = String(el.href || el.getAttribute('href') || '');
              const id = el.id || '';
              const cls = String(el.className || '').slice(0, 80);
              const text = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 60);
              let nth = 1;
              let sib = el;
              while ((sib = sib.previousElementSibling)) {
                if (sib.tagName === el.tagName) nth += 1;
              }
              const parent = el.parentElement;
              const parentKey = parent
                ? (parent.id || String(parent.className || '').slice(0, 40) || parent.tagName)
                : '';
              return [tag, id, href, cls, text, parentKey, String(nth)].join('|');
            }
            """
        )
        return str(fp or "").strip()
    except Exception:
        return str(id(locator))


async def _infer_cta_filter_key_from_locator(locator) -> str:
    try:
        meta = await locator.evaluate(
            """
            (el) => {
              const tag = (el.tagName || '').toLowerCase();
              const href = String(el.href || el.getAttribute('href') || '').toLowerCase();
              const cls = String(el.className || '').toLowerCase();
              const role = String(el.getAttribute('role') || '').toLowerCase();
              const ariaHaspopup = String(el.getAttribute('aria-haspopup') || '').toLowerCase();
              let inHeaderNav = false;
              let inFooter = false;
              let cur = el;
              for (let i = 0; i < 8 && cur; i++) {
                const t = (cur.tagName || '').toLowerCase();
                if (t === 'footer' || String(cur.className || '').toLowerCase().includes('footer')) {
                  inFooter = true;
                }
                if (t === 'header' || t === 'nav' || t === 'footer') {
                  inHeaderNav = t !== 'footer';
                  break;
                }
                cur = cur.parentElement;
              }
              return { tag, href, cls, role, ariaHaspopup, inHeaderNav, inFooter };
            }
            """
        )
    except Exception:
        return "button_click"

    tag = str((meta or {}).get("tag") or "")
    href = str((meta or {}).get("href") or "")
    cls = str((meta or {}).get("cls") or "")
    role = str((meta or {}).get("role") or "")
    aria_haspopup = str((meta or {}).get("ariaHaspopup") or "").lower()
    in_header_nav = bool((meta or {}).get("inHeaderNav"))
    in_footer = bool((meta or {}).get("inFooter"))

    from core.interaction.discovery.gtm_click_segregation import (
        class_has_dropdown_pattern,
        class_has_logo_pattern,
        class_has_search_pattern,
    )

    # tel:/WhatsApp belong to dedicated probes — never as CTA text_link.
    specialized = specialized_exit_link_filter_key(href)
    if specialized:
        return specialized

    # Nav / menu dropdown openers (nav-dropdown-toggle, *_dropdown_*, aria-haspopup).
    if (
        class_has_dropdown_pattern(cls)
        or aria_haspopup in {"true", "menu", "listbox"}
        or "menu-toggle" in cls
    ):
        return "hover_dropdown"
    # Search openers (search-toggle, site-search, …) are not button_click CTAs.
    if class_has_search_pattern(cls):
        return "search"
    # Brand logo control — logo_* / logo-* / *_logo / *-logo (header or footer).
    # Must run before the footer→text_link rule so footer logo-link is not demoted.
    if class_has_logo_pattern(cls):
        return "logo_home"
    if tag == "a" and (in_footer or "footer" in cls):
        return "text_link"
    if tag in {"button", "input"} or role == "button":
        return "button_click"
    if "btn" in cls or "button" in cls or "cta" in cls:
        return "cta"
    if tag == "a" and href:
        return "text_link"
    return "button_click"

def _synthetic_inventory_item(filter_key: str) -> Dict[str, Any]:
    return {
        "interaction_filter_key": filter_key,
        "element_metadata": {},
        "discovery_source": "dom_locator",
    }


async def _sort_cta_entries_main_content_first(entries: List[Any]) -> List[Any]:
    primary: List[Any] = []
    secondary: List[Any] = []
    for entry in entries:
        button, _ = _unpack_cta_button_entry(entry)
        try:
            is_main = await _is_main_content_cta_entry(button)
        except Exception:
            is_main = False
        (primary if is_main else secondary).append(entry)
    return primary + secondary


async def _is_main_content_cta_entry(el) -> bool:
    try:
        return bool(
            await el.evaluate(
                """
                (node) => {
                  let cur = node;
                  let depth = 0;
                  while (cur && depth < 8) {
                    const tag = (cur.tagName || '').toLowerCase();
                    if (tag === 'header' || tag === 'nav' || tag === 'footer') return false;
                    if (tag === 'main' || tag === 'article') return true;
                    const role = String(cur.getAttribute && cur.getAttribute('role') || '').toLowerCase();
                    if (role === 'main') return true;
                    cur = cur.parentElement;
                    depth += 1;
                  }
                  return false;
                }
                """
            )
        )
    except Exception:
        return False


async def _scan_dom_cta_button_entries(
    page,
    *,
    include_nav_ctas: bool = False,
    audit_logger=None,
    url: Optional[str] = None,
) -> Tuple[List[Any], Dict[str, int]]:
    """Full DOM scan for clickable CTAs (buttons + links)."""
    matched_by_subtype: Dict[str, int] = {}
    buttons = await page.locator(CTA_LOCATOR_SELECTOR).all()
    button_entries = [_pack_cta_button_entry(button) for button in buttons]
    if audit_logger:
        from core.interaction.crawl_logging import log_probe_crawl

        log_probe_crawl(
            audit_logger,
            url=url or getattr(page, "url", None),
            stage="cta_tracking",
            subtype_key="cta",
            method="dom_locator",
            matched_count=len(buttons),
            extra={"selector": CTA_LOCATOR_SELECTOR},
        )
    button_entries = await _filter_cta_button_entries(
        button_entries, filter_clickable_elements
    )
    if not include_nav_ctas:
        button_entries = await _filter_cta_button_entries(
            button_entries, filter_menu_elements, page
        )
    button_entries = await _filter_cta_button_entries(
        button_entries, filter_hashtag_style_links
    )
    matched_by_subtype["cta"] = len(button_entries)
    return button_entries, matched_by_subtype


async def collect_merged_cta_button_entries(
    page,
    *,
    interaction_inventory=None,
    include_nav_ctas: bool = False,
    audit_logger=None,
    url: Optional[str] = None,
    cta_filter_keys: Optional[List[str]] = None,
    max_entries: int = 200,
) -> Tuple[List[Any], Dict[str, int]]:
    """
    Merge discovery inventory with a full DOM scan so every visible CTA on the page
    can be probed (inventory alone often misses hero/content buttons).
    """
    from core.interaction.probes.inventory_utils import collect_cta_locators_from_inventory

    dom_entries, matched_by_subtype = await _scan_dom_cta_button_entries(
        page,
        include_nav_ctas=include_nav_ctas,
        audit_logger=audit_logger,
        url=url,
    )

    inventory_pairs: List[tuple] = []
    if interaction_inventory:
        inventory_pairs = await collect_cta_locators_from_inventory(
            page,
            interaction_inventory,
            filter_keys=cta_filter_keys,
        )
        if audit_logger and inventory_pairs:
            from core.interaction.crawl_logging import (
                inventory_samples,
                log_inventory_subtype_probe_crawls,
                log_probe_crawl,
            )

            groups: Dict[str, int] = {}
            for item in interaction_inventory:
                if not isinstance(item, dict):
                    continue
                key = str(item.get("interaction_filter_key") or "").strip()
                if key:
                    groups[key] = groups.get(key, 0) + 1
            matched_by_subtype.update(groups)
            log_inventory_subtype_probe_crawls(
                audit_logger,
                url=url or getattr(page, "url", None),
                stage="cta_tracking",
                inventory=interaction_inventory,
                method="interaction_inventory",
                subtype_keys=sorted(groups.keys()),
            )
            log_probe_crawl(
                audit_logger,
                url=url or getattr(page, "url", None),
                stage="cta_tracking",
                subtype_key="cta",
                method="interaction_inventory",
                matched_count=len(inventory_pairs),
                samples=inventory_samples([pair[1] for pair in inventory_pairs]),
            )

    merged: List[Any] = []
    seen: dict[str, int] = {}

    _CTA_EXCLUDE_KEYS = frozenset(
        {
            "hover_dropdown",
            "dropdown",
            "hover",
            "hover_animation",
            "hover_tooltip",
            "hover_zoom",
            "click_phone",
            "click_whatsapp",
            "image_click",
            "click_to_top",
            "search",
        }
    )

    for entry in dom_entries:
        button, inv_item = _unpack_cta_button_entry(entry)
        fp = await _cta_element_fingerprint(button)
        if not fp or fp in seen:
            continue
        if inv_item is None:
            inv_item = _synthetic_inventory_item(await _infer_cta_filter_key_from_locator(button))
        key = str((inv_item or {}).get("interaction_filter_key") or "").strip().lower()
        href = ""
        if isinstance(inv_item, dict):
            element = inv_item.get("element") if isinstance(inv_item.get("element"), dict) else {}
            meta = (
                inv_item.get("element_metadata")
                if isinstance(inv_item.get("element_metadata"), dict)
                else {}
            )
            href = str(element.get("href") or meta.get("href") or "")
        if not href:
            href = await _locator_href(button)
        specialized = specialized_exit_link_filter_key(href)
        if specialized:
            key = specialized
            if isinstance(inv_item, dict):
                inv_item = dict(inv_item)
                inv_item["interaction_filter_key"] = specialized
        if key in _CTA_EXCLUDE_KEYS:
            continue
        seen[fp] = len(merged)
        merged.append(_pack_cta_button_entry(button, inv_item))

    for locator, inv_item in inventory_pairs:
        fp = await _cta_element_fingerprint(locator)
        if not fp:
            continue
        inv_key = ""
        if isinstance(inv_item, dict):
            inv_key = str(inv_item.get("interaction_filter_key") or "").strip().lower()
        href = ""
        if isinstance(inv_item, dict):
            element = inv_item.get("element") if isinstance(inv_item.get("element"), dict) else {}
            meta = (
                inv_item.get("element_metadata")
                if isinstance(inv_item.get("element_metadata"), dict)
                else {}
            )
            href = str(element.get("href") or meta.get("href") or "")
            if not href:
                href = str(
                    (inv_item.get("href") if isinstance(inv_item.get("href"), str) else "")
                    or ""
                )
        if not href:
            href = await _locator_href(locator)
        specialized = specialized_exit_link_filter_key(href)
        if specialized:
            inv_key = specialized
            if isinstance(inv_item, dict):
                inv_item = dict(inv_item)
                inv_item["interaction_filter_key"] = specialized
        if inv_key in _CTA_EXCLUDE_KEYS:
            continue
        if fp in seen:
            # Prefer discovery inventory classification over DOM inference.
            idx = seen[fp]
            existing_button, existing_inv = _unpack_cta_button_entry(merged[idx])
            if inv_key and isinstance(existing_inv, dict):
                existing_key = str(existing_inv.get("interaction_filter_key") or "").strip().lower()
                if existing_key != inv_key:
                    merged[idx] = _pack_cta_button_entry(existing_button, inv_item)
            continue
        seen[fp] = len(merged)
        merged.append(_pack_cta_button_entry(locator, inv_item))

    merged = await _sort_cta_entries_main_content_first(merged)

    if cta_filter_keys:
        allowed = {str(k).strip().lower() for k in cta_filter_keys if str(k).strip()}
        if allowed:
            scoped: List[Any] = []
            for entry in merged:
                button, inv_item = _unpack_cta_button_entry(entry)
                key = ""
                if isinstance(inv_item, dict):
                    key = str(inv_item.get("interaction_filter_key") or "").strip().lower()
                if not key:
                    key = (await _infer_cta_filter_key_from_locator(button)).strip().lower()
                    if isinstance(inv_item, dict):
                        inv_item["interaction_filter_key"] = key
                if key in _CTA_EXCLUDE_KEYS:
                    continue
                if key in allowed:
                    scoped.append(_pack_cta_button_entry(button, inv_item))
            merged = scoped

    if len(merged) > max_entries:
        # Scoped accuracy mode: keep every in-scope candidate (safety-capped later by
        # plan_cta_clicks / AUDIT_MAX_SCOPED_CTA_CLICKS). Unscoped keeps the probe budget.
        if cta_filter_keys:
            if audit_logger:
                audit_logger.info(
                    "CTA merge: scoped accuracy mode keeping all %s in-scope candidates "
                    "(unscoped limit would have been %s)",
                    len(merged),
                    max_entries,
                )
        else:
            if audit_logger:
                audit_logger.info(
                    "CTA merge: limiting probes from %s to %s (main-content CTAs prioritized)",
                    len(merged),
                    max_entries,
                )
            merged = merged[:max_entries]

    if audit_logger:
        audit_logger.info(
            "CTA merge: dom=%s inventory_visible=%s merged_unique=%s",
            len(dom_entries),
            len(inventory_pairs),
            len(merged),
        )

    return merged, matched_by_subtype

@dataclass
class AggregatedResults:
    """Final aggregated results"""
    total_iterations: int
    successful_interactions: int
    failed_interactions: int
    total_tracking_calls: int
    tracking_calls_with_link_params: int
    navigation_events: int
    popup_events: int
    timeout_events: int
    worker_results: List[WorkerResult]
    # Subtype keys found/clicked during CTA collection (excludes umbrella "cta").
    # Used so scoped "not found on page" rows are not emitted for types that were present
    # even when CTA returns only a summary scenario (no per-click rows / no beacons).
    matched_interaction_keys: List[str] = field(default_factory=list)


def _cta_matched_interaction_keys(
    matched_by_subtype: Optional[Dict[str, int]] = None,
    worker_results: Optional[List[WorkerResult]] = None,
) -> List[str]:
    """Collect concrete interaction_filter_keys present during a CTA run."""
    keys: set[str] = set()
    for raw_key, count in (matched_by_subtype or {}).items():
        key = str(raw_key or "").strip().lower()
        if not key or key == "cta":
            continue
        if int(count or 0) > 0:
            keys.add(key)
    for result in worker_results or []:
        item = getattr(result, "inventory_item", None)
        if not isinstance(item, dict):
            continue
        key = str(item.get("interaction_filter_key") or "").strip().lower()
        if key and key != "cta":
            keys.add(key)
    return sorted(keys)


def _stamp_cta_probed_interaction_keys(
    scenarios: List[Dict[str, Any]],
    keys: List[str],
) -> List[Dict[str, Any]]:
    """Attach probed_interaction_keys so scoped gap detection treats them as covered."""
    if not keys:
        return scenarios
    stamped: List[Dict[str, Any]] = []
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            stamped.append(scenario)
            continue
        row = dict(scenario)
        row["probed_interaction_keys"] = list(keys)
        stamped.append(row)
    return stamped

# ============================================================================
# UTILITY FUNCTIONS (proxy loading, helpers)
# ============================================================================
def load_proxies(file_path: str) -> List[Dict[str, str]]:
    """
    Legacy loader: read proxies from a text file.

    Each line must be in the format: host:port:username:password
    """
    proxies: List[Dict[str, str]] = []
    try:
        with open(file_path, "r") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split(":")
                if len(parts) != 4:
                    logger.warning(
                        "Invalid proxy entry in %s (expected host:port:user:pass): %s",
                        file_path,
                        line,
                    )
                    continue
                host, port, user, pwd = parts
                proxy = {
                    "server": f"http://{host}:{port}",
                    "username": user,
                    "password": pwd,
                }
                proxies.append(proxy)
    except FileNotFoundError:
        print(f"Warning: Proxy file '{file_path}' not found. Running without proxy.")
    return proxies


def load_proxies_from_env() -> List[Dict[str, str]]:
    """
    Load proxies from saved Web Proxy integration settings.
    Expected format:
      host:port:user:pass,host2:port2:user2:pass2,...
    """
    proxies: List[Dict[str, str]] = []
    raw = get_web_proxy_entries_raw()

    if not raw.strip():
        logger.info(
            "No proxy entries configured in Web Proxy settings; running without proxy."
        )
        return proxies

    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        parts = entry.split(":")
        if len(parts) != 4:
            logger.warning(
                "Invalid proxy entry in saved Web Proxy settings "
                "(expected host:port:user:pass): %s",
                entry,
            )
            continue

        host, port, user, pwd = parts
        proxy = {
            "server": f"http://{host}:{port}",
            "username": user,
            "password": pwd,
        }
        proxies.append(proxy)

    logger.info("Loaded %d proxies from Web Proxy settings", len(proxies))
    return proxies

async def is_menu_element(element):
    """Use regex patterns to detect if element is part of menu/navigation bar"""
    try:
        menu_patterns = [
            r'\bnav\b', r'\bnavbar\b', r'\bnavigation\b', r'\bmenu\b',
            r'\bmega-?menu\b', r'\bdropdown-?menu\b', r'\bsite-?menu\b',
            r'\bheader\b', r'\btop-?bar\b', r'\btop-?nav\b',
            r'\bmain-?nav\b', r'\bprimary-?nav\b', r'\bsecondary-?nav\b',
        ]
        
        menu_regex = re.compile('|'.join(menu_patterns), re.IGNORECASE)
        
        element_info = await element.evaluate("""
            (el) => {
                const className = el.className || '';
                const id = el.id || '';
                const ariaLabel = el.getAttribute('aria-label') || '';
                const dataAttrs = Array.from(el.attributes)
                    .filter(attr => attr.name.startsWith('data-'))
                    .map(attr => attr.value)
                    .join(' ');
                
                let parentClasses = '';
                let parentIds = '';
                let parentTags = '';
                let current = el.parentElement;
                let level = 0;
                
                while (current && level < 5) {
                    parentClasses += ' ' + (current.className || '');
                    parentIds += ' ' + (current.id || '');
                    parentTags += ' ' + current.tagName.toLowerCase();
                    current = current.parentElement;
                    level++;
                }
                
                const rect = el.getBoundingClientRect();
                const topPosition = rect.top + window.scrollY;
                
                return {
                    className: String(className),
                    id: String(id),
                    ariaLabel: String(ariaLabel),
                    dataAttrs: String(dataAttrs),
                    parentClasses: parentClasses,
                    parentIds: parentIds,
                    parentTags: parentTags,
                    topPosition: topPosition
                };
            }
        """)
        
        attributes_to_check = [
            element_info['className'], element_info['id'], element_info['ariaLabel'],
            element_info['dataAttrs'], element_info['parentClasses'], element_info['parentIds']
        ]
        
        for attr in attributes_to_check:
            if menu_regex.search(attr):
                if not re.search(r'\bfooter\b|\bbottom\b', attr, re.IGNORECASE):
                    return True
        
        parent_tags = element_info['parentTags'].lower()
        if 'header' in parent_tags or 'nav' in parent_tags:
            if 'footer' not in parent_tags:
                return True
        
        if element_info['topPosition'] < 120:
            combined_text = ' '.join(attributes_to_check).lower()
            if any(keyword in combined_text for keyword in ['nav', 'menu', 'header']):
                return True
        
        return False
    except Exception as e:
        logger.debug(f"Error checking if element is menu: {e}")
        return False

async def handle_cookie_consent(page):
    """Handle cookie consent popups"""
    try:
        cookie_selectors = [
            'button:has-text("Accept")', 'button:has-text("accept")',
            'button:has-text("Agree")', 'button:has-text("I agree")',
            'button:has-text("Allow")', '[id*="accept"]', '[class*="accept"]',
            '.cookie-accept', '#cookie-accept'
        ]
        
        for selector in cookie_selectors:
            try:
                button = page.locator(selector).first
                if await button.is_visible(timeout=800):
                    await button.click()
                    await asyncio.sleep(2)
                    return True
            except Exception as e:
                logger.debug(f"Error clicking cookie consent button with selector {selector}: {e}")
                continue
    except Exception as e:
        logger.debug(f"Error handling cookie consent: {e}")
        pass
    return False

async def filter_clickable_elements(buttons):
    """Filter out non-clickable or truly empty decorative elements"""
    filtered = []
    
    for button in buttons:
        try:
            is_visible = await button.is_visible()
            is_enabled = await button.is_enabled()
            
            if not is_visible or not is_enabled:
                continue
            
            tag_name = await button.evaluate('el => el.tagName.toLowerCase()')
            inner_text = await button.inner_text()
            aria_label = await button.get_attribute('aria-label')
            title = await button.get_attribute('title')
            
            has_text = inner_text and inner_text.strip()
            has_aria = aria_label and aria_label.strip()
            has_title = title and title.strip()
            
            if tag_name in ['span', 'div']:
                if not (has_text or has_aria or has_title):
                    continue
            
            filtered.append(button)
        except Exception as e:
            logger.debug(f"Error filtering button element: {e}")
            # On error, include button anyway to avoid losing potentially valid buttons
            filtered.append(button)
    
    return filtered

async def filter_menu_elements(buttons, page):
    """Filter out menu/navigation bar elements"""
    non_menu_elements = []
    
    for button in buttons:
        is_menu = await is_menu_element(button)
        if not is_menu:
            non_menu_elements.append(button)
    
    return non_menu_elements

async def filter_hashtag_style_links(buttons):
    filtered = []
    for button in buttons:
        try:
            drop = await button.evaluate(
                """
                (el) => {
                  const tag = (el.tagName || '').toLowerCase();
                  if (tag !== 'a') return false;
                  const text = (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim();
                  if (text.startsWith('#')) return true;
                  const href = String(el.href || el.getAttribute('href') || '');
                  try {
                    const u = new URL(href, window.location.href);
                    const p = (u.pathname || '').toLowerCase();
                    return p.includes('/explore/tags/') || p.includes('/hashtag/');
                  } catch (e) {
                    return false;
                  }
                }
                """
            )
            if drop:
                continue
            filtered.append(button)
        except Exception as e:
            logger.warning("CTA hashtag filter failed: %s", e)
            filtered.append(button)
    return filtered

async def check_popup_exists(page):
    """Check if a popup/modal is currently visible"""
    try:
        popup_exists = await page.evaluate("""
            () => {
                const modals = document.querySelectorAll(
                    '[role="dialog"]:not([style*="display: none"]):not([style*="display:none"]), ' +
                    '.modal:not([style*="display: none"]):not([style*="display:none"]), ' +
                    '.popup:not([style*="display: none"]):not([style*="display:none"]), ' +
                    '[class*="dialog"]:not([style*="display: none"]):not([style*="display:none"])'
                );
                for (let modal of modals) {
                    const style = window.getComputedStyle(modal);
                    if (style.display !== 'none' && style.visibility !== 'hidden' && style.opacity !== '0') {
                        return true;
                    }
                }
                return false;
            }
        """)
        return popup_exists
    except Exception as e:
        logger.debug(f"Error checking popup existence: {e}")
        return False

async def try_close_button(page):
    """Try clicking X/Close button"""
    close_selectors = [
        'button[aria-label*="close" i]', 'button[aria-label*="Close" i]',
        'button[title*="close" i]', 'button[title*="Close" i]',
        'button.close', '.modal-close', '.popup-close',
        '[class*="close-button"]', '[id*="close-button"]',
        'button:has-text("×")', 'button:has-text("✕")'
    ]
    
    for selector in close_selectors:
        try:
            button = page.locator(selector).first
            if await button.is_visible(timeout=400):
                await button.click(timeout=800)
                return True
        except Exception as e:
            logger.debug(f"Error clicking close button with selector {selector}: {e}")
            continue
    return False

async def try_escape_key(page):
    """Try pressing ESC key"""
    try:
        await page.keyboard.press('Escape')
        return True
    except Exception as e:
        logger.debug(f"Error pressing Escape key: {e}")
        return False

async def try_backdrop_click(page):
    """Try clicking backdrop/overlay"""
    try:
        backdrop_clicked = await page.evaluate("""
            () => {
                const backdrops = document.querySelectorAll(
                    '.modal-backdrop, .overlay, [class*="backdrop"], [class*="overlay"]'
                );
                for (let backdrop of backdrops) {
                    const style = window.getComputedStyle(backdrop);
                    if (style.display !== 'none' && style.visibility !== 'hidden') {
                        backdrop.click();
                        return true;
                    }
                }
                return false;
            }
        """)
        return backdrop_clicked
    except Exception as e:
        logger.debug(f"Error clicking backdrop: {e}")
        return False

async def try_cancel_button(page):
    """Try clicking cancel/no thanks buttons"""
    cancel_selectors = [
        'button:has-text("Cancel")', 'button:has-text("cancel")',
        'button:has-text("No thanks")', 'button:has-text("no thanks")',
        'button:has-text("Maybe later")', 'button:has-text("Skip")',
        'button:has-text("skip")', 'button:has-text("Close")', 'button:has-text("close")'
    ]
    
    for selector in cancel_selectors:
        try:
            button = page.locator(selector).first
            if await button.is_visible(timeout=400):
                await button.click(timeout=800)
                return True
        except Exception as e:
            logger.debug(f"Error clicking cancel button with selector {selector}: {e}")
            continue
    return False

async def try_js_removal(page):
    """Last resort: remove popup via JavaScript"""
    try:
        await page.evaluate("""
            () => {
                const modals = document.querySelectorAll(
                    '[role="dialog"], .modal, .popup, [class*="dialog"], [class*="modal"]'
                );
                modals.forEach(modal => modal.remove());
                
                const backdrops = document.querySelectorAll(
                    '.modal-backdrop, .overlay, [class*="backdrop"], [class*="overlay"]'
                );
                backdrops.forEach(backdrop => backdrop.remove());
                
                document.body.style.overflow = '';
                document.documentElement.style.overflow = '';
            }
        """)
        return True
    except Exception as e:
        logger.debug(f"Error removing popup via JavaScript: {e}")
        return False

async def escape_popup(page):
    """Try non-destructive methods to close popup"""
    escape_methods = [
        ("X/Close button", try_close_button),
        ("ESC key", try_escape_key),
        ("Backdrop click", try_backdrop_click),
        ("Cancel button", try_cancel_button),
        ("JS removal", try_js_removal)
    ]
    
    for method_name, method_func in escape_methods:
        try:
            success = await method_func(page)
            if success:
                await asyncio.sleep(0.8)
                popup_gone = not await check_popup_exists(page)
                if popup_gone:
                    return True, method_name
        except Exception as e:
            logger.debug(f"Error in escape method {method_name}: {e}")
            continue
    
    return False, None

async def handle_navigation_and_new_tabs(page, context, original_url):
    """Handle new tabs and navigation"""
    navigation_occurred = False
    
    try:
        all_pages = context.pages
        
        if len(all_pages) > 1:
            for p in all_pages:
                if p != page:
                    await p.close()
            navigation_occurred = True
        
        if page.url != original_url:
            await page.go_back(timeout=8000)
            await asyncio.sleep(2)
            navigation_occurred = True
    except Exception as e:
        logger.debug(f"Error handling navigation and new tabs: {e}")
        pass
    
    return navigation_occurred

async def get_comprehensive_button_info(button):
    """Get comprehensive information about a button element"""
    try:
        element_data = await button.evaluate("""
            (el) => {
                const cleanText = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                const findNearestHeading = (node) => {
                    try {
                        const headingSelector = 'h1,h2,h3,h4,h5,h6';
                        let cur = node;
                        while (cur) {
                            // If this container has a heading, prefer it
                            if (cur.querySelector) {
                                const h = cur.querySelector(headingSelector);
                                const ht = h ? cleanText(h.innerText || h.textContent) : '';
                                if (ht) return ht.substring(0, 120);
                            }
                            const parent = cur.parentElement;
                            if (parent) {
                                // Search previous siblings for headings (common hero layouts)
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
                const info = {
                    tagName: el.tagName.toLowerCase(),
                    innerText: (el.innerText || '').trim().substring(0, 50),
                    innerHTML: (el.innerHTML || '').trim().substring(0, 100),
                    id: el.id || '',
                    className: el.className || '',
                    type: el.type || '',
                    value: el.value || '',
                    title: el.title || '',
                    ariaLabel: el.getAttribute('aria-label') || '',
                    ariaLabelledBy: el.getAttribute('aria-labelledby') || '',
                    role: el.getAttribute('role') || '',
                    href: el.href || '',
                    src: el.src || '',
                    alt: el.alt || '',
                    placeholder: el.placeholder || '',
                    name: el.name || '',
                    nearestHeading: findNearestHeading(el)
                };
                
                const computedStyle = window.getComputedStyle(el);
                info.isVisible = computedStyle.display !== 'none' && 
                               computedStyle.visibility !== 'hidden' && 
                               computedStyle.opacity !== '0';
                
                const rect = el.getBoundingClientRect();
                info.position = {
                    top: Math.round(rect.top),
                    left: Math.round(rect.left),
                    width: Math.round(rect.width),
                    height: Math.round(rect.height)
                };
                
                return info;
            }
        """)
        
        parts = []
        parts.append(f"<{element_data['tagName']}>")
        
        primary_id = ""
        if element_data['innerText']:
            primary_id = f'"{element_data["innerText"]}"'
        elif element_data['ariaLabel']:
            primary_id = f'[aria-label="{element_data["ariaLabel"]}"]'
        elif element_data['title']:
            primary_id = f'[title="{element_data["title"]}"]'
        elif element_data['value']:
            primary_id = f'[value="{element_data["value"]}"]'
        elif element_data['id']:
            primary_id = f'[id="{element_data["id"]}"]'
        elif element_data['className']:
            classes = element_data['className'].split()
            if classes:
                primary_id = f'[class="{classes[0]}"]'
        
        if primary_id:
            parts.append(primary_id)
        
        pos = element_data['position']
        parts.append(f"pos=({pos['left']},{pos['top']})")

        if element_data.get("nearestHeading"):
            parts.append(f'[section="{element_data["nearestHeading"]}"]')

        try:
            from core.interaction.cta_placement import cta_placement_display_label, read_cta_placement

            placement_id = await read_cta_placement(button)
            parts.append(f'[placement="{cta_placement_display_label(placement_id)}"]')
        except Exception:
            pass

        return " ".join(parts)
    except Exception as e:
        logger.debug(f"Error getting comprehensive button info: {e}")
        return "<unknown>"


async def read_cta_context_fields(button) -> Dict[str, str]:
    """Nearest section heading, action label, and placement zone for CTA metadata in audit UI."""
    action_label = ""
    section_heading = ""
    try:
        from core.audit.engines.launch import read_cta_label_fields

        label_fields = await read_cta_label_fields(button)
        action_label = str(label_fields.get("action_label") or "").strip()
        section_heading = str(label_fields.get("section_heading") or "").strip()
    except Exception:
        pass
    if not section_heading:
        try:
            from core.audit.engines.launch import read_cta_card_context

            section_heading = (await read_cta_card_context(button) or "").strip()
        except Exception:
            pass
    if not section_heading:
        try:
            section_heading = (
                await button.evaluate(
                    """
                    (el) => {
                      const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
                      const headingSelector = 'h1,h2,h3,h4,h5,h6';
                      let cur = el;
                      while (cur) {
                        if (cur.querySelector) {
                          const h = cur.querySelector(headingSelector);
                          const ht = h ? clean(h.innerText || h.textContent) : '';
                          if (ht) return ht.substring(0, 120);
                        }
                        const parent = cur.parentElement;
                        if (parent) {
                          let sib = cur.previousElementSibling;
                          while (sib) {
                            if (sib.matches && sib.matches(headingSelector)) {
                              const t = clean(sib.innerText || sib.textContent);
                              if (t) return t.substring(0, 120);
                            }
                            if (sib.querySelector) {
                              const hs = sib.querySelector(headingSelector);
                              const st = hs ? clean(hs.innerText || hs.textContent) : '';
                              if (st) return st.substring(0, 120);
                            }
                            sib = sib.previousElementSibling;
                          }
                        }
                        cur = parent;
                      }
                      return '';
                    }
                    """
                )
                or ""
            ).strip()
        except Exception:
            section_heading = ""

    placement_id = "body"
    placement_label = ""
    try:
        from core.interaction.cta_placement import cta_placement_display_label, read_cta_placement

        placement_id = (await read_cta_placement(button) or "body").strip().lower()
        placement_label = cta_placement_display_label(placement_id)
    except Exception:
        placement_id = "body"
        placement_label = ""

    return {
        "action_label": action_label[:120],
        "section_heading": section_heading[:120],
        "placement_id": placement_id,
        "placement_label": placement_label,
    }


def merge_cta_element_metadata(
    element_metadata: Optional[Dict[str, Any]],
    *,
    label: str,
    section_heading: str,
    placement_id: str,
) -> Dict[str, Any]:
    meta = dict(element_metadata or {})
    if label:
        meta["control_label"] = label
    if section_heading:
        meta["section_heading"] = section_heading
        meta["nearest_heading"] = section_heading
    if placement_id:
        meta["placement_id"] = placement_id
    if label:
        meta["action_label"] = label
    return meta


def build_cta_metadata_evidence(
    *,
    label: str = "",
    section_heading: str = "",
    placement_label: str = "",
) -> List[str]:
    lines: List[str] = []
    if placement_label:
        lines.append(f'Placement: "{placement_label}"')
    if section_heading:
        lines.append(f'Section: "{section_heading}"')
    if label:
        lines.append(f'CTA: "{label}"')
    return lines


def prepend_cta_metadata_evidence(
    evidence: List[str],
    *,
    label: str = "",
    section_heading: str = "",
    placement_label: str = "",
) -> List[str]:
    meta_lines = build_cta_metadata_evidence(
        label=label,
        section_heading=section_heading,
        placement_label=placement_label,
    )
    return meta_lines + list(evidence or [])


async def _resolve_cta_buttons_for_page(
    page,
    *,
    interaction_inventory=None,
    include_nav_ctas=False,
    audit_logger=None,
    url: Optional[str] = None,
    cta_filter_keys: Optional[List[str]] = None,
):
    """Prefer merged DOM + inventory CTA locators for full page coverage."""
    button_entries, matched_by_subtype = await collect_merged_cta_button_entries(
        page,
        interaction_inventory=interaction_inventory,
        include_nav_ctas=include_nav_ctas,
        audit_logger=audit_logger,
        url=url,
        cta_filter_keys=cta_filter_keys,
    )
    return button_entries, matched_by_subtype


# ============================================================================
# WORKER FUNCTION - Core Iteration Logic
# ============================================================================
async def worker(worker_id: int, work_queue: asyncio.Queue, result_queue: asyncio.Queue, 
                url: str, proxy: Optional[Dict], *, include_nav_ctas: bool = False,
                shared_browser=None, interaction_inventory=None, audit_logger=None,
                cta_filter_keys: Optional[List[str]] = None):
    """
    Worker that processes iterations from the work queue
    Each worker maintains its own browser context
    """
    playwright_instance = None
    owns_playwright = False
    owns_browser = False
    browser = shared_browser

    launch_options = {
        'headless': True,
        'args': [
            '--ignore-certificate-errors',
            '--ignore-certificate-errors-spki-list',
            '--disable-web-security',
            '--disable-features=IsolateOrigins,site-per-process',
        ]
    }
    if proxy:
        launch_options['proxy'] = proxy

    if browser is None:
        playwright_instance = await async_playwright().start()
        owns_playwright = True
        browser = await playwright_instance.chromium.launch(**launch_options)
        owns_browser = True
    elif proxy:
        logger.warning(
            "CTA worker %s ignoring shared_browser because proxy rotation is active",
            worker_id,
        )
        playwright_instance = await async_playwright().start()
        owns_playwright = True
        browser = await playwright_instance.chromium.launch(**launch_options)
        owns_browser = True

    context = await browser.new_context(
        ignore_https_errors=True,
        user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        viewport={'width': 1920, 'height': 1080}
    )

    # Track network calls
    interaction_calls: List[Dict[str, Any]] = []
    initial_load_complete = False

    async def handle_request(request):
        url_str = request.url
        if '/b/ss/' in url_str and initial_load_complete:
            post_data = ""
            try:
                if request.method and request.method.upper() == "POST":
                    post_data = request.post_data or ""
            except Exception:
                post_data = ""
            interaction_calls.append(
                {
                    "url": url_str,
                    "post_data": post_data,
                    "classification": classify_ss_beacon(url_str, post_data),
                }
            )

    context.on("request", handle_request)
    page = await context.new_page()

    try:
        print(f"[Worker {worker_id}] Starting...")

        # Navigate to page (each worker does this independently)
        await page.goto(url, wait_until="domcontentloaded", timeout=90000)
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except Exception as e:
            logger.debug(f"Error waiting for networkidle state: {e}")
            pass
        await asyncio.sleep(1.5)

        # Handle cookie consent
        await handle_cookie_consent(page)
        await asyncio.sleep(1.5)

        initial_load_complete = True

        buttons, matched_by_subtype = await _resolve_cta_buttons_for_page(
            page,
            interaction_inventory=interaction_inventory,
            include_nav_ctas=include_nav_ctas,
            audit_logger=audit_logger,
            url=url,
            cta_filter_keys=cta_filter_keys,
        )

        print(f"[Worker {worker_id}] Ready with {len(buttons)} buttons")

        tested_buttons = []

        # Process work items from queue
        while True:
            try:
                iteration = await asyncio.wait_for(work_queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                break  # No more work

            try:
                print(f"[Worker {worker_id}] Processing iteration {iteration + 1}")

                # Deterministic pick from remaining candidates (round-robin by subtype).
                available_buttons = [
                    entry
                    for entry in buttons
                    if _unpack_cta_button_entry(entry)[0] not in tested_buttons
                ]
                if not available_buttons:
                    print(f"[Worker {worker_id}] No more untested buttons")
                    continue

                planned = plan_cta_clicks(available_buttons, max_iterations=1)
                if not planned:
                    continue
                entry = planned[0]
                button, inventory_item = _unpack_cta_button_entry(entry)
                tested_buttons.append(button)

                button_info = await get_comprehensive_button_info(button)
                from core.interaction.element_selector import build_element_selector

                selector_info = await build_element_selector(button)
                print(f"[Worker {worker_id}] Iter {iteration + 1}: {button_info}")

                # Clear interaction tracker
                interaction_calls.clear()
                original_url = page.url
                pushes_before = await _snapshot_heal_proof_pushes(page)
                capture_before = await _snapshot_heal_proof_capture_state(page)

                # Perform click
                timeout_occurred = False
                navigation_occurred = False
                popup_detected = False
                error_msg = None

                try:
                    await button.scroll_into_view_if_needed()
                    await asyncio.sleep(0.4)
                    await button.click(timeout=4000)
                    await asyncio.sleep(3)

                    # Handle navigation/new tabs
                    navigation_occurred = await handle_navigation_and_new_tabs(page, context, original_url)

                    # Check for popup
                    popup_detected = await check_popup_exists(page)

                    if popup_detected:
                        # Try popup buttons
                        popup_selectors = [
                            'button:has-text("Continue")', 'button:has-text("continue")',
                            'button:has-text("Proceed")', 'button:has-text("proceed")',
                            'button:has-text("Yes")', 'button:has-text("OK")'
                        ]

                        for selector in popup_selectors:
                            try:
                                popup_button = page.locator(selector).first
                                if await popup_button.is_visible(timeout=800):
                                    await popup_button.click()
                                    await asyncio.sleep(1.5)
                                    break
                            except Exception as e:
                                logger.debug(f"Error clicking popup button with selector {selector}: {e}")
                                continue

                        # Always dismiss overlays so later clicks are not blocked
                        # (including after a successful beacon click opened a modal).
                        escape_success, _ = await escape_popup(page)
                        await asyncio.sleep(1.5 if escape_success else 0.5)
                    else:
                        try:
                            await page.wait_for_load_state("networkidle", timeout=8000)
                        except Exception as e:
                            logger.debug(f"Error waiting for networkidle state after popup: {e}")
                            pass
                        await asyncio.sleep(1.5)

                except Exception as e:
                    error_msg = str(e)
                    if 'timeout' in error_msg.lower():
                        timeout_occurred = True

                pushes_after = await _snapshot_heal_proof_pushes(page)
                datalayer_pushes = _datalayer_push_delta(pushes_before, pushes_after)
                capture_after = await _snapshot_heal_proof_capture_state(page)
                datalayer_candidates = _capture_entry_delta(
                    capture_before,
                    capture_after,
                )
                capture_window = {
                    "before_count": int(capture_before.get("sequence") or 0),
                    "after_count": int(capture_after.get("sequence") or 0),
                    "start_monotonic_ms": float(
                        capture_before.get("monotonic_ms") or 0
                    ),
                    "end_monotonic_ms": float(
                        capture_after.get("monotonic_ms") or 0
                    ),
                    "navigation_occurred": navigation_occurred,
                    "popup_occurred": popup_detected,
                    "route_before": original_url,
                    "route_after": page.url,
                }

                # Check for s.tl() link tracking across captured calls in this click window.
                # Page-view beacons (s.t) must not count as interaction proof.
                link_calls = [
                    call
                    for call in interaction_calls
                    if call.get("classification", {}).get("kind") == "INTERACTION"
                ]
                has_link_tracking = False
                link_type = None
                for call in link_calls:
                    call_has_link, call_link_type = check_link_tracking_in_payload(
                        call.get("url") or "",
                        call.get("post_data") or "",
                    )
                    if call_has_link:
                        has_link_tracking = True
                        link_type = call_link_type
                        break

                link_beacons = [
                    {
                        "url": str(call.get("url") or ""),
                        "post_data": str(call.get("post_data") or ""),
                    }
                    for call in link_calls
                ]

                # Create result
                result = WorkerResult(
                    worker_id=worker_id,
                    iteration=iteration,
                    success=has_link_tracking,
                    button_info=button_info,
                    tracking_calls=len(link_calls),
                    has_link_tracking=has_link_tracking,
                    link_type=link_type,
                    error=error_msg,
                    navigation_occurred=navigation_occurred,
                    popup_detected=popup_detected,
                    timeout_occurred=timeout_occurred,
                    link_beacons=link_beacons,
                    inventory_item=inventory_item,
                    datalayer_pushes=datalayer_pushes,
                    datalayer_candidates=datalayer_candidates,
                    capture_window=capture_window,
                    selector_info=selector_info,
                )

                await result_queue.put(result)

                print(f"[Worker {worker_id}] Iter {iteration + 1}: "
                      f"{'PASS' if result.success else 'FAIL'} "
                      f"Calls={result.tracking_calls} "
                      f"Link={'PASS' if has_link_tracking else 'FAIL'}")
            finally:
                work_queue.task_done()
                await asyncio.sleep(0.5)

    except Exception as e:
        print(f"[Worker {worker_id}] Fatal error: {str(e)}")
    finally:
        try:
            await context.close()
        except Exception:
            pass
        if owns_browser:
            try:
                await browser.close()
            except Exception:
                pass
        if owns_playwright and playwright_instance:
            try:
                await playwright_instance.stop()
            except Exception:
                pass
            try:
                await asyncio.sleep(0.05)
            except Exception:
                pass
        print(f"[Worker {worker_id}] Finished")

# ============================================================================
# MAIN ORCHESTRATOR
# ============================================================================
async def run_parallel_analysis(
    url: str,
    proxies: List[Dict],
    audit_session_id: str = None,
    audit_logger=None,
    *,
    include_nav_ctas: bool = False,
    shared_browser=None,
    interaction_inventory=None,
    cta_filter_keys: Optional[List[str]] = None,
):
    """
    Main orchestrator that spawns workers and collects results
    """
    print(f"\n{'='*80}")
    print(f"PARALLEL ANALYSIS - {NUM_WORKERS} Workers")
    print(f"URL: {url}")
    print(f"{'='*80}\n")
    
    # Check for cancellation before starting
    if audit_session_id:
        from core.audit.orchestrator import ComprehensiveAuditService
        if ComprehensiveAuditService.is_audit_cancelled(audit_session_id):
            print(f"CTA analysis cancelled before starting: {audit_session_id}")
            return []
    
    # Create work queue with iterations 0-9
    work_queue = asyncio.Queue()
    for i in range(MAX_ITERATIONS):
        await work_queue.put(i)
    
    # Create result queue
    result_queue = asyncio.Queue()
    
    # Assign proxies to workers
    worker_proxies = []
    for i in range(NUM_WORKERS):
        if proxies:
            worker_proxies.append(random.choice(proxies))
        else:
            worker_proxies.append(None)
    
    # Launch workers
    start_time = time.time()
    
    worker_tasks = [
        asyncio.create_task(
            worker(
                i + 1,
                work_queue,
                result_queue,
                url,
                worker_proxies[i],
                include_nav_ctas=include_nav_ctas,
                shared_browser=shared_browser if not worker_proxies[i] else None,
                interaction_inventory=interaction_inventory,
                audit_logger=audit_logger,
                cta_filter_keys=cta_filter_keys,
            )
        )
        for i in range(NUM_WORKERS)
    ]
    
    # Wait for all work to complete
    join_timed_out = False
    try:
        await asyncio.wait_for(work_queue.join(), timeout=QUEUE_JOIN_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        join_timed_out = True
        logger.error(
            "CTA work queue join timed out after %s seconds for %s",
            QUEUE_JOIN_TIMEOUT_SECONDS,
            url,
        )
        if audit_logger:
            audit_logger.error(
                "CTA analysis timed out after %s seconds; finalizing partial results",
                QUEUE_JOIN_TIMEOUT_SECONDS,
            )
        while not work_queue.empty():
            try:
                work_queue.get_nowait()
                work_queue.task_done()
            except asyncio.QueueEmpty:
                break
    
    # Cancel workers (they'll finish current iteration and exit gracefully)
    for task in worker_tasks:
        task.cancel()
    
    await asyncio.gather(*worker_tasks, return_exceptions=True)
    
    elapsed_time = time.time() - start_time
    
    # Collect all results
    results = []
    while not result_queue.empty():
        results.append(await result_queue.get())
    
    # Sort results by iteration number
    results.sort(key=lambda r: r.iteration)
    
    # Aggregate statistics
    total_iterations = len(results)
    successful = sum(1 for r in results if r.success)
    failed = total_iterations - successful
    total_tracking_calls = sum(r.tracking_calls for r in results)
    tracking_with_link = sum(1 for r in results if r.has_link_tracking)
    navigation_events = sum(1 for r in results if r.navigation_occurred)
    popup_events = sum(1 for r in results if r.popup_detected)
    timeout_events = sum(1 for r in results if r.timeout_occurred)
    
    # Print detailed results
    print(f"\n{'='*80}")
    print(f"RESULTS - Completed in {elapsed_time:.2f}s")
    print(f"{'='*80}\n")
    
    print("Per-Iteration Results:")
    print(f"{'Iter':<6} {'Worker':<8} {'Status':<8} {'Calls':<7} {'Link':<6} {'Button Info':<50}")
    print(f"{'-'*80}")
    
    for r in results:
        status = "PASS" if r.success else "FAIL"
        link_status = "PASS" if r.has_link_tracking else "FAIL"
        button_short = r.button_info[:45] + "..." if len(r.button_info) > 45 else r.button_info
        
        print(f"{r.iteration+1:<6} W{r.worker_id:<7} {status:<8} {r.tracking_calls:<7} "
              f"{link_status:<6} {button_short}")
    
    print(f"\n{'='*80}")
    print("FINAL SUMMARY")
    print(f"{'='*80}")
    print(f"Total iterations: {total_iterations}")
    print(f"Successful: {successful}")
    print(f"Failed: {failed}")
    print(f"Total tracking calls: {total_tracking_calls}")
    print(f"Calls with link tracking: {tracking_with_link}")
    print(f"Navigation events: {navigation_events}")
    print(f"Popup events: {popup_events}")
    print(f"Timeout events: {timeout_events}")
    print(f"Execution time: {elapsed_time:.2f}s")
    avg = (elapsed_time / total_iterations) if total_iterations > 0 else 0.0
    print(f"Average time per iteration: {avg:.2f}s")
    
    if join_timed_out and audit_logger:
        audit_logger.warning(
            "CTA analysis returned partial results due to queue timeout: %s/%s interactions completed",
            total_iterations,
            MAX_ITERATIONS,
        )

    return AggregatedResults(
        total_iterations=total_iterations,
        successful_interactions=successful,
        failed_interactions=failed,
        total_tracking_calls=total_tracking_calls,
        tracking_calls_with_link_params=tracking_with_link,
        navigation_events=navigation_events,
        popup_events=popup_events,
        timeout_events=timeout_events,
        worker_results=results
    )


def _aggregate_launch_cta_worker_results(
    worker_results: List[WorkerResult],
    matched_by_subtype: Optional[Dict[str, int]] = None,
) -> AggregatedResults:
    total_iterations = len(worker_results)
    successful = sum(1 for r in worker_results if r.success)
    failed = total_iterations - successful
    return AggregatedResults(
        total_iterations=total_iterations,
        successful_interactions=successful,
        failed_interactions=failed,
        total_tracking_calls=sum(r.tracking_calls for r in worker_results),
        tracking_calls_with_link_params=sum(
            1 for r in worker_results if r.has_link_tracking
        ),
        navigation_events=sum(1 for r in worker_results if r.navigation_occurred),
        popup_events=sum(1 for r in worker_results if r.popup_detected),
        timeout_events=sum(1 for r in worker_results if r.timeout_occurred),
        worker_results=worker_results,
        matched_interaction_keys=_cta_matched_interaction_keys(
            matched_by_subtype,
            worker_results,
        ),
    )


async def _restore_page_after_cta_click(page, original_url: str) -> bool:
    """Close popup tabs and return to the pre-click URL for the next CTA."""
    navigation_occurred = False
    try:
        ctx = page.context
        for popup in list(getattr(ctx, "pages", []) or []):
            if popup is not page:
                try:
                    await popup.close()
                    navigation_occurred = True
                except Exception:
                    pass
        if page.url != original_url:
            try:
                await page.go_back(timeout=8000)
            except Exception:
                await page.goto(
                    original_url,
                    wait_until="domcontentloaded",
                    timeout=60000,
                )
            navigation_occurred = True
            try:
                await page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                pass
            await asyncio.sleep(1.5)
    except Exception as exc:
        logger.debug("Failed to restore page after CTA click: %s", exc)
    return navigation_occurred


def _normalize_audit_url_key(raw_url: str) -> str:
    try:
        parsed = urlparse(raw_url or "")
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        path = parsed.path or "/"
        if path != "/" and path.endswith("/"):
            path = path[:-1]
        return f"{host}{path}"
    except Exception:
        return str(raw_url or "").strip().lower()


async def run_launch_cta_tracking_with_page(
    url: str,
    page,
    *,
    audit_logger=None,
    include_nav_ctas: bool = False,
    interaction_inventory=None,
    max_iterations: int = MAX_ITERATIONS,
    cta_filter_keys: Optional[List[str]] = None,
) -> AggregatedResults:
    """
    Adobe Launch CTA on an existing audit page — no parallel workers or extra contexts.
    """
    from core.interaction.detection_logger import get_run_for_logger

    detection_run = get_run_for_logger(audit_logger)
    if not url.startswith((SCHEME_HTTP, SCHEME_HTTPS)):
        url = SCHEME_HTTPS + url

    interaction_calls: List[Dict[str, Any]] = []
    capture_enabled = False
    worker_results: List[WorkerResult] = []

    async def handle_request(request):
        url_str = request.url
        if "/b/ss/" in url_str and capture_enabled:
            post_data = ""
            try:
                if request.method and request.method.upper() == "POST":
                    post_data = request.post_data or ""
            except Exception:
                post_data = ""
            interaction_calls.append(
                {
                    "url": url_str,
                    "post_data": post_data,
                    "classification": classify_ss_beacon(url_str, post_data),
                }
            )

    context = page.context
    context.on("request", handle_request)
    try:
        if audit_logger:
            audit_logger.info(
                "Launch CTA using audit engine page (sequential clicks, no worker contexts)"
            )

        requested_key = _normalize_audit_url_key(url)
        current_url = ""
        try:
            current_url = page.url or ""
        except Exception:
            current_url = ""

        if _normalize_audit_url_key(current_url) != requested_key:
            if audit_logger:
                audit_logger.info(
                    "Launch CTA: navigating to requested URL before checks: %s", url
                )
            await page.goto(url, wait_until="domcontentloaded", timeout=90000)
            try:
                await page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass

        await handle_cookie_consent(page)
        await asyncio.sleep(1.5)
        capture_enabled = True

        buttons, matched_by_subtype = await _resolve_cta_buttons_for_page(
            page,
            interaction_inventory=interaction_inventory,
            include_nav_ctas=include_nav_ctas,
            audit_logger=audit_logger,
            url=url,
            cta_filter_keys=cta_filter_keys,
        )
        if audit_logger:
            audit_logger.info("Launch CTA ready with %s button candidates", len(buttons))

        planned_entries = plan_cta_clicks(
            buttons,
            cta_filter_keys=cta_filter_keys,
            max_iterations=max_iterations,
        )
        if audit_logger:
            if cta_filter_keys is not None:
                audit_logger.info(
                    "Launch CTA planned %s clicks (scoped accuracy: click all matched, "
                    "candidates=%s, scope=%s)",
                    len(planned_entries),
                    len(buttons),
                    list(cta_filter_keys),
                )
            else:
                audit_logger.info(
                    "Launch CTA planned %s clicks (deterministic round-robin, candidates=%s)",
                    len(planned_entries),
                    len(buttons),
                )

        tested_buttons = []
        for iteration, entry in enumerate(planned_entries):
            button, inventory_item = _unpack_cta_button_entry(entry)
            if button in tested_buttons:
                continue
            tested_buttons.append(button)
            button_info = await get_comprehensive_button_info(button)
            from core.interaction.element_selector import build_element_selector

            selector_info = await build_element_selector(button)
            interaction_calls.clear()
            original_url = page.url
            pushes_before = await _snapshot_heal_proof_pushes(page)
            capture_before = await _snapshot_heal_proof_capture_state(page)

            timeout_occurred = False
            navigation_occurred = False
            popup_detected = False
            error_msg = None
            click_started = time.time()

            try:
                await button.scroll_into_view_if_needed()
                await asyncio.sleep(0.4)
                await button.click(timeout=4000)
                await asyncio.sleep(3)

                navigation_occurred = await _restore_page_after_cta_click(
                    page, original_url
                )
                popup_detected = await check_popup_exists(page)

                if popup_detected:
                    popup_selectors = [
                        'button:has-text("Continue")',
                        'button:has-text("continue")',
                        'button:has-text("Proceed")',
                        'button:has-text("proceed")',
                        'button:has-text("Yes")',
                        'button:has-text("OK")',
                    ]
                    for selector in popup_selectors:
                        try:
                            popup_button = page.locator(selector).first
                            if await popup_button.is_visible(timeout=800):
                                await popup_button.click()
                                await asyncio.sleep(1.5)
                                break
                        except Exception as exc:
                            logger.debug(
                                "Launch CTA popup click failed (%s): %s",
                                selector,
                                exc,
                            )
                    # Always dismiss overlays so later clicks are not blocked
                    # (including after a successful beacon click opened a modal).
                    await escape_popup(page)
                    await asyncio.sleep(1.5)
                else:
                    try:
                        await page.wait_for_load_state("networkidle", timeout=8000)
                    except Exception:
                        pass
                    await asyncio.sleep(1.5)
            except Exception as exc:
                error_msg = str(exc)
                if "timeout" in error_msg.lower():
                    timeout_occurred = True

            pushes_after = await _snapshot_heal_proof_pushes(page)
            datalayer_pushes = _datalayer_push_delta(pushes_before, pushes_after)
            capture_after = await _snapshot_heal_proof_capture_state(page)
            datalayer_candidates = _capture_entry_delta(capture_before, capture_after)
            capture_window = {
                "before_count": int(capture_before.get("sequence") or 0),
                "after_count": int(capture_after.get("sequence") or 0),
                "start_monotonic_ms": float(
                    capture_before.get("monotonic_ms") or 0
                ),
                "end_monotonic_ms": float(capture_after.get("monotonic_ms") or 0),
                "navigation_occurred": navigation_occurred,
                "popup_occurred": popup_detected,
                "route_before": original_url,
                "route_after": page.url,
            }

            link_calls = [
                call
                for call in interaction_calls
                if call.get("classification", {}).get("kind") == "INTERACTION"
            ]
            has_link_tracking = False
            link_type = None
            for call in link_calls:
                call_has_link, call_link_type = check_link_tracking_in_payload(
                    call.get("url") or "",
                    call.get("post_data") or "",
                )
                if call_has_link:
                    has_link_tracking = True
                    link_type = call_link_type
                    break

            link_beacons = [
                {
                    "url": str(call.get("url") or ""),
                    "post_data": str(call.get("post_data") or ""),
                }
                for call in link_calls
            ]

            if detection_run is not None:
                launch_notes = []
                if error_msg:
                    launch_notes.append(error_msg)
                if navigation_occurred:
                    launch_notes.append("click navigated the page (restored)")
                if popup_detected:
                    launch_notes.append("popup appeared")
                launch_selector = None
                if isinstance(inventory_item, dict):
                    launch_selector = (inventory_item.get("element") or {}).get("selector")
                detection_run.interaction_attempt(
                    url=url,
                    stage="cta_tracking",
                    action="click",
                    label=_extract_button_name(str(button_info or "")),
                    index=iteration + 1,
                    outcome=(
                        "timeout" if timeout_occurred
                        else "failed" if error_msg
                        else "ok"
                    ),
                    duration_s=max(0.0, time.time() - click_started),
                    selector=launch_selector,
                    tracking=(
                        f"{len(link_calls)} Launch call(s), link_type={link_type}"
                        if has_link_tracking
                        else f"{len(link_calls)} call(s), none with link tracking"
                        if link_calls
                        else "NONE"
                    ),
                    note="; ".join(launch_notes) if launch_notes else None,
                    interaction_type=_entry_interaction_filter_key(entry),
                )
            worker_results.append(
                WorkerResult(
                    worker_id=1,
                    iteration=iteration,
                    success=has_link_tracking,
                    button_info=button_info,
                    tracking_calls=len(link_calls),
                    has_link_tracking=has_link_tracking,
                    link_type=link_type,
                    error=error_msg,
                    navigation_occurred=navigation_occurred,
                    popup_detected=popup_detected,
                    timeout_occurred=timeout_occurred,
                    link_beacons=link_beacons,
                    inventory_item=inventory_item,
                    datalayer_pushes=datalayer_pushes,
                    datalayer_candidates=datalayer_candidates,
                    capture_window=capture_window,
                    selector_info=selector_info,
                )
            )
            await asyncio.sleep(0.5)

        if audit_logger:
            from core.interaction.crawl_logging import log_cta_click_completion_crawls

            log_cta_click_completion_crawls(
                audit_logger,
                url=url,
                matched_by_subtype=matched_by_subtype,
                probed_count=len(tested_buttons),
            )

        return _aggregate_launch_cta_worker_results(
            worker_results,
            matched_by_subtype=matched_by_subtype,
        )
    finally:
        try:
            context.remove_listener("request", handle_request)
        except Exception:
            pass


def _build_launch_cta_analysis_response(
    results: AggregatedResults,
    *,
    audit_logger=None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
    emit_interaction_scenarios_on_zero_success: bool = True,
) -> Dict[str, Any]:
    probed_keys = list(getattr(results, "matched_interaction_keys", None) or [])
    if not probed_keys:
        probed_keys = _cta_matched_interaction_keys(
            worker_results=getattr(results, "worker_results", None) or [],
        )

    if results.total_iterations == 0:
        details = (
            "Button tracking analysis failed: no button click interactions could be "
            "executed during automated analysis (0 attempts). This usually means no "
            "detectable clickable CTAs or interactions were available, or they were "
            "blocked by overlays or consent banners."
        )
        fail_scenario = _stamp_cta_probed_interaction_keys(
            [{
                "scenario_id": "button_tracking_summary",
                "scenario_title": "Button Click - Summary",
                "status": "FAIL",
                "category": LABEL_BUTTON_CLICK_TRACKING,
                "details": details,
                "recommendation": LABEL_IMPLEMENT_BUTTON_CLICK_TRACKING_PROPERLY,
            }],
            probed_keys,
        )
        if audit_logger:
            audit_logger.info(
                "CTA tracking analysis produced zero iterations; returning FAIL summary"
            )
        return {
            "cta_tracking_results": results,
            "cta_scenarios": fail_scenario,
            "probed_interaction_keys": probed_keys,
            "total_interactions": results.total_iterations,
            "successful_interactions": results.successful_interactions,
            "failed_interactions": results.failed_interactions,
            "tracking_calls_with_link_params": results.tracking_calls_with_link_params,
            "navigation_events": results.navigation_events,
            "popup_events": results.popup_events,
            "timeout_events": results.timeout_events,
        }

    # Every attempted element is an independent audit/heal unit. Previously a run
    # with zero tracking evidence collapsed all attempts into one summary scenario,
    # which made sibling controls impossible to display or heal separately.
    cta_scenarios = _stamp_cta_probed_interaction_keys(
        _generate_cta_scenarios(
            results,
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
        ),
        probed_keys,
    )

    if audit_logger:
        audit_logger.info(
            "CTA tracking analysis completed: %s successful interactions",
            results.successful_interactions,
        )

    return {
        "cta_tracking_results": results,
        "cta_scenarios": cta_scenarios,
        "probed_interaction_keys": probed_keys,
        "total_interactions": results.total_iterations,
        "successful_interactions": results.successful_interactions,
        "failed_interactions": results.failed_interactions,
        "tracking_calls_with_link_params": results.tracking_calls_with_link_params,
        "navigation_events": results.navigation_events,
        "popup_events": results.popup_events,
        "timeout_events": results.timeout_events,
    }

# ============================================================================
# INTEGRATION FUNCTION FOR AUDIT ENGINE
# ============================================================================
async def run_cta_tracking_analysis(
    url: str,
    audit_logger=None,
    audit_session_id: str = None,
    *,
    emit_interaction_scenarios_on_zero_success: bool = True,
    include_nav_ctas: bool = False,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
    shared_browser=None,
    shared_page=None,
    interaction_inventory=None,
    cta_filter_keys: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Integration function for CTA tracking analysis
    Returns structured data compatible with audit engine
    """
    try:
        if audit_logger:
            audit_logger.info(f"Starting CTA tracking analysis for {url}")

        # Decide whether to enable web proxy from Settings (fallback: env).
        enable_proxy_rotation_env = get_web_proxy_enabled()

        # Load proxies from environment if enabled
        proxies: List[Dict[str, Any]] = []
        if enable_proxy_rotation_env:
            proxies = load_proxies_from_env()
            if audit_logger:
                audit_logger.info(
                    "Web proxy enabled; loaded %d proxies", len(proxies)
                )
        else:
            if audit_logger:
                audit_logger.info(
                    "Web proxy disabled; running CTA analysis without proxies"
                )

        # Ensure URL has protocol
        if not url.startswith((SCHEME_HTTP, SCHEME_HTTPS)):
            url = SCHEME_HTTPS + url

        use_shared_page = shared_page is not None and not proxies
        use_shared_browser = (
            shared_browser is not None and not proxies and not use_shared_page
        )
        if use_shared_page and audit_logger:
            audit_logger.info(
                "CTA analysis reusing audit engine page (sequential Launch path)"
            )
        elif shared_browser is not None and not proxies and audit_logger:
            audit_logger.info(
                "CTA analysis reusing audit engine browser (isolated worker contexts)"
            )

        if use_shared_page:
            results = await run_launch_cta_tracking_with_page(
                url,
                shared_page,
                audit_logger=audit_logger,
                include_nav_ctas=include_nav_ctas,
                interaction_inventory=interaction_inventory,
                cta_filter_keys=cta_filter_keys,
            )
        else:
            results = await run_parallel_analysis(
                url,
                proxies,
                audit_session_id,
                audit_logger=audit_logger,
                include_nav_ctas=include_nav_ctas,
                shared_browser=use_shared_browser,
                interaction_inventory=interaction_inventory,
                cta_filter_keys=cta_filter_keys,
            )

        return _build_launch_cta_analysis_response(
            results,
            audit_logger=audit_logger,
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            emit_interaction_scenarios_on_zero_success=(
                emit_interaction_scenarios_on_zero_success
            ),
        )
        
    except Exception as e:
        if audit_logger:
            audit_logger.error(f"CTA tracking analysis failed: {str(e)}")
        logger.error(f"CTA tracking analysis failed: {str(e)}")
        raise



def _has_web_interaction_in_payload(post_data: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """Check AEP XDM for web.webInteraction (button/link). Returns (found, link_name, link_url)."""
    if not post_data:
        return False, None, None
    try:
        payload = json.loads(post_data) if isinstance(post_data, str) else post_data
        if not isinstance(payload, dict):
            return False, None, None

        # NOTE: this inner helper returns a 2-tuple (name, url). EVERY branch must return exactly
        # two values to match the `n, u = check_xdm(...)` unpacking below. Previously the
        # "not found" branches returned a 3-tuple (None, None, None), which raised an UNCAUGHT
        # `ValueError: too many values to unpack (expected 2)` on every AEP beacon WITHOUT a
        # web.webInteraction (page views, identity/consent, an empty webInteraction, etc.). The
        # except clause below did not catch ValueError, so it propagated into the AEP on_request /
        # sendBeacon listeners and aborted them — genuine click / CTA / dropdown beacons were
        # never counted, producing intermittent false-negative FAILs (e.g. qualcomm dropdown,
        # cross-confirmed by the Adobe run and the oracle). Keep all returns 2-arity.
        def check_xdm(xdm):
            if not isinstance(xdm, dict):
                return None, None
            web = xdm.get("web", {})
            wi = web.get("webInteraction") if isinstance(web, dict) else None
            if not isinstance(wi, dict):
                return None, None
            name = wi.get("name") or wi.get("linkName")
            url_val = wi.get("URL") or wi.get("linkUrl")
            if name or url_val:
                return str(name) if name else None, str(url_val) if url_val else None
            return None, None

        events = payload.get("events", [])
        if isinstance(events, list):
            for ev in events:
                if isinstance(ev, dict):
                    n, u = check_xdm(ev.get("xdm"))
                    if n is not None or u is not None:
                        return True, n, u
        xdm = payload.get("xdm")
        if isinstance(xdm, dict):
            n, u = check_xdm(xdm)
            if n is not None or u is not None:
                return True, n, u
    # ValueError guarded too: a tuple-arity slip in a helper must degrade to "not found" rather
    # than crash the (swallowed-exception) network listener and silently drop click beacons.
    except (json.JSONDecodeError, TypeError, KeyError, ValueError):
        pass
    return False, None, None


def _extract_web_interaction_details_from_payload(
    post_data: str,
) -> Tuple[Optional[str], Optional[str], Optional[int], Optional[str]]:
    """
    Extract AEP Web SDK webInteraction fields from payload.
    Returns (link_name, link_url, link_clicks_value, page_url).
    Mirrors the extraction logic used by aepaudit.py.
    """
    if not post_data:
        return None, None, None, None
    try:
        payload = json.loads(post_data) if isinstance(post_data, str) else post_data
        if not isinstance(payload, dict):
            return None, None, None, None

        def extract_from_xdm(xdm: Any) -> Tuple[Optional[str], Optional[str], Optional[int], Optional[str]]:
            if not isinstance(xdm, dict):
                return None, None, None, None
            web = xdm.get("web")
            if not isinstance(web, dict):
                return None, None, None, None

            # web.webInteraction
            wi = web.get("webInteraction")
            link_name = None
            link_url = None
            link_clicks_value = None
            if isinstance(wi, dict):
                name = wi.get("name") or wi.get("linkName")
                url_val = wi.get("URL") or wi.get("linkUrl")
                if name:
                    link_name = str(name)
                if url_val:
                    link_url = str(url_val)
                lc = wi.get("linkClicks")
                if isinstance(lc, dict) and isinstance(lc.get("value"), (int, float)):
                    link_clicks_value = int(lc["value"])

            # web.webPageDetails.URL
            page_url = None
            wpd = web.get("webPageDetails")
            if isinstance(wpd, dict) and wpd.get("URL"):
                page_url = str(wpd["URL"])

            return link_name, link_url, link_clicks_value, page_url

        # Typical Edge payloads: {"events":[{"xdm":{...}}]}
        events = payload.get("events")
        if isinstance(events, list):
            for ev in events:
                if not isinstance(ev, dict):
                    continue
                link_name, link_url, lc_value, page_url = extract_from_xdm(ev.get("xdm"))
                if link_name or link_url or lc_value is not None or page_url:
                    return link_name, link_url, lc_value, page_url

        link_name, link_url, lc_value, page_url = extract_from_xdm(payload.get("xdm"))
        if link_name or link_url or lc_value is not None or page_url:
            return link_name, link_url, lc_value, page_url
    except (json.JSONDecodeError, TypeError, KeyError):
        pass
    return None, None, None, None


def _extract_event_type_from_payload(post_data: str) -> Optional[str]:
    """Extract eventType from AEP POST payload for duplicate detection."""
    if not post_data:
        return None
    try:
        payload = json.loads(post_data) if isinstance(post_data, str) else post_data
        if not isinstance(payload, dict):
            return None
        if isinstance(payload.get("events"), list):
            for ev in payload["events"]:
                if isinstance(ev, dict):
                    xdm = ev.get("xdm")
                    if isinstance(xdm, dict) and xdm.get("eventType"):
                        return str(xdm["eventType"])
        if isinstance(payload.get("xdm"), dict) and payload["xdm"].get("eventType"):
            return str(payload["xdm"]["eventType"])
        if payload.get("eventType"):
            return str(payload["eventType"])
    except (json.JSONDecodeError, TypeError, KeyError):
        pass
    return None


async def _read_sendbeacon_aep_hits(target_page, t0: float, t1: float) -> List[Dict]:
    """AEP /collect link-click payloads sent via navigator.sendBeacon (Blob bodies the network layer
    hides from Playwright), recovered from the in-page hook (services.audit_sendbeacon_hook) and shaped
    like the network-captured hits so the existing [t0, t1] window picks them up. Returns [] when the
    hook isn't installed. See docs/AEP-Interaction-Detection-Live-Findings-2026-06-30.md (Fix B)."""
    try:
        entries = await target_page.evaluate("() => window.__aepSendBeaconCapture || []")
    except Exception:
        return []
    if not isinstance(entries, list):
        return []
    hits: List[Dict] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        url = str(entry.get("url") or "")
        body = entry.get("body") or ""
        if not (url and body and is_aep_tracking_url(url)):
            continue
        ts_ms = entry.get("t")
        ts = (ts_ms / 1000.0) if isinstance(ts_ms, (int, float)) else time.time()
        if not (t0 <= ts <= t1):
            continue
        has_wi, name, link_url = _has_web_interaction_in_payload(body)
        d_name, d_url, lc_value, page_url = _extract_web_interaction_details_from_payload(body)
        event_type = _extract_event_type_from_payload(body)
        hits.append({
            "ts": ts,
            "url": url,
            "post_data": body,
            "has_web_interaction": has_wi,
            "link_name": d_name or name,
            "link_url": d_url or link_url,
            "link_clicks_value": lc_value,
            "page_url": page_url,
            "event_type": event_type,
            "via_sendbeacon": True,
        })
    return hits


def _drop_positively_rejected_aep_hits(
    hits: List[Dict],
    edge_status_by_url: Dict[str, int],
    audit_logger=None,
) -> List[Dict]:
    """Drop AEP hits whose every observed Edge receipt was a rejection (HTTP >= 400).

    Same non-degrading rule as beacon_capture.beacon_positively_rejected: no observed receipt for a
    URL (fire-and-forget sendBeacon, late response) never disqualifies a hit; only a positively-read
    rejection does — so a CTA click whose beacon Adobe refused stops counting as tracked. Gated by
    AEP_HEAL_EDGE_VALIDATION (default ON)."""
    if not hits or not edge_status_by_url:
        return hits
    try:
        from env_defaults import env_aep_edge_validation_enabled

        if not env_aep_edge_validation_enabled():
            return hits
    except Exception:
        return hits
    kept: List[Dict] = []
    dropped = 0
    for hit in hits:
        status = edge_status_by_url.get(str(hit.get("url") or ""))
        if status is not None and status >= 400:
            dropped += 1
            continue
        kept.append(hit)
    if dropped and audit_logger:
        audit_logger.info(
            f"AEP CTA: ignored {dropped} beacon(s) whose Edge response was a rejection (HTTP >= 400)"
        )
    return kept


def _should_skip_repeat_failure(
    label_key: str,
    last_failed_label: str,
    consecutive_failures: int,
    threshold: int = 2,
) -> bool:
    """Fix 1 (2026-07-03): True when a candidate's label has already failed
    ``threshold`` times in a row - clicking it again will almost certainly waste
    another timeout cycle (seen live: troweprice country picker)."""
    return bool(label_key) and label_key == last_failed_label and consecutive_failures >= threshold


async def run_cta_tracking_analysis_with_page(
    url: str,
    page,
    audit_logger=None,
    *,
    include_nav_ctas: bool = False,
    prescriptive_mode: bool = False,
    platform: str = "aep_websdk",
    session=None,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
    cta_filter_keys: Optional[List[str]] = None,
    max_ctas: Optional[int] = None,
) -> Dict[str, Any]:
    """AEP Web SDK: use existing page, listen for /interact|/ee, click buttons, check web.webInteraction in XDM.

    ``max_ctas`` bounds how many discovered CTAs are clicked (Fix 2). Default None reads
    ``AUDIT_MAX_AEP_CTA_CLICKS`` (``DEFAULT_MAX_AEP_CTA_CLICKS``); 0 disables the cap. Main-content
    CTAs are ordered first, so the cap keeps the important ones."""
    from core.interaction.probes.prescriptive_probe import enrich_aep_cta_scenario_prescriptive
    from core.contract.comparator import (
        GAP_EXIT_LINK,
        GAP_MISSING_FIELD,
        GAP_MISSING_TRACKING,
        GAP_WRONG_EVENT,
        build_cta_prescriptive_ui_details,
    )
    from core.interaction.detection_logger import get_run_for_logger

    detection_run = get_run_for_logger(audit_logger)

    EXPECTED_EVENT_TYPE = "web.webinteraction.linkClicks"
    captured = []
    SAME_PAGE_MODE = True
    PAGE_LOAD_WAIT_SECS = 5.0
    BUTTON_CLICK_WINDOW_SECS = 3.0
    # Fail fast on actionability, then force, then DOM click. Hero carousel CTAs
    # (e.g. xerabank "Open an Account") often hang Playwright at locator.nth(N) while
    # a real click / el.click() still fires alloy /ee linkClicks.
    CTA_CLICK_TIMEOUT_MS = 2500
    CTA_FORCE_CLICK_TIMEOUT_MS = 2500
    MAX_CTA_PROBES = 40

    def _is_aep_url(u: str) -> bool:
        # Fix C: strict Adobe Edge path match (services.aep_xdm_utils) — was a loose '/ee'/'/interact'
        # substring that also matched Google Ads / CloudFront / Glassbox / Adobe housekeeping.
        return is_aep_tracking_url(u)

    def _normalize_origin_path(raw_url: str) -> str:
        try:
            parsed = urlparse(raw_url or "")
            host = (parsed.hostname or "").lower()
            if host.startswith("www."):
                host = host[4:]
            path = parsed.path or "/"
            if path != "/" and path.endswith("/"):
                path = path[:-1]
            return f"{host}{path}"
        except Exception:
            return str(raw_url or "").strip().lower()

    def _anchor_navigates_document(href: str) -> bool:
        if not (href or "").strip():
            return False
        low = href.strip().lower()
        if low.startswith("#"):
            return False
        if low.startswith("javascript:") or low.startswith("mailto:") or low.startswith("tel:"):
            return False
        return True

    def _resolve_context_from_page():
        ctx = getattr(page, "context", None)
        if callable(ctx):
            try:
                return ctx()
            except Exception:
                return None
        return ctx

    async def _pause_page_carousels() -> None:
        """Stop autoplay so hero CTAs stay on the active slide during the click."""
        try:
            await page.evaluate(
                """() => {
                  document.querySelectorAll('.swiper').forEach((el) => {
                    try {
                      if (el.swiper && el.swiper.autoplay && el.swiper.autoplay.stop) {
                        el.swiper.autoplay.stop();
                      }
                    } catch (e) {}
                  });
                  if (window.jQuery) {
                    try {
                      window.jQuery('.slick-slider').slick('slickPause');
                    } catch (e) {}
                  }
                  document.querySelectorAll(
                    '[data-carousel], [class*="carousel"], [class*="slider"]'
                  ).forEach((el) => {
                    try { el.style.setProperty('animation-play-state', 'paused'); } catch (e) {}
                  });
                }"""
            )
        except Exception:
            pass

    async def _reveal_cta_in_carousel(btn) -> None:
        """Activate the slide that owns this CTA so Playwright (and humans) can click it."""
        try:
            await btn.evaluate(
                """(el) => {
                  const slide = el.closest(
                    '.swiper-slide, .slick-slide, [data-swiper-slide-index], [data-slick-index], '
                    + '.carousel-item, [class*="carousel-item"], [class*="slide"]'
                  );
                  if (slide) {
                    const swiperHost = slide.closest('.swiper');
                    const swiper = swiperHost && swiperHost.swiper;
                    if (swiper && typeof swiper.slideTo === 'function') {
                      try { if (swiper.autoplay && swiper.autoplay.stop) swiper.autoplay.stop(); } catch (e) {}
                      let idx = Number(slide.getAttribute('data-swiper-slide-index'));
                      if (!(idx >= 0) && slide.parentElement) {
                        idx = Array.prototype.indexOf.call(slide.parentElement.children, slide);
                      }
                      if (idx >= 0) swiper.slideTo(idx, 0);
                    }
                    const slickHost = slide.closest('.slick-slider');
                    if (slickHost && window.jQuery) {
                      try {
                        const $ = window.jQuery;
                        const idx = Number(slide.getAttribute('data-slick-index'));
                        if (idx >= 0) $(slickHost).slick('slickGoTo', idx, true);
                      } catch (e) {}
                    }
                    try {
                      slide.classList.add('active', 'is-active', 'swiper-slide-active');
                      if (slide.parentElement) {
                        Array.from(slide.parentElement.children).forEach((sib) => {
                          if (sib !== slide) {
                            sib.classList.remove('active', 'is-active', 'swiper-slide-active');
                          }
                        });
                      }
                    } catch (e) {}
                    try {
                      const parent = slide.parentElement;
                      if (parent) {
                        parent.scrollLeft = Math.max(
                          0,
                          slide.offsetLeft - (parent.clientWidth - slide.clientWidth) / 2
                        );
                      }
                    } catch (e) {}
                    slide.scrollIntoView({block: 'center', inline: 'nearest'});
                  }
                  el.scrollIntoView({block: 'center', inline: 'nearest'});
                }"""
            )
        except Exception:
            try:
                await btn.evaluate(
                    "el => el.scrollIntoView({block: 'center', inline: 'nearest'})"
                )
            except Exception:
                pass

    async def _js_dom_click(target, preferred_label: str = "") -> None:
        """Fire a real DOM click — bypasses Playwright actionability (carousel overlays)."""
        label = str(preferred_label or "").strip()
        # Prefer clicking by visible text so we don't depend on a stale nth(N) locator.
        if label:
            clicked = await page.evaluate(
                """(want) => {
                  const norm = (s) => String(s || '').replace(/\\s+/g, ' ').trim().toLowerCase();
                  const wantN = norm(want);
                  if (!wantN) return false;
                  const nodes = Array.from(
                    document.querySelectorAll('a, button, [role="button"], [role="link"]')
                  );
                  const nameOf = (node) => norm(
                    node.getAttribute('aria-label')
                    || node.innerText
                    || node.textContent
                    || ''
                  );
                  let el = nodes.find((node) => nameOf(node) === wantN);
                  if (!el && wantN.length >= 8) {
                    el = nodes.find((node) => nameOf(node).includes(wantN));
                  }
                  if (!el) return false;
                  try {
                    el.scrollIntoView({block: 'center', inline: 'nearest'});
                  } catch (e) {}
                  el.click();
                  return true;
                }""",
                label,
            )
            if clicked:
                return
        await target.evaluate(
            """(el) => {
              try { el.scrollIntoView({block: 'center', inline: 'nearest'}); } catch (e) {}
              const owner = (el.closest && el.closest('a,button,[role="button"],[role="link"]')) || el;
              owner.click();
            }"""
        )

    async def _click_cta_same_page(btn, context_obj, preferred_label: str = ""):
        errors: List[str] = []
        popup_page = None
        navigated = False
        try:
            meta = await btn.evaluate(
                """
                (el) => {
                  const tag = (el.tagName || '').toLowerCase();
                  const href = String(el.getAttribute('href') || el.href || '').trim();
                  const target = String(el.getAttribute('target') || '').trim().toLowerCase();
                  return { tag, href, target };
                }
                """
            )
        except Exception:
            meta = {"tag": "", "href": "", "target": ""}

        tag = str(meta.get("tag") or "")
        href = str(meta.get("href") or "")
        target = str(meta.get("target") or "")

        async def _after_click_navigate(before_url: str) -> bool:
            await asyncio.sleep(1.0)
            after_url = ""
            try:
                after_url = page.url or ""
            except Exception:
                after_url = ""
            if before_url and after_url and after_url != before_url:
                await page.goto(before_url, wait_until="domcontentloaded", timeout=30000)
                # Absorb the restore's page-view beacon so it can't land in the next CTA window.
                await asyncio.sleep(2.5)
                return True
            return False

        async def _try_playwright_click(*, force: bool, timeout_ms: int) -> None:
            await _reveal_cta_in_carousel(btn)
            await asyncio.sleep(0.2)
            await btn.click(timeout=timeout_ms, force=force)

        if SAME_PAGE_MODE and tag == "a" and _anchor_navigates_document(href) and context_obj is not None:
            aep_real_nav_click = str(platform or "").strip().lower() == "aep_websdk"
            if not aep_real_nav_click:
                try:
                    if target == "_blank":
                        async with context_obj.expect_page(timeout=10000) as new_page_event:
                            await _try_playwright_click(
                                force=False, timeout_ms=CTA_CLICK_TIMEOUT_MS
                            )
                    else:
                        async with context_obj.expect_page(timeout=10000) as new_page_event:
                            await btn.click(
                                timeout=CTA_CLICK_TIMEOUT_MS, modifiers=["Control"]
                            )
                    popup_page = await new_page_event.value
                    return True, errors, popup_page, True
                except Exception as e:
                    errors.append(f"same_page_new_tab_failed: {e}")
            # AEP: real same-tab navigation click (not Ctrl+new-tab). Playwright often fails
            # actionability on partially covered hero CTAs — finish with a DOM el.click() so
            # alloy still emits the linkClicks /ee beacon the audit needs to score.
            attempts = (
                ("click", False, CTA_CLICK_TIMEOUT_MS),
                ("force_click", True, CTA_FORCE_CLICK_TIMEOUT_MS),
                ("js_click", None, 0),
            )
            for kind, force, timeout_ms in attempts:
                try:
                    before_url = ""
                    try:
                        before_url = page.url or ""
                    except Exception:
                        before_url = ""
                    if kind == "js_click":
                        await _reveal_cta_in_carousel(btn)
                        await asyncio.sleep(0.15)
                        await _js_dom_click(btn, preferred_label=preferred_label)
                    else:
                        await _try_playwright_click(force=bool(force), timeout_ms=timeout_ms)
                    navigated = await _after_click_navigate(before_url)
                    return True, errors, None, navigated
                except Exception as e2:
                    errors.append(f"{kind}_failed: {e2}")
            return False, errors, None, False

        for force in (False, True):
            try:
                try:
                    before_click_url = page.url or ""
                except Exception:
                    before_click_url = ""
                await _try_playwright_click(
                    force=force,
                    timeout_ms=CTA_FORCE_CLICK_TIMEOUT_MS if force else CTA_CLICK_TIMEOUT_MS,
                )
                try:
                    after_click_url = page.url or ""
                except Exception:
                    after_click_url = ""
                if (
                    before_click_url
                    and after_click_url
                    and after_click_url != before_click_url
                ):
                    navigated = True
                return True, errors, None, navigated
            except Exception as e:
                errors.append(f"click_failed{'_force' if force else ''}: {e}")
        try:
            before_url = ""
            try:
                before_url = page.url or ""
            except Exception:
                before_url = ""
            await _reveal_cta_in_carousel(btn)
            await _js_dom_click(btn, preferred_label=preferred_label)
            if before_url:
                navigated = await _after_click_navigate(before_url)
            return True, errors, None, navigated
        except Exception as e:
            errors.append(f"js_click_failed: {e}")
        return False, errors, None, False

    async def _restore_page_after_cta_click(landing_url: str) -> None:
        """Return to the audited URL after a CTA navigates away so remaining CTAs can be probed."""
        try:
            current = page.url or ""
        except Exception:
            return
        if _normalize_origin_path(current) == _normalize_origin_path(landing_url):
            return
        try:
            if audit_logger:
                audit_logger.info(
                    "AEP CTA: restoring page after navigation (%s -> %s)",
                    current[:120],
                    landing_url[:120],
                )
            await page.goto(landing_url, wait_until="domcontentloaded", timeout=60000)
            await handle_cookie_consent(page)
            await asyncio.sleep(1.5)
        except Exception as exc:
            if audit_logger:
                audit_logger.info(f"AEP CTA: page restore warning: {exc}")

    async def on_request(req):
        if req.method != "POST" or not _is_aep_url(req.url):
            return
        # req.post_data decodes the body as UTF-8 and can raise UnicodeDecodeError on a gzip/binary
        # body; guard so it can't crash this swallowed-exception listener and drop an AEP click beacon.
        try:
            post_data = req.post_data
        except Exception:
            post_data = None
        has_wi, name, link_url = _has_web_interaction_in_payload(post_data)
        d_name, d_url, lc_value, page_url = _extract_web_interaction_details_from_payload(post_data)
        event_type = _extract_event_type_from_payload(post_data)
        captured.append({
            "ts": time.time(),
            "url": req.url,
            "post_data": post_data or "",
            "has_web_interaction": has_wi,
            "link_name": d_name or name,
            "link_url": d_url or link_url,
            "link_clicks_value": lc_value,
            "page_url": page_url,
            "event_type": event_type,
        })

    # Best (lowest) observed Edge response status per beacon URL — the delivery receipt used by
    # _drop_positively_rejected_aep_hits (a beacon Adobe refused must not count as tracked).
    edge_status_by_url: Dict[str, int] = {}

    def on_response(resp) -> None:
        try:
            resp_url = str(getattr(resp, "url", "") or "")
            if not resp_url or not _is_aep_url(resp_url):
                return
            status = int(getattr(resp, "status", None) or 0)
        except Exception:
            return
        if status <= 0:
            return
        prev = edge_status_by_url.get(resp_url)
        if prev is None or status < prev:
            edge_status_by_url[resp_url] = status

    try:
        if audit_logger:
            audit_logger.info(f"Starting AEP CTA tracking for {url}")
        page_context = _resolve_context_from_page()
        request_target = page_context or page
        request_target.on("request", on_request)
        try:
            request_target.on("response", on_response)
        except Exception:
            pass
        if not url.startswith((SCHEME_HTTP, SCHEME_HTTPS)):
            url = SCHEME_HTTPS + url
        requested_url = url
        requested_key = _normalize_origin_path(requested_url)

        current_url = ""
        try:
            current_url = page.url or ""
        except Exception:
            current_url = ""

        # Force the page to the requested URL when this shared page is on another route.
        if _normalize_origin_path(current_url) != requested_key:
            if audit_logger:
                audit_logger.info(f"AEP CTA: navigating to requested URL before CTA checks: {requested_url}")
            await page.goto(requested_url, wait_until="domcontentloaded", timeout=60000)
            try:
                await page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                pass

        await handle_cookie_consent(page)
        await asyncio.sleep(PAGE_LOAD_WAIT_SECS)

        landed_url = ""
        try:
            landed_url = page.url or ""
        except Exception:
            landed_url = ""
        requested_url_matched_landed_url = _normalize_origin_path(landed_url) == requested_key
        if audit_logger:
            audit_logger.info(
                f"AEP CTA URL verification: requested={requested_url} landed={landed_url or 'unknown'} matched={requested_url_matched_landed_url}"
            )

        if audit_logger:
            audit_logger.info(f"Page load wait: {PAGE_LOAD_WAIT_SECS}s, button window: {BUTTON_CLICK_WINDOW_SECS}s")

        packed_button_entries, matched_by_subtype = await collect_merged_cta_button_entries(
            page,
            interaction_inventory=interaction_inventory,
            include_nav_ctas=include_nav_ctas,
            audit_logger=audit_logger,
            url=url,
            cta_filter_keys=cta_filter_keys,
            max_entries=MAX_CTA_PROBES,
        )
        await _pause_page_carousels()
        _cta_cap = _env_max_aep_cta_clicks() if max_ctas is None else max_ctas
        packed_button_entries = _apply_cta_cap(packed_button_entries, _cta_cap, audit_logger)
        successful = 0
        with_payload = 0
        scenarios = []

        if not packed_button_entries:
            if audit_logger:
                audit_logger.warning("AEP CTA: no clickable button/link candidates found")
            return {
                "cta_scenarios": [
                    {
                        "scenario_id": "aep_cta_no_candidates",
                        "scenario_title": "AEP Button Click",
                        "status": "FAIL",
                        "details": "No clickable CTA candidates found on page",
                        "recommendation": "Ensure buttons/links are visible and in the DOM for click tracking validation.",
                        "interaction_filter_key": "button_click",
                        "source_url": requested_url,
                        "evidence": [f"requested_url={requested_url}"],
                    }
                ],
                "total_interactions": 0,
                "successful_interactions": 0,
                "failed_interactions": 0,
                "tracking_calls_with_link_params": 0,
                "requested_url": requested_url,
                "landed_url": landed_url,
                "requested_url_matched_landed_url": requested_url_matched_landed_url,
            }

        async def _get_clean_cta_label(el) -> str:
            """
            Align backend CTA naming with aepaudit.py:
            - strip '(opens in a new tab)' (tolerate newlines/extra spaces)
            - collapse whitespace
            - fall back to aria-label/title/img alt/href-derived label
            - for card-style buttons, prefer short action text (e.g. View Profile)
            """
            try:
                cta_ctx = await read_cta_context_fields(el)
                action_label = str(cta_ctx.get("action_label") or "").strip()
                if action_label:
                    return action_label[:120]
                info = await el.evaluate(
                    """
                    (node) => {
                      const normalize = (s) =>
                        String(s || "")
                          .replace(/\\(\\s*opens\\s+in\\s+a\\s+new\\s+tab\\s*\\)/gi, "")
                          .replace(/\\s+/g, " ")
                          .trim();

                      const txt = normalize((node.innerText || node.textContent || "").trim());
                      const aria = normalize(node.getAttribute("aria-label") || "");
                      const title = normalize(node.getAttribute("title") || "");
                      const href = String(node.href || "").trim();

                      const img = node.querySelector && node.querySelector("img[alt]");
                      const imgAlt = img ? normalize(img.getAttribute("alt") || "") : "";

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
                      return { label };
                    }
                    """
                )
                label = (info or {}).get("label") or CTA_2
                return str(label)[:120]
            except Exception:
                return CTA_2

        async def _dismiss_open_overlay(reason: str) -> None:
            # Fix 2 (2026-07-03): a clicked CTA can open a modal (seen live: troweprice
            # "Change Site" country picker) that swallows every later candidate's click.
            # Close it before moving on. Cheap when no popup is open (one JS check).
            try:
                if await check_popup_exists(page):
                    closed, method = await escape_popup(page)
                    if closed:
                        if audit_logger:
                            audit_logger.info(f"AEP CTA: dismissed overlay via {method} ({reason})")
                        if detection_run is not None:
                            detection_run.detail_line(f"Overlay dismissed via {method} ({reason})")
            except Exception:
                pass

        # Fix 1 (2026-07-03): stop repeating identical failures. Once the same label has
        # failed twice in a row, later candidates with that exact label are skipped
        # (seen live: troweprice country picker - 14 "English" links x ~9s of timeouts each).
        skipped_repeat_labels: Dict[str, int] = {}
        last_failed_label = ""
        consecutive_same_label_failures = 0

        from core.interaction.element_selector import build_element_selector

        for i, packed_entry in enumerate(packed_button_entries):
            btn, inv_item = _unpack_cta_button_entry(packed_entry)
            filter_key = "button_click"
            element_metadata: Dict[str, Any] = {}
            if isinstance(inv_item, dict):
                filter_key = (
                    str(inv_item.get("interaction_filter_key") or "button_click").strip()
                    or "button_click"
                )
                raw_meta = inv_item.get("element_metadata")
                if isinstance(raw_meta, dict):
                    element_metadata = dict(raw_meta)
            try:
                t0 = time.time()
                btn_selector_info: Dict[str, Any] = {}
                btn_label = await _get_clean_cta_label(btn)
                # Skip tel:/WhatsApp — specialized probes own those rows (avoids duplicate
                # Text link click + Click to phone/WhatsApp for the same control).
                try:
                    btn_href = str(element_metadata.get("href") or "") or await _locator_href(btn)
                except Exception:
                    btn_href = ""
                if specialized_exit_link_filter_key(btn_href):
                    if audit_logger:
                        audit_logger.info(
                            f"AEP CTA button {i+1} skipped: exit-link '{btn_label}' "
                            f"(owned by phone/whatsapp probe)"
                        )
                    continue
                # Modal / dialog openers are owned by popup_overlay_probe — probing them as
                # card_click / button_click duplicates the same View Profile / Apply Now row.
                try:
                    from core.interaction.probes.popup_overlay_probe import (
                        looks_like_popup_modal_opener,
                    )

                    btn_cls = ""
                    btn_tag = ""
                    btn_attrs: Dict[str, str] = {}
                    try:
                        facts = await btn.evaluate(
                            """(el) => ({
                              tag: (el.tagName || '').toLowerCase(),
                              cls: String(el.className || ''),
                              leader: el.getAttribute('data-leader-id') ||
                                ((el.closest && el.closest('[data-leader-id]'))
                                  ? el.closest('[data-leader-id]').getAttribute('data-leader-id')
                                  : '') || '',
                              product: el.getAttribute('data-product') || '',
                              applyModal: el.getAttribute('data-apply-modal') || '',
                              modal: el.getAttribute('data-modal') || '',
                              popup: el.getAttribute('data-popup') || '',
                              bsToggle: el.getAttribute('data-bs-toggle') || '',
                              toggle: el.getAttribute('data-toggle') || '',
                            })"""
                        ) or {}
                        btn_cls = str(facts.get("cls") or "")
                        btn_tag = str(facts.get("tag") or "")
                        btn_attrs = {
                            "data-leader-id": str(facts.get("leader") or ""),
                            "data-product": str(facts.get("product") or ""),
                            "data-apply-modal": str(facts.get("applyModal") or ""),
                            "data-modal": str(facts.get("modal") or ""),
                            "data-popup": str(facts.get("popup") or ""),
                            "data-bs-toggle": str(facts.get("bsToggle") or ""),
                            "data-toggle": str(facts.get("toggle") or ""),
                        }
                    except Exception:
                        btn_cls = str(element_metadata.get("class") or "")
                        btn_tag = str(element_metadata.get("tag") or "")
                    section_for_check = str(
                        element_metadata.get("section_heading")
                        or element_metadata.get("nearest_heading")
                        or ""
                    )
                    if looks_like_popup_modal_opener(
                        label=f"{btn_label} {section_for_check}".strip(),
                        class_name=btn_cls,
                        attrs=btn_attrs,
                        tag=btn_tag,
                    ):
                        if audit_logger:
                            audit_logger.info(
                                f"AEP CTA button {i+1} skipped: popup/modal opener "
                                f"'{btn_label}' (owned by popup probe)"
                            )
                        continue
                except Exception:
                    pass
                label_key = btn_label.strip().lower()
                if _should_skip_repeat_failure(
                    label_key, last_failed_label, consecutive_same_label_failures
                ):
                    skipped_repeat_labels[label_key] = skipped_repeat_labels.get(label_key, 0) + 1
                    if audit_logger:
                        audit_logger.info(
                            f"AEP CTA button {i+1} skipped: label '{btn_label}' already failed "
                            f"{consecutive_same_label_failures} times in a row"
                        )
                    if detection_run is not None:
                        detection_run.interaction_attempt(
                            url=url,
                            stage="cta_tracking",
                            action="click",
                            label=btn_label,
                            index=i + 1,
                            outcome="skipped",
                            note=(
                                f"identical label already failed "
                                f"{consecutive_same_label_failures}x in a row"
                            ),
                            interaction_type=filter_key,
                        )
                    continue
                # Per-bulb address (Phase 1, 2026-07-05): capture the element's durable CSS
                # selector BEFORE the click — a navigating click can detach the handle. Rows
                # without one heal grouped (shared rule) instead of per-element.
                btn_selector_info = await build_element_selector(btn)
                captured.clear()
                # Prefer a quick JS scroll + visibility check over an 8s Playwright timeout on
                # hidden overlay/toast buttons (multi-interaction AEP audits).
                try:
                    await btn.evaluate(
                        "el => el.scrollIntoView({block: 'center', inline: 'nearest'})"
                    )
                except Exception:
                    pass
                await asyncio.sleep(0.3)
                try:
                    if not await btn.is_visible(timeout=1500):
                        if detection_run is not None:
                            detection_run.interaction_attempt(
                                url=url,
                                stage="cta_tracking",
                                action="click",
                                label=btn_label,
                                index=i + 1,
                                outcome="skipped",
                                note="element not visible after scroll — skipped (not a fail)",
                                interaction_type=filter_key,
                            )
                        if audit_logger:
                            audit_logger.info(
                                f"AEP CTA button {i+1} skipped: not visible ('{btn_label}')"
                            )
                        continue
                except Exception:
                    if detection_run is not None:
                        detection_run.interaction_attempt(
                            url=url,
                            stage="cta_tracking",
                            action="click",
                            label=btn_label,
                            index=i + 1,
                            outcome="skipped",
                            note="visibility check failed — skipped (not a fail)",
                            interaction_type=filter_key,
                        )
                    continue
                try:
                    await btn.scroll_into_view_if_needed(timeout=CTA_CLICK_TIMEOUT_MS)
                except Exception:
                    pass
                await asyncio.sleep(0.4)
                btn_label = await _get_clean_cta_label(btn)
                cta_ctx = await read_cta_context_fields(btn)
                element_metadata = merge_cta_element_metadata(
                    element_metadata,
                    label=btn_label,
                    section_heading=cta_ctx.get("section_heading", ""),
                    placement_id=cta_ctx.get("placement_id", ""),
                )
                if btn_label:
                    element_metadata["action_label"] = btn_label
                await _pause_page_carousels()
                clicked, click_errors, popup_page, click_navigated = await _click_cta_same_page(
                    btn, page_context, preferred_label=btn_label
                )
                if popup_page:
                    click_navigated = True
                if audit_logger:
                    for err in click_errors:
                        audit_logger.info(f"AEP CTA button {i+1} click warning: {err}")
                if not clicked:
                    if label_key and label_key == last_failed_label:
                        consecutive_same_label_failures += 1
                    else:
                        last_failed_label = label_key
                        consecutive_same_label_failures = 1
                    scenarios.append(
                        {
                            "scenario_id": f"aep_cta_{i+1}",
                            "scenario_title": f"AEP Button Click - {btn_label}",
                            "status": "FAIL",
                            "evidence": prepend_cta_metadata_evidence(
                                [
                                    f"requested_url={requested_url}",
                                    f"landed_url={landed_url or 'N/A'}",
                                ],
                                label=btn_label,
                                section_heading=cta_ctx.get("section_heading", ""),
                                placement_label=cta_ctx.get("placement_label", ""),
                            ),
                            "ui_details": build_cta_prescriptive_ui_details(
                                status="FAIL",
                                label=btn_label,
                                section=cta_ctx.get("section_heading", ""),
                                click_failed=True,
                                platform=platform,
                            ),
                            "details": (
                                "Could not simulate CTA click: "
                                + ("; ".join(click_errors) if click_errors else "click_failed")
                            ),
                            "recommendation": "Ensure the CTA is visible, enabled, and clickable in the audit browser.",
                            "interaction_filter_key": filter_key,
                            "element_metadata": element_metadata,
                            "source_url": requested_url,
                        }
                    )
                    if detection_run is not None:
                        detection_run.interaction_attempt(
                            url=url,
                            stage="cta_tracking",
                            action="click",
                            label=btn_label,
                            index=i + 1,
                            outcome="failed",
                            duration_s=max(0.0, time.time() - t0),
                            selector=btn_selector_info.get("selector"),
                            tracking=None,
                            note="; ".join(click_errors) if click_errors else "click_failed",
                            interaction_type=filter_key,
                        )
                    await _dismiss_open_overlay(f"after failed click {i+1}")
                    continue
                last_failed_label = ""
                consecutive_same_label_failures = 0
                await asyncio.sleep(BUTTON_CLICK_WINDOW_SECS)
                t1 = time.time()
                if popup_page:
                    try:
                        await popup_page.close()
                    except Exception as e:
                        if audit_logger:
                            audit_logger.info(f"AEP CTA button {i+1} popup close warning: {e}")
                await _restore_page_after_cta_click(landed_url or requested_url)
                # Recover sendBeacon /collect link-clicks (Blob bodies the network listener can't read)
                # so a CTA tracked only via sendBeacon isn't a false negative. Shaped like network hits
                # and time-windowed, so the filter below treats them identically.
                captured.extend(await _read_sendbeacon_aep_hits(page, t0, t1))
                raw_window_hits = [c for c in captured if t0 <= c["ts"] <= t1]
                hits = list(raw_window_hits)
                # Keep only beacons that positively carry link-click XDM. Page-view-only payloads
                # (web.webPageDetails.pageView — common when a CTA navigates and alloy flushes a
                # destination page-view into the click window, e.g. Luma demo) must not count.
                from core.platform.aep_websdk.xdm_utils import (
                    aep_hits_have_page_view_evidence,
                    aep_post_data_is_link_click_evidence,
                    dedupe_aep_hits_by_payload,
                    describe_aep_cta_miss_reason,
                    enrich_aep_cta_hits_link_click_fields,
                )

                raw_window_hits = dedupe_aep_hits_by_payload(raw_window_hits)
                hits = [
                    h for h in hits
                    if aep_post_data_is_link_click_evidence(str(h.get("post_data") or ""))
                ]
                hits = enrich_aep_cta_hits_link_click_fields(hits)
                hits = dedupe_aep_hits_by_payload(hits)
                hits = _drop_positively_rejected_aep_hits(hits, edge_status_by_url, audit_logger)
                has_call = len(hits) > 0
                has_wi = any(h.get("has_web_interaction") for h in hits)
                page_view_in_window = aep_hits_have_page_view_evidence(raw_window_hits)
                matched_event_type = any(
                    isinstance(h.get("event_type"), str)
                    and (h["event_type"] or "").strip().lower() == EXPECTED_EVENT_TYPE.lower()
                    for h in hits
                )
                matched_link_clicks_value_1 = any(h.get("link_clicks_value") == 1 for h in hits)
                if has_call:
                    successful += 1
                if has_wi:
                    with_payload += 1
                btn_info = await get_comprehensive_button_info(btn)
                # btn_label already resolved at the top of this iteration (Fix 1).
                # Evidence call: prefer expected eventType, else first call (matches aepaudit.py strategy)
                ev = {}
                if hits:
                    ev = next(
                        (h for h in hits if isinstance(h.get("event_type"), str) and (h["event_type"] or "").strip().lower() == EXPECTED_EVENT_TYPE.lower()),
                        hits[0],
                    )
                evidence = []
                if ev:
                    evidence = [
                        f"requested_url={requested_url}",
                        f"landed_url={landed_url or 'N/A'}",
                        f"expected_event_type={EXPECTED_EVENT_TYPE}",
                        f"eventType={ev.get('event_type') or 'N/A'}",
                        f"linkClicks.value={ev.get('link_clicks_value') if ev.get('link_clicks_value') is not None else 'N/A'}",
                        f"linkName={ev.get('link_name') or 'N/A'}",
                        f"linkUrl={ev.get('link_url') or 'N/A'}",
                    ]
                else:
                    evidence = [
                        f"requested_url={requested_url}",
                        f"landed_url={landed_url or 'N/A'}",
                    ]
                evidence = prepend_cta_metadata_evidence(
                    evidence,
                    label=btn_label,
                    section_heading=cta_ctx.get("section_heading", ""),
                    placement_label=cta_ctx.get("placement_label", ""),
                )
                # Status aligned to aepaudit.py signals:
                # - Must have /interact|/ee call in click window
                # - eventType must match web.webinteraction.linkClicks
                # - linkClicks.value should be 1
                # - web.webInteraction context should exist (name/URL)
                if not has_call:
                    if not click_navigated and page_view_in_window:
                        status = "WARN"
                        details = (
                            "Page-view Edge call fired on a non-navigating CTA click without "
                            "link-click XDM — wrongly tracked (expected web.webinteraction.linkClicks)."
                        )
                        recommendation = (
                            "Do not fire page-view sendEvent on in-page CTA clicks; use "
                            "eventType=web.webinteraction.linkClicks with linkClicks.value=1."
                        )
                    else:
                        status = "FAIL"
                        details = describe_aep_cta_miss_reason(raw_window_hits)
                        recommendation = "Implement AEP sendEvent with eventType=web.webinteraction.linkClicks and web.webInteraction.linkClicks.value=1 on CTA clicks."
                elif matched_link_clicks_value_1 and matched_event_type:
                    status = "PASS"
                    details = "Captured link-click XDM in /interact|/ee payload (web.webinteraction.linkClicks, linkClicks.value=1)"
                    recommendation = "CTA click tracking looks correct."
                    # Automatic Alloy exit (type=exit) only → Mis-Track, not Accurate.
                    link_types = {
                        str(h.get("link_type") or "").strip().lower()
                        for h in hits
                        if str(h.get("link_type") or "").strip()
                    }
                    if "exit" in link_types and not link_types.intersection({"other", "download"}):
                        status = "WARN"
                        details = (
                            "Exit-link XDM fired (webInteraction.type=exit) — mistracked; "
                            "expected intentional linkClicks with type=other"
                        )
                        recommendation = (
                            "Replace automatic webInteraction.type=exit with intentional "
                            "linkClicks using type=other for this interaction"
                        )
                elif matched_link_clicks_value_1 or matched_event_type:
                    status = "WARN"
                    if matched_event_type and not matched_link_clicks_value_1:
                        details = "link-click eventType present but linkClicks.value is missing or not 1"
                        recommendation = "Set web.webInteraction.linkClicks.value=1 for linkClicks events."
                    else:
                        details = "linkClicks.value=1 present but eventType is not web.webinteraction.linkClicks"
                        recommendation = f"Ensure CTA clicks fire eventType={EXPECTED_EVENT_TYPE}."
                else:
                    status = "WARN"
                    details = "Edge payload carried link-click hints but required link-click fields were incomplete"
                    recommendation = f"Ensure CTA clicks fire eventType={EXPECTED_EVENT_TYPE} with web.webInteraction.linkClicks.value=1."
                if not requested_url_matched_landed_url and status == "PASS":
                    status = "WARN"
                    details = (
                        f"{details}. URL mismatch detected: requested '{requested_url}', landed '{landed_url or 'N/A'}'."
                    )
                    recommendation = (
                        "Confirm this page resolves to the intended route before validating CTA tracking."
                    )
                ui_details = build_cta_prescriptive_ui_details(
                    status=status,
                    gap_code=(
                        GAP_WRONG_EVENT
                        if not has_call and not click_navigated and page_view_in_window
                        else GAP_MISSING_TRACKING
                        if not has_call
                        else GAP_EXIT_LINK
                        if status == "WARN"
                        and "type=exit" in str(details or "").lower()
                        else GAP_WRONG_EVENT
                        if has_wi and not matched_event_type
                        else GAP_MISSING_FIELD
                        if not matched_link_clicks_value_1 or not has_wi
                        else None
                    ),
                    label=btn_label,
                    section=cta_ctx.get("section_heading", ""),
                    platform=platform,
                )
                # Per-subtype attribution: use the discovery item's classified key (button_click /
                # text_link / logo_home / card_click / hero_banner / popup) so each click family gets
                # its own verdict — previously every row was hardcoded "cta", which made a scoped
                # audit (e.g. button_click only) drop every AEP CTA row as out-of-scope and report
                # nothing. Falls back through the registry resolver, label keywords, and the element
                # tag; a scoped audit remaps to the in-scope click-family key when the element
                # plausibly matches. enrich (prescriptive mode) may still overwrite with its own
                # refinement; the taxonomy merge preserves non-null keys.
                try:
                    btn_tag_role = await btn.evaluate(
                        """(el) => {
                            const cardRe = /(^|[\\s_-])(card|tile)(s)?($|[\\s_-])/i;
                            let cardShaped = false;
                            let node = el;
                            for (let i = 0; node && i < 4; i++) {
                                const tag = (node.tagName || '').toLowerCase();
                                const cls = String(node.className || '');
                                if (tag === 'article' || cardRe.test(cls)) { cardShaped = true; break; }
                                node = node.parentElement;
                            }
                            return {tag: (el.tagName || '').toLowerCase(),
                                    role: String((el.getAttribute && el.getAttribute('role')) || ''),
                                    card: cardShaped};
                        }"""
                    ) or {}
                except Exception:
                    btn_tag_role = {}
                subtype_key = _aep_cta_subtype_key(
                    inv_item,
                    label=btn_label,
                    tag=str(btn_tag_role.get("tag") or ""),
                    role=str(btn_tag_role.get("role") or ""),
                    scoped_keys=cta_filter_keys,
                    card_shaped=bool(btn_tag_role.get("card")),
                )
                # Keep row metadata to NON-classifying fields: the taxonomy merge prefers its own
                # resolver over the row key, so carrying placement_id/link_kind here would let it
                # override the scoped remap above.
                row_meta: Dict[str, Any] = dict(element_metadata)
                row_meta["control_label"] = btn_label
                # Live-captured selector wins (verified unique on the page at click time);
                # the discovery inventory's snapshot is only a fallback — it was observed
                # EMPTY on real audits (Phase 0 finding, 2026-07-05).
                if btn_selector_info.get("selector"):
                    row_meta["selector"] = btn_selector_info["selector"]
                    row_meta["selector_source"] = btn_selector_info.get("source", "")
                    row_meta["selector_unique"] = bool(btn_selector_info.get("unique"))
                if isinstance(inv_item, dict):
                    if inv_item.get("discovery_id"):
                        row_meta["discovery_id"] = inv_item.get("discovery_id")
                    inv_meta = inv_item.get("element_metadata") or {}
                    if inv_meta.get("section_heading") and not row_meta.get("section_heading"):
                        row_meta["section_heading"] = inv_meta["section_heading"]
                    inv_element = inv_item.get("element") or {}
                    if inv_element.get("selector") and not row_meta.get("selector"):
                        row_meta["selector"] = inv_element["selector"]
                        row_meta["selector_source"] = "inventory"
                scenario_row = {
                    "scenario_id": f"aep_cta_{i+1}",
                    "scenario_title": f"AEP Button Click - {btn_label}",
                    "interaction_filter_key": subtype_key,
                    "element_metadata": row_meta,
                    "status": status,
                    "evidence": evidence[:6],
                    "details": details,
                    "ui_details": ui_details,
                    "recommendation": recommendation,
                    "source_url": requested_url,
                    "debug": {
                        "aep_calls_in_window": len(hits),
                        "matched_event_type": matched_event_type,
                        "matched_link_clicks_value_1": matched_link_clicks_value_1,
                        "has_web_interaction": has_wi,
                    },
                }
                if prescriptive_mode:
                    scenario_row = enrich_aep_cta_scenario_prescriptive(
                        scenario_row,
                        label=btn_label,
                        aep_hits=hits,
                        href=str(ev.get("link_url") or ""),
                        platform=platform,
                        session=session,
                    )
                scenarios.append(scenario_row)
                if detection_run is not None:
                    detection_run.interaction_attempt(
                        url=url,
                        stage="cta_tracking",
                        action="click",
                        label=btn_label,
                        index=i + 1,
                        outcome="ok",
                        duration_s=t1 - t0,
                        selector=row_meta.get("selector"),
                        tracking=(
                            f"{len(hits)} AEP call(s), eventType={ev.get('event_type') or 'N/A'}, "
                            f"linkName={ev.get('link_name') or 'N/A'}, "
                            f"linkClicks.value={ev.get('link_clicks_value') if ev.get('link_clicks_value') is not None else 'N/A'}"
                            f" -> verdict {status}"
                            if hits
                            else f"NONE -> verdict {status}"
                        ),
                        note=details,
                        interaction_type=filter_key,
                    )
                await _dismiss_open_overlay(f"after click {i+1}")
            except Exception as e:
                logger.debug(f"AEP CTA click {i+1} failed: {e}")
                if audit_logger:
                    audit_logger.info(f"AEP CTA click {i+1} error: {e}")
                label = btn_label if btn_label else CTA_2
                cta_ctx: Dict[str, str] = {}
                try:
                    if not btn_label or btn_label == CTA_2:
                        label = await _get_clean_cta_label(btn)
                    cta_ctx = await read_cta_context_fields(btn)
                    element_metadata = merge_cta_element_metadata(
                        element_metadata,
                        label=label,
                        section_heading=cta_ctx.get("section_heading", ""),
                        placement_id=cta_ctx.get("placement_id", ""),
                    )
                    if label:
                        element_metadata["action_label"] = label
                except Exception:
                    pass
                if label_key and label_key == last_failed_label:
                    consecutive_same_label_failures += 1
                else:
                    last_failed_label = label_key
                    consecutive_same_label_failures = 1
                scenarios.append(
                    {
                        "scenario_id": f"aep_cta_{i+1}",
                        "scenario_title": f"AEP Button Click - {label}",
                        "status": "FAIL",
                        "evidence": prepend_cta_metadata_evidence(
                            [f"requested_url={requested_url}"],
                            label=label,
                            section_heading=cta_ctx.get("section_heading", ""),
                            placement_label=cta_ctx.get("placement_label", ""),
                        ),
                        "ui_details": build_cta_prescriptive_ui_details(
                            status="FAIL",
                            label=label,
                            section=cta_ctx.get("section_heading", ""),
                            click_failed=False,
                            platform=platform,
                        ),
                        "details": f"CTA probe error: {e}",
                        "recommendation": "Check AEP sendEvent for button clicks.",
                        "interaction_filter_key": filter_key,
                        "element_metadata": element_metadata,
                        "source_url": requested_url,
                    }
                )
                if detection_run is not None:
                    fail_selector = None
                    if isinstance(inv_item, dict):
                        fail_selector = (inv_item.get("element") or {}).get("selector")
                    detection_run.interaction_attempt(
                        url=url,
                        stage="cta_tracking",
                        action="click",
                        label=label,
                        index=i + 1,
                        outcome="failed",
                        duration_s=max(0.0, time.time() - t0),
                        selector=fail_selector,
                        tracking=None,
                        note=str(e),
                        interaction_type=filter_key,
                    )
                await _dismiss_open_overlay(f"after failed click {i+1}")
        try:
            request_target.off("request", on_request)
        except Exception:
            pass
        try:
            request_target.off("response", on_response)
        except Exception:
            pass
        if skipped_repeat_labels:
            skip_summary = ", ".join(
                f"'{k}' x{v}" for k, v in skipped_repeat_labels.items()
            )
            if audit_logger:
                audit_logger.info(
                    f"AEP CTA: skipped repeat-failing labels (Fix 1): {skip_summary}"
                )
            if detection_run is not None:
                detection_run.detail_line(
                    f"CTA repeat-failure skips: {skip_summary}"
                )
        failed = len(packed_button_entries) - successful
        # Suspicion signal (2026-07-03): the page loaded fine but EVERY clickable CTA
        # failed to register any tracking. On a real site at least some clicks land — a
        # clean sweep of failures usually means the site neutralizes automated clicks
        # (bot protection), so downstream "0 tracking" verdicts are unreliable, not proof
        # the site lacks tracking. Only flag when we actually tried a few (>=3).
        attempted_clicks = successful + failed
        if attempted_clicks >= 3 and successful == 0:
            suspicion = (
                f"Site likely blocks automated interaction: 0 of {attempted_clicks} CTA "
                "clicks registered any tracking (page loaded, but every click was "
                "neutralized). CTA results below are unreliable, not proof of missing tracking."
            )
            if audit_logger:
                audit_logger.warning(f"AEP CTA: {suspicion}")
            if detection_run is not None:
                detection_run.line(f"SUSPECTED INTERACTION BLOCK: {suspicion}")
        if audit_logger:
            audit_logger.info(f"AEP CTA: {successful} calls, {with_payload} with web.webInteraction, {failed} failed")
            from core.interaction.crawl_logging import log_cta_click_completion_crawls

            completion_map = matched_by_subtype or {"cta": len(packed_button_entries)}
            log_cta_click_completion_crawls(
                audit_logger,
                url=url,
                matched_by_subtype=completion_map,
                probed_count=len(scenarios),
            )
        return {
            "cta_scenarios": scenarios,
            "total_interactions": len(packed_button_entries),
            "successful_interactions": successful,
            "failed_interactions": failed,
            "tracking_calls_with_link_params": with_payload,
            "requested_url": requested_url,
            "landed_url": landed_url,
            "requested_url_matched_landed_url": requested_url_matched_landed_url,
        }
    except Exception as e:
        if audit_logger:
            audit_logger.error(f"AEP CTA tracking failed: {e}")
        logger.error(f"AEP CTA tracking failed: {e}")
        return {
            "cta_scenarios": [{"scenario_id": "aep_cta_error", "scenario_title": "AEP Button Click", "status": "FAIL", "details": str(e), "recommendation": "Check AEP sendEvent for button clicks", "interaction_filter_key": "button_click"}],
            "total_interactions": 0, "successful_interactions": 0, "tracking_calls_with_link_params": 0,
        }


def _extract_button_name(button_info: str) -> str:
    """
    Extract clean button name from button_info string
    Similar to the format used in cta.py reference
    """
    try:
        def _normalize_label(s: str) -> str:
            """
            Match aepaudit.py label cleanup:
            - strip '(opens in a new tab)' (case-insensitive)
            - collapse whitespace/newlines
            """
            import re

            s = str(s or "")
            s = re.sub(r"\(opens in a new tab\)", "", s, flags=re.IGNORECASE)
            s = re.sub(r"\s+", " ", s).strip()
            return s

        # Parse the button_info string to extract the main identifier
        # Format is typically: <tag> "text" pos=(x,y) or <tag> [attr="value"] pos=(x,y)
        
        # Look for quoted text first (most common case)
        import re
        quoted_match = re.search(r'"([^"]+)"', button_info)
        if quoted_match:
            cleaned = _normalize_label(quoted_match.group(1))
            if cleaned:
                return f'<{button_info.split()[0][1:-1]}> "{cleaned}"'
        
        # Look for aria-label
        aria_match = re.search(r'\[aria-label="([^"]+)"\]', button_info)
        if aria_match:
            cleaned = _normalize_label(aria_match.group(1))
            if cleaned:
                return f'<{button_info.split()[0][1:-1]}> [aria-label="{cleaned}"]'
        
        # Look for title attribute
        title_match = re.search(r'\[title="([^"]+)"\]', button_info)
        if title_match:
            cleaned = _normalize_label(title_match.group(1))
            if cleaned:
                return f'<{button_info.split()[0][1:-1]}> [title="{cleaned}"]'
        
        # Look for value attribute
        value_match = re.search(r'\[value="([^"]+)"\]', button_info)
        if value_match:
            cleaned = _normalize_label(value_match.group(1))
            if cleaned:
                return f'<{button_info.split()[0][1:-1]}> [value="{cleaned}"]'
        
        # Look for id attribute
        id_match = re.search(r'\[id="([^"]+)"\]', button_info)
        if id_match:
            cleaned = _normalize_label(id_match.group(1))
            if cleaned:
                return f'<{button_info.split()[0][1:-1]}> [id="{cleaned}"]'
        
        # Fallback to first part of button_info
        parts = button_info.split()
        if len(parts) >= 2:
            return _normalize_label(f'{parts[0]} {parts[1]}') or f'{parts[0]} {parts[1]}'
        
        return _normalize_label(button_info) or button_info
        
    except Exception:
        # If parsing fails, return the original string
        return button_info

def _cta_scenario_identity_and_metadata(
    worker_result: WorkerResult,
    *,
    index: int,
    button_name: str,
) -> Tuple[str, Dict[str, Any]]:
    """Build a stable per-element scenario id and the metadata needed by heal."""
    inventory_item = (
        worker_result.inventory_item
        if isinstance(worker_result.inventory_item, dict)
        else {}
    )
    inv_element = (
        dict(inventory_item.get("element") or {})
        if isinstance(inventory_item.get("element"), dict)
        else {}
    )
    inv_meta = (
        dict(inventory_item.get("element_metadata") or {})
        if isinstance(inventory_item.get("element_metadata"), dict)
        else {}
    )
    discovery_id = str(inventory_item.get("discovery_id") or "").strip()

    metadata = {**inv_element, **inv_meta}
    metadata["control_label"] = (
        button_name
        or metadata.get("control_label")
        or metadata.get("text")
        or f"Interaction {index}"
    )
    if discovery_id:
        metadata["discovery_id"] = discovery_id

    from core.interaction.element_selector import merge_live_selector_into_metadata

    metadata = merge_live_selector_into_metadata(
        metadata,
        selector_info=worker_result.selector_info,
        inventory_item=inventory_item,
    )
    metadata = {key: value for key, value in metadata.items() if value not in (None, "")}

    # Discovery IDs are already stable page+element hashes. Synthetic DOM-only entries
    # use the live selector as their durable identity instead of document-order indexes.
    identity = discovery_id or str(metadata.get("selector") or "").strip()
    if not identity:
        identity = "|".join(
            [
                str(inventory_item.get("page_url") or ""),
                str(metadata.get("tag") or ""),
                str(metadata.get("href") or ""),
                str(metadata.get("control_label") or ""),
                str(index),
            ]
        )
    identity_hash = hashlib.sha256(identity.encode("utf-8", "replace")).hexdigest()[:16]
    return f"cta_interaction_{identity_hash}", metadata


def _generate_cta_scenarios(
    results: AggregatedResults,
    *,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> List[Dict[str, Any]]:
    """Generate individual CTA tracking scenarios for audit engine"""
    from core.interaction.probes.prescriptive_probe import enrich_cta_scenario_prescriptive

    scenarios = []
    
    # Generate individual button click scenarios based on actual worker results
    for i, worker_result in enumerate(results.worker_results):
        # Generate individual scenarios for each interaction
        # Format button info to extract clean button name
        button_name = _extract_button_name(worker_result.button_info)
        interaction_id, element_metadata = _cta_scenario_identity_and_metadata(
            worker_result,
            index=i + 1,
            button_name=button_name,
        )
        section_heading = ""
        placement_heading = ""
        try:
            sm = re.search(r'\[section="([^"]+)"\]', worker_result.button_info or "", re.IGNORECASE)
            if sm:
                section_heading = sm.group(1).strip()
            pm = re.search(r'\[placement="([^"]+)"\]', worker_result.button_info or "", re.IGNORECASE)
            if pm:
                placement_heading = pm.group(1).strip()
        except Exception:
            section_heading = ""
            placement_heading = ""
        
        # Build the details string (like cta.py console output)
        details_parts = [
            f"Target Element: {button_name}",
            ""
        ]
        
        # Determine result and status
        ui_details = ""  # Simple UI-friendly details
        exit_link = False

        if worker_result.success:
            # s.tl() link tracking call was fired
            from core.platform.launch.analytics_beacon import is_exit_link_tracking

            exit_link = is_exit_link_tracking(worker_result.link_type)
            if worker_result.tracking_calls == 1:
                result_text = "Single tracking call fired"
                status = "PASS"
                # No ui_details needed for PASS (not shown in UI)
            else:
                result_text = "Duplicate calls detected"
                status = "WARN"
                ui_details = "Button Click - Duplicate calls detected"  # Simple for UI
            details_parts.append(f"Result: {result_text}")
            details_parts.append("")
            
            # Check link tracking
            if worker_result.has_link_tracking:
                details_parts.append(f"  Link tracking found - {worker_result.link_type or 'Unknown'}")
                # Automatic exit-link (lnk_e) is not intentional click tracking → Mistracked.
                if exit_link:
                    status = "WARN"
                    ui_details = (
                        "Exit Link (lnk_e) fired — mistracked; "
                        "expected Custom Link (lnk_o) click tracking"
                    )
                    details_parts.append(
                        "Exit link (pe=lnk_e) is automatic AppMeasurement behavior, "
                        "not intentional CTA/click tracking"
                    )
            else:
                details_parts.append("Link tracking NOT found!")
                details_parts.append("Expected s.tl() link beacon (pe=lnk_o, lnk_d, or lnk_e)")
                status = "FAIL"  # Override to FAIL if no link tracking
                ui_details = "Button Click - Link tracking missing"  # Simple for UI
            
            if status == "PASS":
                recommendation = "Button click tracking is working properly"
            elif exit_link:
                recommendation = (
                    "Replace automatic exit-link (lnk_e) with intentional custom link "
                    "(lnk_o) click tracking for this interaction"
                )
            else:
                recommendation = LABEL_IMPLEMENT_BUTTON_CLICK_TRACKING_PROPERLY
            
        else:
            # No s.tl() link tracking call fired
            result_text = "No s.tl() link tracking call fired for button interaction"
            status = "FAIL"
            ui_details = "Button Click - No tracking call fired"  # Simple for UI
            
            details_parts.append(f"Result: {result_text}")
            
            if worker_result.error:
                details_parts.append(f"Error: {worker_result.error}")
            
            recommendation = LABEL_IMPLEMENT_BUTTON_CLICK_TRACKING_PROPERLY
        
        # Create single comprehensive scenario per interaction
        filter_key = "button_click"
        inventory_item = getattr(worker_result, "inventory_item", None)
        if isinstance(inventory_item, dict):
            filter_key = (
                str(inventory_item.get("interaction_filter_key") or "").strip().lower()
                or "button_click"
            )
        subtype_titles = {
            "text_link": "Text Link Click",
            "logo_home": "Logo/Home Click",
            "card_click": "Card Click",
            "button_click": LABEL_BUTTON_CLICK,
            "cta": LABEL_BUTTON_CLICK,
            "hero_banner": "Hero Banner Click",
            "popup": "Popup Click",
        }
        subtype_categories = {
            "text_link": "Text Link Tracking",
            "logo_home": "Logo/Home Click Tracking",
            "card_click": "Card Click Tracking",
            "button_click": LABEL_BUTTON_CLICK_TRACKING,
            "cta": LABEL_BUTTON_CLICK_TRACKING,
            "hero_banner": "Hero Banner Tracking",
            "popup": "Popup Tracking",
        }
        subtype_label = subtype_titles.get(filter_key, LABEL_BUTTON_CLICK)
        scenario_dict = {
            "scenario_id": interaction_id,
            "scenario_title": button_name or f"{subtype_label} - Interaction {i+1}",
            "status": status,
            "category": subtype_categories.get(filter_key, LABEL_BUTTON_CLICK_TRACKING),
            "interaction_filter_key": filter_key,
            "element_metadata": element_metadata,
            "evidence": [
                f"Button: {worker_result.button_info}",
                *( [f'Placement: "{placement_heading}"'] if placement_heading else [] ),
                *( [f'Section: "{section_heading}"'] if section_heading else [] ),
                f"Tracking calls: {worker_result.tracking_calls}",
                f"Link tracking: {'Yes - ' + worker_result.link_type if worker_result.has_link_tracking else 'No'}"
            ],
            "details": "\n".join(details_parts),  # Full details for CSV
            "recommendation": recommendation
        }
        
        # Add simplified UI details for FAIL/WARN scenarios only
        if ui_details and status in ["FAIL", "WARN"]:
            scenario_dict["ui_details"] = ui_details

        if prescriptive_mode:
            scenario_dict = enrich_cta_scenario_prescriptive(
                scenario_dict,
                worker_result=worker_result,
                platform=platform,
                session=session,
                link_beacons=worker_result.link_beacons,
            )
            # Safety net: exit-only must stay Mistracked even if enrich overwrote status.
            if exit_link and worker_result.has_link_tracking:
                from core.platform.launch.analytics_beacon import (
                    ss_beacons_are_exit_link_only,
                )

                beacons = list(getattr(worker_result, "link_beacons", None) or [])
                exit_only = (
                    ss_beacons_are_exit_link_only(beacons) if beacons else True
                )
                if exit_only and str(scenario_dict.get("status") or "").upper() != "WARN":
                    scenario_dict["status"] = "WARN"
                    scenario_dict["gap_code"] = "exit_link"
                    scenario_dict["ui_details"] = (
                        "Exit Link (lnk_e) fired — mistracked; "
                        "expected Custom Link (lnk_o) click tracking"
                    )
                    scenario_dict["recommendation"] = (
                        "Replace automatic exit-link (lnk_e) with intentional custom link "
                        "(lnk_o) click tracking for this interaction"
                    )
        elif worker_result.link_beacons:
            from core.interaction.tracking_evidence import attach_observed_tracking_evidence

            scenario_dict = attach_observed_tracking_evidence(
                scenario_dict,
                beacons=worker_result.link_beacons,
            )
        
        scenarios.append(scenario_dict)
    
    return scenarios

# ============================================================================
# ENTRY POINT (for standalone usage)
# ============================================================================
async def main():
    # Load proxies (prefer env, fall back to file for local CLI usage)
    proxies = load_proxies_from_env()
    if not proxies:
        proxies = load_proxies("proxies.txt")

    # Get URL
    url = input("Enter the webpage URL to check: ").strip()
    if not url.startswith((SCHEME_HTTP, SCHEME_HTTPS)):
        url = SCHEME_HTTPS + url
    
    if proxies:
        print(f"Loaded {len(proxies)} proxies")
    else:
        print("No proxies found, running without proxy")
    
    # Run parallel analysis
    await run_parallel_analysis(url, proxies)

if __name__ == "__main__":
    asyncio.run(main())