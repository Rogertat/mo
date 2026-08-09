"""Internal site search interaction probe (GTM, Launch, AEP)."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any, Callable, Dict, List, Optional

from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url
from core.interaction.probes.beacon_capture import count_tracking_during
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import build_probe_scenario
from core.interaction.probes.tracking_wait import AttemptDeadlineExceeded, attempt_deadline


LABEL_SITE_SEARCH = "Site search"

logger = logging.getLogger(__name__)

SEARCH_SELECTORS = [
    "input[type='search']",
    "input[placeholder*='search' i]",
    "input[name*='search' i]",
    "input[id*='search' i]",
    "[role='search'] input",
    # Common search boxes the substring list above missed (item 3, 2026-07-01). Use EXACT name matches
    # for the classic search conventions (`name="q"` / `name="query"`) rather than a broad `name*='q'`
    # (which would also match quantity/inquiry/frequency), plus accessible-label variants. A false match
    # is low-harm anyway: the probe only types+Enter and a scenario is scored only if a search-shaped
    # event actually fires (aep_payload_looks_like_search / count_search_ga4_hits).
    "input[name='q' i]",
    "input[name='query' i]",
    "input[aria-label*='search' i]",
    "input[title*='search' i]",
]

# Post-Enter settle is short because count_tracking_during / GA4 slice / AEP capture
# already wait for beacons after try_internal_search returns.
SEARCH_POST_ENTER_WAIT_MS = 300
SEARCH_ATTEMPT_MAX_SECS = float(
    os.getenv("AUDIT_SEARCH_ATTEMPT_MAX_SECS", os.getenv("AUDIT_ATTEMPT_MAX_SECS", "20"))
)

# Xerabank / Luma-style sites hide the search field behind a header toggle (`.search-toggle`).
SEARCH_TOGGLE_SELECTORS = [
    ".search-toggle",
    "button.search-toggle",
    "button[class*='search-toggle' i]",
    "button[aria-label*='search' i]",
    "[role='search'] button",
    "button[class*='site-search' i]",
]

_FORM_IS_NEWSLETTER_JS = """
(form) => {
  if (!form) return false;
  const s = (v) => (typeof v === 'string' ? v.toLowerCase() : '');
  const id = s(form.id);
  const name = s(form.getAttribute && form.getAttribute('name'));
  const cls = s(form.className);
  if (id.indexOf('newsletter') >= 0 || name.indexOf('newsletter') >= 0 || cls.indexOf('newsletter') >= 0) {
    return true;
  }
  const hasSearchInput = !!form.querySelector(
    'input[type="search"], input[name="q"], input[name="query"], ' +
    'input[name*="search" i], input[placeholder*="search" i], input[aria-label*="search" i]'
  );
  const hasEmail = !!form.querySelector('input[type="email"]');
  if (hasEmail && !hasSearchInput) {
    const labels = Array.from(form.querySelectorAll('button, input[type="submit"]'))
      .map((el) => s(el.innerText || el.textContent || el.value || el.getAttribute('aria-label')))
      .join(' ');
    if (labels.indexOf('subscribe') >= 0 || labels.indexOf('newsletter') >= 0) {
      return true;
    }
  }
  return false;
}
"""


async def _first_visible_locator(page, selectors: List[str], *, timeout: int = 500):
    for selector in selectors:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=timeout):
                return loc
        except Exception:
            continue
    return None


async def _open_search_panel(page) -> bool:
    toggle = await _first_visible_locator(page, SEARCH_TOGGLE_SELECTORS, timeout=1000)
    if toggle is None:
        return False
    try:
        await toggle.scroll_into_view_if_needed(timeout=2000)
        await toggle.click(timeout=2000)
        await page.wait_for_timeout(600)
        return True
    except Exception:
        return False


def selector_looks_like_newsletter(selector: str) -> bool:
    low = str(selector or "").strip().lower()
    return "newsletter" in low


async def _form_is_newsletter(form_handle: Any) -> bool:
    try:
        return bool(await form_handle.evaluate(_FORM_IS_NEWSLETTER_JS))
    except Exception:
        return False


async def resolve_visible_search_locator(
    page,
    *,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
):
    """Return the first visible search locator on the page, without exercising it."""
    if page is None:
        return None

    if interaction_inventory:
        from core.interaction.probes.inventory_utils import (
            filter_inventory_for_search,
            resolve_locator_from_discovery,
        )

        for item in filter_inventory_for_search(interaction_inventory):
            locator = await resolve_locator_from_discovery(page, item)
            if locator is None:
                continue
            try:
                if await locator.is_visible(timeout=500):
                    return locator
            except Exception:
                continue

    for selector in SEARCH_SELECTORS:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=500):
                return loc
        except Exception:
            continue

    if await _open_search_panel(page):
        return await _first_visible_locator(page, SEARCH_SELECTORS, timeout=1000)
    return None

async def _resolve_search_locator(
    page,
    *,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
):
    """Return the first visible search input handle, or None."""
    return await resolve_visible_search_locator(
        page, interaction_inventory=interaction_inventory
    )


async def _has_visible_search_control(
    page,
    *,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    if interaction_inventory:
        from core.interaction.probes.inventory_utils import (
            filter_inventory_for_search,
            resolve_locator_from_discovery,
        )

        for item in filter_inventory_for_search(interaction_inventory):
            locator = await resolve_locator_from_discovery(page, item)
            if locator is None:
                continue
            try:
                if await locator.is_visible(timeout=500):
                    return True
            except Exception:
                continue

    for selector in SEARCH_SELECTORS:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await loc.is_visible(timeout=500):
                return True
        except Exception:
            continue

    toggle = await _first_visible_locator(page, SEARCH_TOGGLE_SELECTORS, timeout=500)
    return toggle is not None


async def try_internal_search_on_locator(page, locator) -> bool:
    """Type into a resolved search control and press Enter."""
    try:
        if not await locator.is_visible(timeout=1000):
            return False
        await locator.scroll_into_view_if_needed(timeout=2000)
        await locator.click(timeout=1000)
        # Generate the same per-key events as a user. Several search widgets
        # update query/suggestion state on keydown/keyup and do not fully react
        # to Playwright's bulk ``fill`` operation.
        await locator.fill("", timeout=2000)
        type_sequentially = (
            getattr(locator, "press_sequentially", None)
            or getattr(locator, "type", None)
        )
        if callable(type_sequentially):
            await type_sequentially("test", delay=75, timeout=3000)
        else:
            # Compatibility for older Playwright/fake locator implementations.
            await locator.fill("test", timeout=2000)
        await page.wait_for_timeout(300)
        await locator.press("Enter", timeout=2000)
        await page.wait_for_timeout(SEARCH_POST_ENTER_WAIT_MS)
        return True
    except Exception:
        return False


async def _read_search_control_label(element_handle: Any) -> str:
    try:
        label = await element_handle.evaluate(
            """(el) => {
              const s = (x) => (typeof x === 'string' ? x.trim() : '');
              return s(el.getAttribute('aria-label'))
                || s(el.getAttribute('placeholder'))
                || s(el.getAttribute('title'))
                || s(el.getAttribute('name'))
                || s(el.getAttribute('id'))
                || 'Site search';
            }"""
        )
        return str(label or LABEL_SITE_SEARCH)[:120]
    except Exception:
        return LABEL_SITE_SEARCH


async def _closest_form_handle(element_handle: Any):
    try:
        form_handle = await element_handle.evaluate_handle("(el) => el.closest('form')")
        return form_handle.as_element() if form_handle else None
    except Exception:
        return None


async def capture_search_control_metadata(locator) -> Dict[str, Any]:
    """Capture heal-ready selector metadata for the search control the probe exercised."""
    from core.interaction.element_selector import build_element_selector

    try:
        handle = await locator.element_handle()
    except Exception:
        return {}
    if not handle:
        return {}

    input_info = await build_element_selector(handle)
    input_selector = str(input_info.get("selector") or "").strip()
    meta: Dict[str, Any] = {
        "interaction_kind": "search",
        "control_label": await _read_search_control_label(handle),
        "input_selector": input_selector,
        "selector_source": str(input_info.get("source") or ""),
        "selector_unique": bool(input_info.get("unique")),
    }

    form_el = await _closest_form_handle(handle)

    if form_el:
        if await _form_is_newsletter(form_el):
            if input_selector:
                meta["selector"] = input_selector
                meta["search_trigger"] = "searchsubmit"
            return meta
        form_info = await build_element_selector(form_el)
        form_selector = str(form_info.get("selector") or "").strip()
        if form_selector and not selector_looks_like_newsletter(form_selector):
            meta["submit_selector"] = form_selector
            meta["selector"] = form_selector
            meta["search_trigger"] = "submit"
            return meta

    if input_selector:
        meta["selector"] = input_selector
        meta["search_trigger"] = "searchsubmit"
    return meta


def search_metadata_is_heal_ready(meta: Dict[str, Any]) -> bool:
    """True when captured search metadata is safe to deploy as a scoped heal rule."""
    if not isinstance(meta, dict):
        return False
    selector = str(meta.get("selector") or "").strip()
    if not selector or selector_looks_like_newsletter(selector):
        return False
    trigger = str(meta.get("search_trigger") or "").strip().lower()
    if trigger not in ("submit", "searchsubmit"):
        return False
    if trigger == "submit":
        submit_selector = str(meta.get("submit_selector") or selector).strip()
        if not submit_selector or selector_looks_like_newsletter(submit_selector):
            return False
    input_selector = str(meta.get("input_selector") or "").strip()
    if trigger == "searchsubmit" and not input_selector:
        return False
    return True


def _looks_like_audit_stamp_selector(selector: str) -> bool:
    return "data-cdp-audit-btn" in str(selector or "").strip().lower()


def _search_selector_from_metadata(meta: Dict[str, Any]) -> str:
    """Best-effort live-site selector for CDP search rows whose stored selector is audit-only."""
    if not isinstance(meta, dict):
        return ""
    tag = str(meta.get("tag") or "").strip().lower() or "input"
    input_type = str(meta.get("input_type") or "").strip().lower()
    element_id = str(meta.get("id") or "").strip()
    name = str(meta.get("name") or "").strip()
    placeholder = str(meta.get("placeholder") or "").strip()
    aria_label = str(meta.get("aria_label") or "").strip()
    title = str(meta.get("title") or "").strip()

    candidates = []
    if element_id:
        candidates.append(f"#{element_id}")
    if name:
        candidates.append(f'{tag}[name="{name}"]')
    if placeholder:
        candidates.append(f'{tag}[placeholder="{placeholder}"]')
    if aria_label:
        candidates.append(f'{tag}[aria-label="{aria_label}"]')
    if title:
        candidates.append(f'{tag}[title="{title}"]')
    if input_type == "search":
        candidates.append(f'{tag}[type="search"]')
    elif tag in {"input", "textarea"} and "search" in " ".join(
        [name.lower(), placeholder.lower(), aria_label.lower(), title.lower()]
    ):
        candidates.append(tag)
    return candidates[0] if candidates else ""


def enrich_search_metadata_for_heal(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Backfill ``search_trigger`` / ``input_selector`` for CDP rows that only stamped a selector.

    Playwright probes capture full search metadata via ``capture_search_control_metadata``.
    Nodriver CDP search rows typically carry ``selector`` + label only — without this
    enrichment Auto Heal skips them as "missing element context" even though the control
    was audited. Prefer Enter-key (``searchsubmit``) on input-like controls; form-shaped
    selectors keep the dedicated-form ``submit`` path.
    """
    enriched: Dict[str, Any] = dict(meta or {})
    if search_metadata_is_heal_ready(enriched):
        return enriched

    selector = str(enriched.get("selector") or "").strip()
    if not selector or selector_looks_like_newsletter(selector):
        return enriched
    if _looks_like_audit_stamp_selector(selector):
        production_selector = _search_selector_from_metadata(enriched)
        if production_selector:
            selector = production_selector
            enriched["selector"] = production_selector
            enriched["selector_source"] = "production_fallback"

    trigger = str(enriched.get("search_trigger") or "").strip().lower()
    input_selector = str(enriched.get("input_selector") or "").strip()
    submit_selector = str(enriched.get("submit_selector") or "").strip()
    tag = str(enriched.get("tag") or "").strip().lower()
    selector_low = selector.lower()

    if trigger == "searchsubmit":
        if not input_selector:
            enriched["input_selector"] = selector
        return enriched
    if trigger == "submit":
        if not submit_selector:
            enriched["submit_selector"] = selector
        return enriched

    # Dedicated search <form> (probe path) → form submit. CDP catalog usually stamps the
    # input itself → Enter-key custom-code event (searchsubmit).
    looks_like_form = tag == "form" or (
        "form" in selector_low and "input" not in selector_low
    )
    if looks_like_form:
        enriched["search_trigger"] = "submit"
        enriched["submit_selector"] = submit_selector or selector
    else:
        enriched["search_trigger"] = "searchsubmit"
        enriched["input_selector"] = input_selector or selector
        enriched["selector"] = selector
    return enriched


