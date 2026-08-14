"""Real (Playwright) proof driver for the AEP Web SDK heal runtime proof.

``AepHealRuntimeProof`` (services.aep_heal_runtime_proof) calls an async ``driver(payload)``
once per attempt and expects ``{"beacons": [{"url","post_data"}, ...]}`` (normal) or
``{"fired_filters": [...]}`` (negative control). This module builds that driver on a live
Playwright ``page``: navigate → perform the row's DOM interaction → capture the Edge
``/ee/.../interact`` beacons → return them.

Design for testability (Agent-B recommendation): the two browser-touching seams — the
per-trigger DOM ``actions`` and the request ``capture`` — are **injectable**, and the page is
used only through a tiny interface (``url``, ``goto``, ``wait_for_load_state``, ``reload``,
``on``/``remove_listener``, ``evaluate``, ``click``/``hover``). So the whole navigate→interact→
capture→shape composition is unit-tested with a *fake* page and scripted actions, with **no
Chromium**. In production, pass ``capture=interaction_probes.beacon_capture.capture_tracking_during``
(via a thin adapter) to also recover the Chromium ``sendBeacon``/``/collect`` Blob bodies.

SAFETY: this driver is **read-only against the target site** — it drives a headless browser and
reads network beacons; it writes nothing to Adobe. It must be invoked for verification only
(e.g. a standalone ``/aep/heal-runtime-proof`` endpoint or the scheduled re-check), never inline
in the deploy task where propagation delay would false-FAIL and trigger a rollback of a good
deploy.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional
from urllib.parse import urlsplit

from core.platform.aep_websdk.edge_response import summarize_edge_responses
from core.heal.aep.runtime_proof import (
    AepHealRuntimeProof,
    event_type_of,
    extract_correlation_id,
    iter_xdm_events,
    proof_rows_from_heal_plan,
)
from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url

logger = logging.getLogger(__name__)

Action = Callable[[Any, Dict[str, Any]], Awaitable[None]]

# Coarse XDM eventType -> interaction marker for the negative control (page views / decisioning
# are NOT interactions and are excluded). Markers are intentionally generic — an exact filter-key
# attribution from a beacon alone is unreliable (e.g. linkClicks covers button/hover/dropdown).
_INTERACTION_EVENT_MARKER = {
    "web.webinteraction.linkclicks": "link_interaction",
    "web.webinteraction.formsubmit": "form_interaction",
    "web.webinteraction.scroll": "scroll_interaction",
    "web.webinteraction.internalsearch": "search_interaction",
    "commerce.productviews": "commerce_interaction",
    "search": "search_interaction",
}


def _same_url(a: str, b: str) -> bool:
    """Origin + path equality, ignoring query/fragment and a trailing slash."""
    try:
        sa, sb = urlsplit(a), urlsplit(b)
        return (sa.netloc, sa.path.rstrip("/")) == (sb.netloc, sb.path.rstrip("/"))
    except Exception:
        return a == b


async def _maybe_navigate(page: Any, url: str) -> None:
    if not url:
        return
    try:
        current = getattr(page, "url", None)
        if current and _same_url(str(current), url):
            return
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        try:
            await page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass  # networkidle is best-effort
    except Exception as exc:
        logger.debug("AEP proof navigation to %s failed: %s", url, exc)


# --- default best-effort DOM interactions (override via the ``actions`` arg) --------------- #
async def _act_click(page: Any, _payload: Dict[str, Any]) -> None:
    await page.click("a, button", timeout=5000)


async def _act_gesture(page: Any, payload: Dict[str, Any]) -> None:
    """Replay a ≥40px swipe/drag so custom-code gesture rules fire during proof."""
    from core.heal.gesture_proof import perform_proof_gesture

    await perform_proof_gesture(page, payload)


async def _act_hover(page: Any, _payload: Dict[str, Any]) -> None:
    await page.hover("a, button", timeout=5000)


async def _act_scroll(page: Any, _payload: Dict[str, Any]) -> None:
    await page.evaluate(
        "window.scrollTo(0, Math.floor(document.body.scrollHeight/2)); window.scrollTo(0, 0);"
    )


async def _act_pageload(page: Any, _payload: Dict[str, Any]) -> None:
    await page.reload(wait_until="domcontentloaded", timeout=60000)


async def _act_submit(page: Any, _payload: Dict[str, Any]) -> None:
    selector = str(_payload.get("element_selector") or "").strip()
    if selector:
        await page.evaluate(
            """(sel) => {
              var f = document.querySelector(sel);
              if (f) { f.requestSubmit ? f.requestSubmit() : f.submit(); }
            }""",
            selector,
        )
        return
    await page.evaluate(
        "var f=document.querySelector('form'); if(f){ f.requestSubmit ? f.requestSubmit() : f.submit(); }"
    )


async def _act_searchsubmit(page: Any, payload: Dict[str, Any]) -> None:
    selector = str(payload.get("element_selector") or 'input[type="search"]').strip()
    loc = page.locator(selector).first
    visible = False
    try:
        visible = await loc.is_visible(timeout=800)
    except Exception:
        pass
    if not visible:
        from core.interaction.probes.internal_search_probe import _open_search_panel

        await _open_search_panel(page)
    await loc.click(timeout=5000)
    await loc.fill("test", timeout=5000)
    await loc.press("Enter", timeout=5000)


async def _act_tabclick(page: Any, payload: Dict[str, Any]) -> None:
    selector = str(payload.get("element_selector") or "").strip()
    if not selector:
        await _act_click(page, payload)
        return
    loc = page.locator(selector).first
    try:
        selected = await loc.get_attribute("aria-selected")
        if selected == "true":
            await loc.evaluate(
                """(el) => {
                  const list = el.closest('[role="tablist"]');
                  if (!list) return false;
                  const tabs = list.querySelectorAll('[role="tab"]');
                  for (let i = 0; i < tabs.length; i++) {
                    const tab = tabs[i];
                    if (tab !== el && tab.getAttribute('aria-selected') !== 'true') {
                      tab.click();
                      return true;
                    }
                  }
                  return false;
                }"""
            )
            await page.wait_for_timeout(150)
    except Exception:
        pass
    await loc.click(timeout=5000)


async def _act_filterselect(page: Any, payload: Dict[str, Any]) -> None:
    selector = str(payload.get("element_selector") or "").strip()
    if selector:
        try:
            await page.click(selector, timeout=5000)
            return
        except Exception:
            pass
    await page.click(
        '[data-filter], [data-filter-group] [role="tab"], [data-filter-group] button, '
        '[data-filter-target] [role="tab"], [data-filter-target] button, '
        '[data-category][role="tab"], button[data-category], a[data-category], '
        '[class*="category" i][role="tab"]',
        timeout=5000,
    )


async def _act_sortselect(page: Any, payload: Dict[str, Any]) -> None:
    selector = str(payload.get("element_selector") or "").strip() or (
        'select[id*="sort" i], select[name*="sort" i], select[class*="sort" i], [data-sort]'
    )
    try:
        loc = page.locator(selector).first
        tag = str(await loc.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
        if tag == "select":
            options = loc.locator("option")
            if await options.count() > 1:
                value = await options.nth(1).get_attribute("value")
                if value:
                    await loc.select_option(value=value, timeout=5000)
                    return
        await loc.click(timeout=5000)
    except Exception:
        await _act_click(page, payload)


_DEFAULT_ACTIONS: Dict[str, Action] = {
    "click": _act_click,
    "dropdown": _act_click,
    "location": _act_click,
    "tabclick": _act_tabclick,
    "popupclick": _act_click,
    "menuclick": _act_click,
    "breadcrumbclick": _act_click,
    "paginationclick": _act_click,
    "sidebarclick": _act_click,
    "anchorclick": _act_click,
    "hamburgerclick": _act_click,
    "filterselect": _act_filterselect,
    "sortselect": _act_sortselect,
    "focus": _act_click,
    "mouseover": _act_hover,
    "scroll": _act_scroll,
    "pageload": _act_pageload,
    "submit": _act_submit,
    "searchsubmit": _act_searchsubmit,
    # Gesture custom-code rules fire on real swipe/drag, not click.
    "gestureswipe": _act_gesture,
    "gesturedrag": _act_gesture,
    "gesturepinch": _act_gesture,
    "gesturepull": _act_gesture,
    "gesturelongpress": _act_gesture,
}


async def _default_capture(page: Any, action: Callable[[], Awaitable[None]], *, settle_seconds: float):
    """Attach AEP-only ``request`` + ``response`` listeners, run ``action``, settle, and return
    ``{"beacons": [{url,post_data}], "responses": [{url,status,body}]}``.

    The ``response`` listener is the Fix-1 'delivery receipt' seam: it reads the Edge Network
    reply (status + JSON body) so the runtime-proof can tell whether Adobe *accepted* the beacon,
    not merely that it was sent. Reading the body mirrors ``internal_search_probe`` and is fully
    defensive — a page/response that doesn't support it just yields no receipts (UNKNOWN, which
    never fails a proof). Production uses this directly (``verify_aep_heal``); the sendBeacon
    /collect Blob bodies it can't read are fire-and-forget (no readable response anyway).

    IMPORTANT (2026-07-05 fix): the ``response`` handler is SYNCHRONOUS and only *stashes* the
    response object; bodies are read AFTER settle, back in this coroutine. An earlier version
    registered an ``async`` response handler — Playwright scheduled it as a separate task whose
    ``await resp.body()`` round-trip often hadn't finished before capture returned, so receipts
    were silently lost (the first live run showed ``edge_receipt_seen=false`` on matched beacons).
    Reading here guarantees the loop is present and the reads complete before we return."""
    captured: List[Dict[str, Any]] = []
    collected: List[Any] = []  # raw response objects, read after settle

    def on_request(req: Any) -> None:
        try:
            url = getattr(req, "url", "") or ""
            method = (getattr(req, "method", "POST") or "POST").upper()
            if method != "POST" or not is_aep_tracking_url(url):
                return
            captured.append({"url": url, "post_data": getattr(req, "post_data", "") or ""})
        except Exception:
            pass  # a single bad request must never break capture

    def on_response(resp: Any) -> None:
        try:
            if is_aep_tracking_url(getattr(resp, "url", "") or ""):
                collected.append(resp)
        except Exception:
            pass  # a single bad response must never break capture

    page.on("request", on_request)
    _response_listener_ok = False
    try:
        page.on("response", on_response)
        _response_listener_ok = True
    except Exception:
        pass  # pages that don't emit responses (some fakes) -> request-only, unchanged behaviour
    try:
        await action()
        if settle_seconds and settle_seconds > 0:
            await asyncio.sleep(settle_seconds)
    finally:
        try:
            page.remove_listener("request", on_request)
        except Exception:
            pass
        if _response_listener_ok:
            try:
                page.remove_listener("response", on_response)
            except Exception:
                pass

    # Read receipt bodies now (responses stay readable until the page navigates; the next
    # attempt navigates only after this returns). ``body`` may be sync or async depending on the
    # page impl (real Playwright: async); either way an unreadable body -> UNKNOWN, never a fail.
    responses: List[Dict[str, Any]] = []
    for resp in collected:
        body: Any = None
        try:
            body_fn = getattr(resp, "body", None)
            raw = body_fn() if callable(body_fn) else None
            if inspect.isawaitable(raw):
                raw = await raw
            if raw:
                body = raw.decode("utf-8", errors="ignore") if isinstance(raw, (bytes, bytearray)) else raw
        except Exception:
            body = None  # unreadable body -> UNKNOWN downstream, never a failure
        responses.append({
            "url": getattr(resp, "url", "") or "",
            "status": getattr(resp, "status", None),
            "body": body,
        })
    return {"beacons": captured, "responses": responses}


def _responses_from_capture(captured: Any) -> List[Dict[str, Any]]:
    """Edge response receipts (``[{url,status,body}]``) from a capture result, or ``[]``.

    Only the Fix-1 ``_default_capture`` dict carries responses; a list / ``.beacons`` object
    (older capture adapters) has none -> ``[]`` -> UNKNOWN receipts -> no behaviour change."""
    if isinstance(captured, dict):
        resp = captured.get("responses")
        return [r for r in resp if isinstance(r, dict)] if isinstance(resp, list) else []
    return []


def _as_beacon_list(captured: Any) -> List[Dict[str, Any]]:
    """Normalize a capture result (a dict with ``beacons``, a bare list of dicts, or an object
    exposing ``.beacons`` with ``.url``/``.post_data``) into ``[{url, post_data}]``."""
    if isinstance(captured, dict):
        items = captured.get("beacons")
        items = items if isinstance(items, list) else []
    else:
        items = getattr(captured, "beacons", None)
        if items is None:
            items = captured if isinstance(captured, list) else []
    out: List[Dict[str, Any]] = []
    for b in items:
        if isinstance(b, dict):
            out.append({"url": b.get("url") or b.get("request_url") or "", "post_data": b.get("post_data") or b.get("postData") or b.get("body") or ""})
        else:
            out.append({"url": getattr(b, "url", "") or "", "post_data": getattr(b, "post_data", "") or ""})
    return out


def build_aep_proof_driver(
    page: Any,
    *,
    settle_seconds: float = 2.5,
    navigate: bool = True,
    actions: Optional[Dict[str, Action]] = None,
    control_action: Optional[Action] = None,
    capture: Optional[Callable[..., Awaitable[Any]]] = None,
):
    """Return an async ``driver(payload)`` for ``AepHealRuntimeProof`` bound to ``page``."""
    action_map: Dict[str, Action] = {**_DEFAULT_ACTIONS, **(actions or {})}
    capture_fn = capture or _default_capture

    async def driver(payload: Dict[str, Any]) -> Dict[str, Any]:
        url = str(payload.get("url") or "")
        if navigate:
            await _maybe_navigate(page, url)

        if payload.get("_control"):
            return await _run_control(page, payload, settle_seconds, capture_fn, control_action)

        trigger = str(payload.get("trigger") or "click").strip().lower()
        action = action_map.get(trigger) or action_map.get("click") or _act_click

        async def do() -> None:
            try:
                await action(page, payload)
            except Exception as exc:  # missing selector etc. -> empty beacons, not a crash
                logger.debug("AEP proof interaction '%s' failed: %s", trigger, exc)

        captured = await capture_fn(page, do, settle_seconds=settle_seconds)
        beacons = [b for b in _as_beacon_list(captured) if is_aep_tracking_url(b["url"])]
        # Fix 1: fold the Edge responses seen during this interaction into a receipt summary the
        # runtime-proof can factor into PASS/FAIL (behind AEP_HEAL_EDGE_VALIDATION). Absent when the
        # capture adapter is request-only -> empty summary -> no behaviour change.
        edge_summary = summarize_edge_responses(_responses_from_capture(captured))
        return {"beacons": beacons, "edge_summary": edge_summary}

    return driver


async def _run_control(
    page: Any,
    payload: Dict[str, Any],
    settle_seconds: float,
    capture_fn: Callable[..., Awaitable[Any]],
    control_action: Optional[Action],
) -> Dict[str, Any]:
    """Negative control: dwell on a fresh load WITHOUT the row's interaction; flag any interaction
    beacon that fires anyway and does NOT carry our heal correlation id (i.e. a legacy/unrelated
    rule firing). Quiet page -> ``[]`` -> ``ok``."""
    correlation_id = payload.get("_correlation_id")

    async def do() -> None:
        try:
            if control_action is not None:
                await control_action(page, payload)
            else:
                await page.reload(wait_until="domcontentloaded", timeout=60000)
        except Exception as exc:
            logger.debug("AEP negative-control baseline failed: %s", exc)

    captured = await capture_fn(page, do, settle_seconds=settle_seconds)
    fired: List[str] = []
    for beacon in _as_beacon_list(captured):
        for xdm in iter_xdm_events(beacon):
            event = event_type_of(xdm)
            marker = _INTERACTION_EVENT_MARKER.get(event)
            if not marker:
                continue  # page view / decisioning / unknown -> not an interaction
            if extract_correlation_id(xdm) != correlation_id:  # not the healed rule we expect
                fired.append(marker)
    return {"fired_filters": sorted(set(fired))}


async def verify_aep_heal(
    page: Any,
    heal_plan: Dict[str, Any],
    *,
    url: str,
    correlation_id: str,
    runner: Optional[AepHealRuntimeProof] = None,
    settle_seconds: float = 2.5,
    max_attempts: Optional[int] = None,
    retry_delay_s: Optional[float] = None,
    edge_validation: Optional[bool] = None,
) -> Dict[str, Any]:
    """Read-only proof of an already-deployed heal (no deploy, no rollback) — the entry a
    standalone ``/aep/heal-runtime-proof`` endpoint or the scheduled re-check would call.

    Returns ``{"proof": <report.to_dict()>, "negative_control": <report.to_dict()>}``.

    ``edge_validation`` (Fix 1) factors Adobe's Edge Network response into PASS/FAIL. Default None
    reads ``env_defaults.env_aep_edge_validation_enabled()`` (OFF unless AEP_HEAL_EDGE_VALIDATION);
    pass True/False explicitly in tests. Only affects results when a runner isn't supplied.
    """
    if edge_validation is None:
        try:
            from env_defaults import env_aep_edge_validation_enabled
            edge_validation = env_aep_edge_validation_enabled()
        except Exception:
            edge_validation = False
    runner = runner or AepHealRuntimeProof(edge_validation=bool(edge_validation))
    rows = proof_rows_from_heal_plan(heal_plan)
    driver = build_aep_proof_driver(page, settle_seconds=settle_seconds)
    proof = await runner.run(
        rows, url=url, correlation_id=correlation_id, driver=driver,
        max_attempts=max_attempts, retry_delay_s=retry_delay_s,
    )
    negative = await runner.run_negative_control(rows, url=url, correlation_id=correlation_id, driver=driver)
    return {"proof": proof.to_dict(), "negative_control": negative.to_dict()}