async def find_and_try_internal_search(
    page,
    *,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> tuple[bool, Any]:
    """Find a search input, type a query, and press Enter.

    Returns ``(attempted, locator)`` where ``locator`` is the control that was exercised.
    """
    if page is None:
        return False, None

    if interaction_inventory:
        from core.interaction.probes.inventory_utils import (
            filter_inventory_for_search,
            resolve_locator_from_discovery,
        )

        for item in filter_inventory_for_search(interaction_inventory):
            locator = await resolve_locator_from_discovery(page, item)
            if locator is None:
                continue
            if await try_internal_search_on_locator(page, locator):
                return True, locator

    for selector in SEARCH_SELECTORS:
        try:
            loc = page.locator(selector).first
            if await loc.count() > 0 and await try_internal_search_on_locator(page, loc):
                return True, loc
        except Exception:
            continue

    if await _open_search_panel(page):
        for selector in SEARCH_SELECTORS:
            try:
                loc = page.locator(selector).first
                if await loc.count() > 0 and await try_internal_search_on_locator(page, loc):
                    return True, loc
            except Exception:
                continue
    return False, None


async def try_internal_search_from_inventory(
    page,
    inventory: Optional[List[Dict[str, Any]]],
) -> bool:
    attempted, _locator = await find_and_try_internal_search(
        page,
        interaction_inventory=inventory,
    )
    return attempted


async def try_internal_search(
    page,
    *,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> bool:
    """Find a search input, type a query, and press Enter. Returns True if attempted."""
    attempted, _locator = await find_and_try_internal_search(
        page,
        interaction_inventory=interaction_inventory,
    )
    return attempted


def ga4_hit_looks_like_search(hit: Dict[str, Any]) -> bool:
    event_name = str(hit.get("eventName") or "").lower()
    if "search" in event_name:
        return True
    params = hit.get("parameters") or {}
    if not isinstance(params, dict):
        return False
    for key, value in params.items():
        key_lower = str(key).lower()
        if "search" in key_lower or key_lower.endswith("search_term") or key_lower.endswith("keyword"):
            return True
        val_lower = str(value or "").lower()
        if "search" in val_lower and ("term" in key_lower or "keyword" in key_lower):
            return True
    return False


def count_search_ga4_hits(ga4_hits: List[Dict[str, Any]], *, after_index: int = 0) -> int:
    return sum(
        1
        for hit in (ga4_hits or [])[after_index:]
        if isinstance(hit, dict) and ga4_hit_looks_like_search(hit)
    )


def _dig(d: Any, path: List[str]) -> Any:
    cur = d
    for key in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def aep_payload_looks_like_search(payload: Dict[str, Any]) -> bool:
    """True when an /ee or /interact payload contains search-shaped XDM."""
    events = payload.get("events")
    if not isinstance(events, list):
        return False
    for event in events:
        if not isinstance(event, dict):
            continue
        xdm = event.get("xdm")
        if not isinstance(xdm, dict):
            continue
        et = str(xdm.get("eventType") or "").lower()
        web_interaction = _dig(xdm, ["web", "webInteraction"])
        if "search" in et:
            return True
        if _dig(xdm, ["siteSearch"]) is not None:
            return True
        if isinstance(web_interaction, dict):
            name = str(web_interaction.get("name") or "").lower()
            url = str(web_interaction.get("URL") or web_interaction.get("url") or "").lower()
            if "search" in name or "search" in url or "q=" in url or "query=" in url:
                return True
    return False


def count_search_aep_ee_hits(payloads: List[Dict[str, Any]], *, after_index: int = 0) -> int:
    return sum(
        1
        for payload in (payloads or [])[after_index:]
        if isinstance(payload, dict) and aep_payload_looks_like_search(payload)
    )


def _is_aep_tracking_url(url: str) -> bool:
    return is_aep_tracking_url(url)


async def count_aep_search_hits_during(
    page,
    action: Callable,
    *,
    settle_seconds: float = 1.5,
) -> int:
    """Count search-shaped /ee or /interact payloads fired during an interaction.

    Reads the OUTBOUND request body (``response.request.post_data``) — that is where the XDM
    ``events[]`` live. The previous implementation parsed ``response.body()``, i.e. the Edge
    server's REPLY (a ``handle``/``errors`` envelope with no ``events[]``), which could never look
    like a search — so AEP search detection could only ever FAIL on a live site (bug, fixed
    2026-07-02). Listening on "response" (not "request") also gives us the delivery receipt: a
    positively-rejected beacon (HTTP >= 400) is not counted while edge validation is on.
    """
    payloads: List[Dict[str, Any]] = []

    def _edge_validation_on() -> bool:
        try:
            from env_defaults import env_aep_edge_validation_enabled

            return env_aep_edge_validation_enabled()
        except Exception:
            return False

    async def on_response(response) -> None:
        url = str(getattr(response, "url", "") or "")
        if not _is_aep_tracking_url(url):
            return
        try:
            request = getattr(response, "request", None)
            if str(getattr(request, "method", "") or "").upper() != "POST":
                return
            try:
                body = request.post_data
            except Exception:
                body = None
            if not body:
                return
            try:
                status = int(getattr(response, "status", None) or 0)
            except Exception:
                status = 0
            if status >= 400 and _edge_validation_on():
                return
            parsed = json.loads(body)
            if isinstance(parsed, dict):
                payloads.append(parsed)
        except Exception:
            return

    page.on("response", on_response)
    try:
        await action()
        await asyncio.sleep(settle_seconds)
    finally:
        try:
            page.remove_listener("response", on_response)
        except Exception:
            pass
    return count_search_aep_ee_hits(payloads)


async def run_internal_search_probe(
    page,
    *,
    audit_logger=None,
    audit_type: Optional[str] = None,
    ga4_hits: Optional[List[Dict[str, Any]]] = None,
    ga4_hits_before: int = 0,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    audit = str(audit_type or "launch").strip().lower()
    attempted = False
    search_locator = None
    tracking_count = 0
    attempt_timed_out = False
    search_action_ok = False
    control_present = False
    search_metadata: Dict[str, Any] = {}

    inventory = list(interaction_inventory or [])

    if audit_logger:
        from core.interaction.probes.inventory_utils import filter_inventory_for_search
        from core.interaction.crawl_logging import inventory_samples, log_probe_crawl

        search_items = filter_inventory_for_search(inventory) if inventory else []
        method = (
            "interaction_inventory"
            if search_items
            else "dom_locator"
        )
        log_probe_crawl(
            audit_logger,
            stage="internal_search",
            subtype_key="search",
            method=method,
            matched_count=len(search_items) if search_items else len(SEARCH_SELECTORS),
            samples=inventory_samples(search_items) if search_items else None,
            extra={
                "selectors": SEARCH_SELECTORS if not search_items else None,
                "audit_type": audit,
            },
        )

    async def _run_search_probe() -> None:
        nonlocal attempted, search_locator, search_action_ok
        attempted, search_locator = await find_and_try_internal_search(
            page,
            interaction_inventory=inventory,
        )
        search_action_ok = attempted

    if prescriptive_mode:
        # Prescriptive evaluation owns the capture window below. The old flow
        # submitted once here and then submitted a second time inside
        # evaluate_probe_interaction; navigation/state changes from the first
        # submit made the captured second attempt miss the site's data-layer push.
        search_locator = await resolve_visible_search_locator(
            page,
            interaction_inventory=inventory,
        )
        attempted = search_locator is not None
        search_action_ok = attempted
    elif audit == "gtm" and ga4_hits is not None:
        try:
            async with attempt_deadline(SEARCH_ATTEMPT_MAX_SECS):
                await _run_search_probe()
                tracking_count = count_search_ga4_hits(
                    ga4_hits, after_index=int(ga4_hits_before or 0)
                )
        except AttemptDeadlineExceeded:
            attempted = True
            tracking_count = 0
            attempt_timed_out = True
    elif audit == "aep_websdk":
        try:
            async with attempt_deadline(SEARCH_ATTEMPT_MAX_SECS):
                tracking_count = await count_aep_search_hits_during(page, _run_search_probe)
        except AttemptDeadlineExceeded:
            attempted = True
            tracking_count = 0
            attempt_timed_out = True
    else:
        # Adobe Launch / classic analytics path — keep separate from AEP.
        try:
            async with attempt_deadline(SEARCH_ATTEMPT_MAX_SECS):
                tracking_count = await count_tracking_during(page, _run_search_probe)
        except AttemptDeadlineExceeded:
            attempted = True
            tracking_count = 0
            attempt_timed_out = True

    if search_locator is not None:
        search_metadata = await capture_search_control_metadata(search_locator)

    if not attempted:
        control_present = await _has_visible_search_control(
            page, interaction_inventory=inventory
        )
        attempted = control_present

    if not search_metadata and attempted:
        visible_locator = await resolve_visible_search_locator(
            page,
            interaction_inventory=inventory,
        )
        if visible_locator is not None:
            search_metadata = await capture_search_control_metadata(visible_locator)

    if not attempted:
        if audit_logger:
            audit_logger.info("Internal search probe: no search control found on page")
        return []

    control_label = str(search_metadata.get("control_label") or LABEL_SITE_SEARCH)
    search_element: Dict[str, Any] = {
        "text": "test",
        "control_label": control_label,
    }
    try:
        from core.interaction.element_selector import stamp_live_selector_on_element

        search_handle = await _resolve_search_locator(
            page, interaction_inventory=inventory
        )
        if search_handle is not None:
            search_element = await stamp_live_selector_on_element(
                search_handle, search_element
            )
    except Exception:
        pass

    evidence = [
        "Search interaction attempted (query: test)",
        f"Search-related analytics events: {tracking_count}",
    ]
    if attempt_timed_out:
        evidence.append(
            f"reason_code=attempt_timeout (exceeded {SEARCH_ATTEMPT_MAX_SECS:.0f}s)"
        )
    elif not search_action_ok and control_present:
        evidence.append("reason_code=click_failed (search fill/Enter did not complete)")

    if prescriptive_mode and not attempt_timed_out and search_action_ok:
        async def _run_prescriptive_search_probe() -> None:
            nonlocal attempted, search_action_ok
            if search_locator is None:
                attempted = False
                search_action_ok = False
                return
            search_action_ok = await try_internal_search_on_locator(page, search_locator)
            attempted = search_action_ok

        scenario = await evaluate_probe_interaction(
            page,
            _run_prescriptive_search_probe,
            scenario_id="internal_search_tracking",
            scenario_title="Internal Search Tracking",
            interaction_filter_key="search",
            element=search_element,
            prescriptive_mode=True,
            platform=platform,
            session=session,
            interaction_kind="search",
            control_label=control_label,
            evidence_lines=evidence,
            audit_logger=audit_logger,
            log_label=LABEL_SITE_SEARCH,
        )
        if search_metadata:
            scenario.setdefault("element_metadata", {})
            if isinstance(scenario["element_metadata"], dict):
                scenario["element_metadata"].update(search_metadata)
        return [scenario]

    status = "PASS" if tracking_count > 0 else "FAIL"
    if status == "FAIL":
        if attempt_timed_out:
            reason_code = "attempt_timeout"
            miss_reason = (
                f"Internal search attempt exceeded {SEARCH_ATTEMPT_MAX_SECS:.0f}s "
                "(attempt_timeout)."
            )
            recommendation = (
                "Search interaction timed out before analytics could be verified."
            )
        elif not search_action_ok:
            reason_code = "click_failed"
            miss_reason = (
                "Search control was present but fill/Enter could not be completed."
            )
            recommendation = (
                "Ensure the site search input is visible, enabled, and accepts keyboard input."
            )
        elif audit == "aep_websdk":
            reason_code = "no_tracking_request"
            miss_reason = (
                "Search was attempted but no Edge (/interact|/ee) search-shaped XDM "
                "was detected in the capture window."
            )
            recommendation = (
                "Configure AEP Web SDK to fire a search eventType (or webInteraction "
                "with search context) on internal search submit."
            )
        elif audit == "gtm":
            reason_code = "no_tracking_request"
            miss_reason = (
                "Search was attempted but no GA4 search-related collect event was detected."
            )
            recommendation = (
                "Configure GTM/GA4 to fire a search event (e.g. search / view_search_results) "
                "with search_term when site search is submitted."
            )
        else:
            # Adobe Launch / AppMeasurement path
            reason_code = "no_tracking_request"
            miss_reason = (
                "Search was attempted but no Adobe Analytics `/b/ss/` search signal "
                "was detected in the capture window."
            )
            recommendation = (
                "Ensure search triggers the correct Adobe Analytics / Launch search event."
            )
    else:
        reason_code = None
        miss_reason = None
        recommendation = "Internal search tracking is firing"

    scenario = build_probe_scenario(
        "internal_search_tracking",
        "Internal Search Tracking",
        interaction_kind="search",
        control_label=control_label,
        evidence=evidence,
        tracking_count=tracking_count,
        status=status,
    )
    scenario["interaction_filter_key"] = "search"
    if search_metadata:
        scenario.setdefault("element_metadata", {})
        if isinstance(scenario["element_metadata"], dict):
            scenario["element_metadata"].update(search_metadata)
    scenario["recommendation"] = recommendation
    if search_element.get("selector"):
        meta = dict(scenario.get("element_metadata") or {})
        meta["selector"] = search_element.get("selector")
        if search_element.get("selector_source"):
            meta["selector_source"] = search_element.get("selector_source")
        if search_element.get("selector_unique") is not None:
            meta["selector_unique"] = search_element.get("selector_unique")
        scenario["element_metadata"] = meta
    if status == "FAIL":
        scenario["reason_code"] = reason_code
        scenario["miss_reason"] = miss_reason
        scenario["details"] = miss_reason
        if reason_code:
            evidence.append(f"reason_code={reason_code}")
        if miss_reason:
            evidence.append(f"miss_reason={miss_reason}")
        scenario["evidence"] = evidence
    if audit_logger:
        audit_logger.info(
            f"Internal search probe: attempted={attempted}, tracking_count={tracking_count}"
            + (f", timed_out={attempt_timed_out}" if attempt_timed_out else "")
            + (f", action_ok={search_action_ok}" if not attempt_timed_out else "")
        )
    return [scenario]
