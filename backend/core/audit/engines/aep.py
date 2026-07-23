#!/usr/bin/env python3
"""
AEP Web SDK Audit Engine
Adobe Experience Platform Web SDK (Alloy) presence detection and validation using Playwright.
"""

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, Tuple
from urllib.parse import urlparse
from sqlalchemy.orm import Session
from playwright.async_api import async_playwright, Page, Browser, BrowserContext
from util.audit_pipeline import run_interaction_pipeline
from core.audit.pipeline.presets import build_aep_interaction_specs
from core.audit.logger import AuditLogger
from core.platform.aep_websdk.scan_detector import aep_websdk_present
from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url
from core.platform.launch.library_registry import is_launch_script_url
from core.interaction.probes.internal_search_probe import try_internal_search as _try_internal_search

logger = logging.getLogger(__name__)
CTA_LOCATOR_SELECTOR = (
    "button, input[type='button'], input[type='submit'], [role='button'], "
    "a.button, a.btn, a[class*='btn'], a[class*='button'], a[class*='cta'], "
    "a[role='link'], a[href]"
)

# AEP Web SDK Edge calls are matched by the strict, host-agnostic path predicate
# services.aep_xdm_utils.is_aep_tracking_url (/ee/…/v{N}/(interact|collect)). Fix 3 removed the
# former loose substring constants (AEP_WEBSDK_PATHS / EE_HOST_MARKER / EE_PATH_MARKER = "/ee") that
# false-matched Adobe housekeeping and any URL containing "/ee".


def _beacon_urls_for_capture(interact_urls: "List[Any]") -> "List[str]":
    """Normalize captured /interact|/ee requests to URL strings for the beacon-capture log.

    ``interact_ee_requests`` are stored as plain URL strings (occasionally dicts). Guards against
    ``AttributeError: 'str' object has no attribute 'get'`` — which previously crashed the whole
    AEP audit the moment any /ee request was captured (e.g. on qualcomm.com).
    """
    out: "List[str]" = []
    for item in interact_urls or []:
        if not item:
            continue
        out.append(str(item.get("url") or item) if isinstance(item, dict) else str(item))
    return out
ORG_ID_RE = re.compile(r"([A-Za-z0-9._-]+@AdobeOrg)")


def _audit_page_urls_equivalent(current: str, original: str) -> bool:
    """True when the browser is still on the page the audit was asked to run on.

    Fragments are cosmetic and a trailing slash is not a navigation; anything else — a path change
    or an added query such as ``?search=test`` from the internal-search nudge — means an
    interaction nudge navigated the tab away and the page must be restored before the
    interaction pipeline runs.
    """

    def _norm(u: str) -> str:
        u = (u or "").split("#", 1)[0].strip()
        return u[:-1] if u.endswith("/") else u

    return _norm(current) == _norm(original)


# Popup & Overlay subtypes whose PROBES target the overlay element itself. When an audit is
# scoped to one of these, the nudge-phase overlay dismissal must not run: escape_popup's JS
# removal deletes the very node the probe needs (fullscreen_overlay matched 0 elements on the
# bench while bare Playwright matched 1 for the same selector).
OVERLAY_PROBE_SCOPE_KEYS = frozenset(
    {"fullscreen_overlay", "popup", "modal_interaction", "alert_popup", "side_drawer", "tooltip"}
)


def _overlay_dismissal_skipped(scope_runner: Any) -> bool:
    """True only for an audit explicitly scoped to overlay-probe subtypes.

    Unscoped audits (and scoped audits without overlay keys) keep the dismissal — it exists to
    stop a nudge-opened modal from poisoning discovery/CTA, and that protection must not be
    weakened for the general case.
    """
    if not scope_runner or not getattr(scope_runner, "is_scoped", False):
        return False
    from core.audit.interaction_scope import scope_includes_any_key

    return scope_includes_any_key(scope_runner, OVERLAY_PROBE_SCOPE_KEYS)


def _safe_json_loads(text: Optional[str]) -> Optional[Dict[str, Any]]:
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _request_post_body_str(request: Any) -> Optional[str]:
    """POST body as text; use post_data_buffer when post_data is missing (Playwright / Chromium quirk)."""
    try:
        pd = request.post_data
        if isinstance(pd, str) and pd.strip():
            return pd
    except Exception:
        pass
    try:
        buf = getattr(request, "post_data_buffer", None)
        if buf:
            body = bytes(buf).decode("utf-8", errors="replace")
            if body.strip():
                logger.debug(
                    "AEP Web SDK: POST body from post_data_buffer (post_data empty), url=%s",
                    (getattr(request, "url", "") or "")[:120],
                )
                return body
    except Exception as exc:
        logger.debug("AEP Web SDK: post_data_buffer read failed: %s", exc)
    return None


def _dig(d: Any, path: List[str]) -> Any:
    cur = d
    for k in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def _normalize_event_type(et: Optional[str]) -> str:
    return (et or "").strip()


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


def _interact_request_url(item: Any) -> str:
    """Normalize interact/ee request entries stored as URL strings or dict rows."""
    if isinstance(item, dict):
        return str(item.get("url") or item.get("URL") or "")
    return str(item or "")


def _is_ee_interact_request_url(url: str) -> bool:
    """True when URL is an AEP /ee interact beacon (any Adobe edge host, including demdex)."""
    low = str(url or "").lower()
    if not is_aep_tracking_url(url):
        return False
    return "/interact" in low.split("?", 1)[0]


def count_ee_interact_requests(urls: List[str]) -> int:
    """Count distinct /ee interact URLs (e.g. adobedc.demdex.net/ee/v1/interact)."""
    seen: set[str] = set()
    count = 0
    for raw in urls or []:
        u = str(raw or "").strip()
        if not u or u in seen:
            continue
        seen.add(u)
        if _is_ee_interact_request_url(u):
            count += 1
    return count


async def _filter_out_hashtag_style_links(elements: List[Any]) -> List[Any]:
    filtered: List[Any] = []
    for el in elements:
        try:
            drop = await el.evaluate(
                """
                (node) => {
                  const tag = (node.tagName || '').toLowerCase();
                  if (tag !== 'a') return false;
                  const text = (node.innerText || node.textContent || '').replace(/\\s+/g, ' ').trim();
                  if (text.startsWith('#')) return true;
                  const href = String(node.href || node.getAttribute('href') || '');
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
            filtered.append(el)
        except Exception as e:
            logger.warning("AEP Web SDK CTA hashtag filter failed: %s", e)
            filtered.append(el)
    return filtered


def _looks_like_scroll_event(et: str, web_interaction: Optional[Dict[str, Any]]) -> bool:
    et_low = (et or "").lower()
    if "scroll" in et_low:
        return True
    try:
        name = str((web_interaction or {}).get("name") or "").lower()
        if "scroll" in name:
            return True
    except Exception:
        pass
    return False


def _looks_like_internal_search(et: str, xdm: Dict[str, Any], web_interaction: Optional[Dict[str, Any]]) -> bool:
    et_low = (et or "").lower()
    if "search" in et_low:
        return True
    # Common XDM shapes
    if _dig(xdm, ["siteSearch"]) is not None:
        return True
    # Some implementations encode search in webInteraction/name/URL
    try:
        wi = web_interaction or {}
        name = str(wi.get("name") or "").lower()
        url = str(wi.get("URL") or wi.get("url") or "").lower()
        if "search" in name or "search" in url or "q=" in url or "query=" in url:
            return True
    except Exception:
        pass
    return False


def _classify_ee_event(
    et: str,
    xdm: Dict[str, Any],
    web_interaction: Optional[Dict[str, Any]],
    commerce: Optional[Dict[str, Any]],
    web_page_details: Optional[Dict[str, Any]],
) -> Optional[str]:
    et_norm = _normalize_event_type(et)
    et_low = et_norm.lower()
    et_compact = re.sub(r"[^a-z0-9]", "", et_low)
    if et_compact in (
        "webwebpagedetailspageview",
        "webwebpagedetailspageviews",
        "pageview",
        "pageviews",
    ):
        return "page_view"

    if et_low == "web.webpagedetails.pageviews":
        return "page_view"

    if et_low == "web.webinteraction.linkclicks":
        # UI will treat all of these as "click tracking"; sub-type is best-effort for reporting.
        try:
            name = str((web_interaction or {}).get("name") or "").lower()
            url = str((web_interaction or {}).get("URL") or (web_interaction or {}).get("url") or "").lower()
            if "button" in name:
                return "button_click"
            if "cta" in name:
                return "cta_click"
            if url or name:
                return "link_click"
        except Exception:
            return "link_click"
        return "link_click"

    if "commerce" in et_low or isinstance(commerce, dict):
        if "purchase" in et_low:
            return "purchase"
        if "add" in et_low and "cart" in et_low:
            return "add_to_cart"
        if "product" in et_low and "view" in et_low:
            return "product_view"
        # fallback: commerce present but unknown type
        return "commerce"

    if _looks_like_internal_search(et_norm, xdm, web_interaction):
        return "internal_search"

    if "form" in et_low:
        # Split by form PHASE (2026-07-05). Everything form-ish used to classify as
        # form_submit, so a site tracking only form STARTS wrongly PASSed the submit rows —
        # including our own healed form-start rules on re-audit. Order matters: phase words
        # first, generic form events keep the historical submit bucket.
        if "start" in et_low:
            return "form_start"
        if "error" in et_low or "invalid" in et_low:
            return "form_error"
        if "view" in et_low or "load" in et_low or "impression" in et_low:
            return "form_view"
        if "abandon" in et_low:
            return "form_abandon"
        return "form_submit"

    if _looks_like_scroll_event(et_norm, web_interaction):
        return "scroll_tracking"

    # We still keep the raw eventType counts elsewhere; classification is only for the audit scenarios.
    return None


def _extract_ee_event_records(payload: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Extract normalized event records from an /ee payload.
    Returns (records, issues).
    Issues include missing keys or malformed shapes.
    """
    issues: List[str] = []
    records: List[Dict[str, Any]] = []

    events = payload.get("events")
    if not isinstance(events, list) or len(events) == 0:
        issues.append("payload.events missing or empty")
        return records, issues

    for idx, ev in enumerate(events):
        if not isinstance(ev, dict):
            issues.append(f"events[{idx}] not an object")
            continue
        xdm = ev.get("xdm")
        if not isinstance(xdm, dict):
            issues.append(f"events[{idx}].xdm missing or not an object")
            continue

        et = xdm.get("eventType")
        web_interaction = _dig(xdm, ["web", "webInteraction"])
        commerce = _dig(xdm, ["commerce"])
        web_page_details = _dig(xdm, ["web", "webPageDetails"]) or _dig(xdm, ["web", "webPageDetails".lower()])

        rec = {
            "eventType": _normalize_event_type(et),
            "webInteraction": web_interaction if isinstance(web_interaction, dict) else None,
            "commerce": commerce if isinstance(commerce, dict) else None,
            "webPageDetails": web_page_details if isinstance(web_page_details, dict) else None,
        }

        if not rec["eventType"]:
            issues.append(f"events[{idx}].xdm.eventType missing/empty")

        rec["classified_as"] = _classify_ee_event(
            rec["eventType"],
            xdm,
            rec["webInteraction"],
            rec["commerce"],
            rec["webPageDetails"],
        )
        records.append(rec)

    return records, issues


async def _element_navigates_document(el) -> bool:
    """True when clicking this element would navigate the page (real-href anchor / submit button)."""
    try:
        meta = await el.evaluate(
            """(node) => {
              const tag = (node.tagName || '').toLowerCase();
              const href = String(node.getAttribute('href') || '').trim().toLowerCase();
              const type = String(node.getAttribute('type') || '').trim().toLowerCase();
              const inForm = !!node.closest('form');
              return { tag, href, type, inForm };
            }"""
        ) or {}
    except Exception:
        return True  # can't tell -> treat as navigating (conservative)
    tag = str(meta.get("tag") or "")
    href = str(meta.get("href") or "")
    if tag == "a":
        if not href or href.startswith("#") or href.startswith("javascript:"):
            return False
        return True  # absolute OR relative real href navigates the document
    if tag in ("button", "input"):
        el_type = str(meta.get("type") or "")
        # A button inside a form with no type defaults to submit -> navigates on many sites.
        if el_type == "submit" or (tag == "button" and not el_type and meta.get("inForm")):
            return True
    return False


# Nudge-phase guard limits (2026-07-03). Shared with tests via _nudge_stop_reason.
NUDGE_TIME_BUDGET_S = 25.0
NUDGE_MAX_ATTEMPTS = 15
NUDGE_MAX_CONSECUTIVE_FAILS = 5
# Visible candidates only — avoid 2s Playwright timeouts on hidden/overlay CTAs.
NUDGE_CLICK_TIMEOUT_MS = 5000


def _nudge_stop_reason(
    *,
    clicks_done: int,
    attempted: int,
    consecutive_fails: int,
    elapsed_s: float,
) -> Optional[str]:
    """Return why the nudge phase should stop now, or None to keep going.

    Guards a best-effort click phase from grinding through hundreds of failing
    candidates on hostile pages (seen live: mlb.com, 604 candidates all failing)."""
    if clicks_done >= 10:
        return "reached 10 successful clicks"
    if attempted >= NUDGE_MAX_ATTEMPTS:
        return f"reached attempt cap ({NUDGE_MAX_ATTEMPTS})"
    if elapsed_s >= NUDGE_TIME_BUDGET_S:
        return f"reached time budget ({NUDGE_TIME_BUDGET_S:.0f}s)"
    if consecutive_fails >= NUDGE_MAX_CONSECUTIVE_FAILS:
        return (
            f"{consecutive_fails} clicks failed in a row "
            "(page likely blocks automated interaction)"
        )
    return None


async def _try_click_interactions(page: Page, detection_run=None, url: str = "") -> None:
    """
    Best-effort click simulation to trigger webInteraction.linkClicks.
    Keep this conservative to avoid navigation storms.

    NAVIGATION GUARD (2026-07-02): only elements that keep the page put are clicked — real-href
    anchors and submit buttons are skipped. Previously this plain-clicked up to 10 CTAs including
    nav LINKS, which navigated the audited page away (seen live: vasopotweb clicked 'SHOP' ->
    landed on shop.html), making page_load report a false URL mismatch, blanking the /ee capture
    for the requested page, and pointing discovery at the WRONG page. A URL-change check after
    each click restores the requested page and stops the loop as a second line of defence.

    ``detection_run`` (interaction-detection run logger) records every attempt — this phase
    was previously invisible in the logs and burned minutes of click timeouts on
    bot-protected sites with no trace.
    """
    import time as _time

    nudge_started = _time.time()
    attempted = 0
    failed_attempts = 0
    consecutive_fails = 0
    skipped_nav = 0
    clicks_done = 0
    candidate_count = 0
    stop_reason = "all candidates processed"
    try:
        start_url = ""
        try:
            start_url = page.url or ""
        except Exception:
            start_url = ""
        candidates = await page.locator(CTA_LOCATOR_SELECTOR).all()
        candidates = await _filter_out_hashtag_style_links(candidates)
        candidate_count = len(candidates)
        if candidate_count <= 0:
            return

        if detection_run is not None:
            detection_run.detail_line(
                f"Nudge phase started: {candidate_count} click candidate(s) on {url or start_url}"
            )

        for el in candidates:
            _stop = _nudge_stop_reason(
                clicks_done=clicks_done,
                attempted=attempted,
                consecutive_fails=consecutive_fails,
                elapsed_s=_time.time() - nudge_started,
            )
            if _stop:
                stop_reason = _stop
                break
            try:
                txt = ""
                try:
                    txt = (await el.inner_text()).strip().lower()
                except Exception:
                    txt = ""
                if any(x in txt for x in ["logout", "sign out", "delete", "remove", "unsubscribe"]):
                    continue
                if await _element_navigates_document(el):
                    skipped_nav += 1
                    continue

                # Bring into view via JS first; skip hidden candidates instead of burning
                # Playwright scroll_into_view / click timeouts (seen live: multi-interaction AEP).
                try:
                    await el.evaluate(
                        "el => el.scrollIntoView({block: 'center', inline: 'nearest'})"
                    )
                except Exception:
                    pass
                await asyncio.sleep(0.15)
                try:
                    if not await el.is_visible(timeout=800):
                        continue
                except Exception:
                    continue

                attempted += 1
                t_click = _time.time()
                await el.scroll_into_view_if_needed(timeout=NUDGE_CLICK_TIMEOUT_MS)
                await asyncio.sleep(0.2)
                await el.click(timeout=NUDGE_CLICK_TIMEOUT_MS)
                clicks_done += 1
                consecutive_fails = 0
                if detection_run is not None:
                    detection_run.interaction_attempt(
                        url=url or start_url,
                        stage="nudge",
                        action="click",
                        label=txt,
                        index=attempted,
                        outcome="ok",
                        duration_s=_time.time() - t_click,
                        tracking="(nudge only - beacons evaluated at page level)",
                        interaction_type="cta",
                    )
                await asyncio.sleep(1)

                # Second line of defence: if a click still navigated (JS handler), go back to the
                # audited page and stop sampling — detection must observe the REQUESTED page.
                try:
                    if start_url and (page.url or "") != start_url:
                        await page.goto(start_url, wait_until="domcontentloaded", timeout=30000)
                        break
                except Exception:
                    break
            except Exception as click_exc:
                failed_attempts += 1
                consecutive_fails += 1
                if detection_run is not None:
                    detection_run.interaction_attempt(
                        url=url or start_url,
                        stage="nudge",
                        action="click",
                        label=txt,
                        index=attempted,
                        outcome="failed",
                        duration_s=_time.time() - t_click if attempted else None,
                        tracking=None,
                        note=str(click_exc),
                        interaction_type="cta",
                    )
                continue
    except Exception:
        return
    finally:
        if detection_run is not None and candidate_count > 0:
            detection_run.detail_line(
                f"Nudge phase done in {_time.time() - nudge_started:.1f}s ({stop_reason}): "
                f"{clicks_done} clicked OK, {failed_attempts} failed, "
                f"{skipped_nav} skipped (navigation links); "
                f"{attempted} of {candidate_count} candidate(s) tried"
            )


def _has_running_event_loop() -> bool:
    """Check if there is a running event loop in the current context."""
    try:
        loop = asyncio.get_running_loop()
        return loop.is_running() if loop else False
    except RuntimeError:
        return False


class AepWebSdkAuditEngine:
    """AEP Web SDK audit engine for Adobe Experience Platform detection."""

    # Hard time bound on the CTA stage. Multi-interaction AEP audits (~15–20 scopes) often
    # need more than 5 minutes of real clicks; keep room for forms/scroll after.
    CTA_ANALYSIS_TIMEOUT_SECONDS = 480  # 8 min; paired with the per-page AUDIT_MAX_AEP_CTA_CLICKS cap

    def __init__(self, db: Optional[Session] = None, shared_browser=None, shared_context=None):
        self.db = db
        self.audit_logger = None
        self.browser = shared_browser
        self.context = shared_context
        self.page = None
        self.owns_browser = shared_browser is None
        self._browser_lease = None
        self.audit_session_id = None
        # Base URL for multi-page audits; used for "first page only" rules (e.g., nav CTAs).
        self.base_url: Optional[str] = None
        self._stage_timer = None
        self._interaction_inventory: List[Dict[str, Any]] = []
        self._audit_data_layer_pushes: List[Dict[str, Any]] = []

    def _init_stage_timer(self) -> None:
        from core.audit.stage_timing import AuditStageTimer

        self._stage_timer = AuditStageTimer()

    def _init_classification_cache(self) -> None:
        from core.audit.interaction_classification_cache import InteractionClassificationCache

        self._classification_cache = InteractionClassificationCache()

    def _apply_interaction_filter_keys(self, scenarios):
        from core.audit.interaction_taxonomy import apply_interaction_filter_keys
        from core.audit.infrastructure_scenarios import is_aep_baseline_scenario_id

        result = apply_interaction_filter_keys(
            scenarios,
            session=getattr(self, "session", None),
            classification_cache=getattr(self, "_classification_cache", None),
        )
        for scenario in result:
            sid = str(scenario.get("scenario_id") or "")
            if is_aep_baseline_scenario_id(sid) and not str(
                scenario.get("interaction_filter_key") or ""
            ).strip():
                scenario["interaction_filter_key"] = "page_load"
        return result

    @staticmethod
    def _ensure_aep_scenario_results(
        scenario_results: List[Dict[str, Any]],
        detection_results: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Guarantee at least one diagnostic row when scoped filtering removes everything."""
        if scenario_results:
            return scenario_results
        return [
            {
                "scenario_id": "aep_audit_no_scoped_results",
                "scenario_title": "AEP Web SDK audit — no checks could be run",
                "status": "FAIL",
                "interaction_filter_key": "page_load",
                "evidence": [
                    f"alloy_present={bool(detection_results.get('alloy_object_present'))}",
                    f"interact_ee={bool(detection_results.get('has_interact_ee'))}",
                ],
                "details": (
                    "No AEP scenario rows were produced after interaction scoping. "
                    "Verify the page loaded in the audit browser and that Web SDK traffic was captured."
                ),
                "recommendation": (
                    "Re-run with Page Load in interaction scope, or confirm window.alloy and "
                    "/interact or /ee requests fire on the audited URL."
                ),
            }
        ]

    def _add_scoped_no_target_rows(self, scenarios, scope_runner):
        """Append INFO rows for in-scope interaction keys with no audit scenario on this page."""
        if not scope_runner or not getattr(scope_runner, "is_scoped", False):
            return scenarios
        url = ""
        for scenario in scenarios or []:
            if isinstance(scenario, dict) and scenario.get("source_url"):
                url = str(scenario.get("source_url") or "")
                break
        from core.audit.interaction_scope import emit_scoped_missing_interaction_rows

        gaps = emit_scoped_missing_interaction_rows(
            scenarios,
            scope_runner,
            url,
            session=getattr(self, "session", None),
        )
        if gaps and self.audit_logger:
            for row in gaps:
                key = str(row.get("interaction_filter_key") or "")
                self.audit_logger.info(
                    f"AEP scoped audit: no matching control found for '{key}' — emitted INFO row"
                )
        if not gaps:
            return scenarios
        return list(scenarios) + gaps

    @staticmethod
    def _dedupe_aep_internal_search_scenarios(
        scenarios: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Drop passive /ee search classification when the active search probe emitted a row."""
        has_active_probe = any(
            isinstance(s, dict)
            and str(s.get("scenario_id") or "").strip().lower() == "internal_search_tracking"
            for s in scenarios or []
        )
        if not has_active_probe:
            return list(scenarios or [])
        return [
            s
            for s in scenarios or []
            if not (
                isinstance(s, dict)
                and str(s.get("scenario_id") or "").strip().lower()
                == "aep_internal_search_classified"
            )
        ]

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
        if inventory:
            technical_details["interaction_inventory_count"] = len(inventory)
        if self.audit_logger:
            timer.log_summary(self.audit_logger, url)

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

    async def run_comprehensive_audit(
        self,
        url: str,
        audit_logger: AuditLogger,
        audit_session_id: str = None,
        base_url: str = None,
    ) -> Dict[str, Any]:
        """
        Run comprehensive AEP Web SDK audit on a website.
        """
        self.audit_logger = audit_logger
        self.audit_session_id = audit_session_id
        self.base_url = base_url or url
        self._init_stage_timer()
        self._init_classification_cache()
        self._interaction_inventory = []
        audit_logger.set_current_url(url)

        audit_logger.info(f"Starting AEP Web SDK audit for {url}")
        discovered_interactions: List[Dict[str, Any]] = []

        try:
            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled before browser initialization")
                return self._create_cancelled_result(url)

            await self._initialize_browser()

            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after browser initialization")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)

            detection_results = await self._detect_aep_websdk(url)
            from core.audit.step_tracker import (
                log_beacon_capture_step,
                log_interaction_detection_step,
                log_page_load_step,
                log_validation_step,
                STEP_VALIDATION,
            )

            requested_url = url if url.startswith(("http://", "https://")) else f"https://{url}"
            try:
                landed_url_after_detection = self.page.url or ""
            except Exception:
                landed_url_after_detection = ""
            requested_url_matched_landed_url = (
                _normalize_origin_path(requested_url) == _normalize_origin_path(landed_url_after_detection)
            )
            log_page_load_step(
                audit_logger,
                url,
                success=requested_url_matched_landed_url,
                reason=None if requested_url_matched_landed_url else "Requested URL did not match landed URL",
                final_url=landed_url_after_detection or url,
            )
            interact_urls = detection_results.get("interact_ee_requests") or []
            try:
                from core.interaction.crawl_logging import log_page_load_crawl

                log_page_load_crawl(
                    audit_logger,
                    url=url,
                    method="page_navigation",
                    tags_detected={
                        "aep_alloy": bool(detection_results.get("aep_alloy_detected")),
                        "aep_page_view": bool(detection_results.get("page_view_detected")),
                        "interact_requests": bool(interact_urls),
                    },
                    beacon_count=len(interact_urls),
                )
            except Exception:
                pass
            log_beacon_capture_step(
                audit_logger,
                url,
                beacon_urls=_beacon_urls_for_capture(interact_urls),
                success=bool(interact_urls),
                reason=None if interact_urls else "No AEP /interact or /ee requests captured",
            )
            if not requested_url_matched_landed_url:
                audit_logger.warning(
                    f"AEP URL verification mismatch: requested={requested_url}, landed={landed_url_after_detection or 'unknown'}"
                )

            if audit_session_id and self._is_audit_cancelled(audit_session_id):
                audit_logger.info("Audit cancelled after AEP detection")
                await self._cleanup_browser()
                return self._create_cancelled_result(url)

            from core.audit.orchestrator import AuditCancelledError

            try:
                pipeline_results, pipeline = await run_interaction_pipeline(
                    self,
                    url,
                    audit_logger,
                    build_aep_interaction_specs,
                )
            except AuditCancelledError:
                audit_logger.info("Audit cancelled during AEP interaction pipeline")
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
            from core.audit.interaction_scope import (
                filter_out_of_scope_interaction_scenarios,
                infrastructure_enabled,
            )
            from core.audit.infrastructure_scenarios import (
                AEP_BASELINE_SCENARIO_IDS,
                filter_out_infrastructure_scenarios,
            )

            run_infrastructure = infrastructure_enabled(scope_runner, audit_logger)

            page404_results = None
            if run_infrastructure and base_url:
                normalized_current = url.replace("https://", "").replace("http://", "").rstrip("/")
                normalized_base = base_url.replace("https://", "").replace("http://", "").rstrip("/")
                if normalized_current == normalized_base:
                    audit_logger.info("Running 404 error page tagging analysis (base URL only)...")
                    page404_results = await self._run_timed_stage(
                        "page404_tracking",
                        self._run_404_tracking_analysis(base_url),
                    )
                else:
                    self._skip_timed_stage("page404_tracking")

            # Generate scenario results
            scenario_results = self._generate_aep_scenario_results(
                detection_results, cta_results, form_results, scroll_results
            )
            if not run_infrastructure:
                scenario_results = filter_out_infrastructure_scenarios(
                    scenario_results,
                    preserve_ids=AEP_BASELINE_SCENARIO_IDS,
                )

            if cta_results:
                ui_cta_scenarios = [
                    s
                    for s in cta_results.get("cta_scenarios", [])
                    # Include PASS/WARN/FAIL CTA scenarios in the audit so Excel exports
                    # show every CTA tested (Option A).
                    if not s.get("csv_only", False)
                ]
                scenario_results.extend(ui_cta_scenarios)

            # Form: aggregate Form Start scenario added in _generate_aep_scenario_results when forms exist

            if page404_results:
                scenario_results.append(page404_results)

            if probe_scenarios:
                scenario_results.extend(probe_scenarios)

            if search_scenarios:
                scenario_results.extend(search_scenarios)

            extra_scroll = getattr(self, "_scroll_subtype_scenario_results", None) or []
            if extra_scroll:
                from core.interaction.probes.prescriptive_probe import (
                    enrich_scroll_subtype_scenarios_prescriptive,
                )

                scenario_results.extend(
                    enrich_scroll_subtype_scenarios_prescriptive(
                        extra_scroll,
                        page_datalayer_pushes=getattr(self, "_audit_data_layer_pushes", None) or [],
                        discovery_mode=getattr(self, "discovery_mode", "off") or "off",
                        audit_type="aep_websdk",
                    )
                )

            log_interaction_detection_step(
                audit_logger,
                url,
                cta_results=cta_results,
                form_results=form_results,
                probe_scenarios=probe_scenarios,
                scroll_results=scroll_results,
                scroll_subtype_scenarios=getattr(self, "_scroll_subtype_scenario_results", None) or None,
                search_scenarios=search_scenarios,
                scope_runner=scope_runner,
            )

            scenario_results = self._apply_interaction_filter_keys(scenario_results)
            scenario_results = self._dedupe_aep_internal_search_scenarios(scenario_results)
            scenario_results = filter_out_of_scope_interaction_scenarios(
                scenario_results,
                scope_runner,
                always_keep_scenario_ids=AEP_BASELINE_SCENARIO_IDS,
            )
            scenario_results = self._add_scoped_no_target_rows(scenario_results, scope_runner)
            # Every row carries heal_supported so the UI never offers "Auto Heal Now" on a
            # scenario with no fix recipe (e.g. 404 page tagging — infrastructure finding).
            from core.heal.aep.plan import stamp_heal_supported

            scenario_results = stamp_heal_supported(scenario_results)

            total_scenarios = len(scenario_results)
            passed_scenarios = len([s for s in scenario_results if s.get("status") == "PASS"])
            failed_scenarios = len([s for s in scenario_results if s.get("status") == "FAIL"])
            warning_scenarios = len([s for s in scenario_results if s.get("status") == "WARN"])
            # Surface INFO/ORPHAN too so the buckets reconcile with total_scenarios
            # (passed+failed+warning+info+orphan == total). INFO rows are neutral "N/A on this
            # site" findings; previously they were silently dropped from the reported counts,
            # leaving passed+failed+warning < total (e.g. coca-cola 13+9+4 = 26 vs total 29).
            info_scenarios = len([s for s in scenario_results if s.get("status") == "INFO"])
            orphan_scenarios = len([s for s in scenario_results if s.get("status") == "ORPHAN"])

            weighted_result = self._calculate_aep_weighted_score(scenario_results)
            health_score = weighted_result["health_score"]

            if health_score >= 90:
                overall_status = "COMPLETED"
            elif health_score >= 75:
                overall_status = "COMPLETED"
            elif health_score >= 60:
                overall_status = "WARN"
            elif health_score >= 40:
                overall_status = "WARN"
            else:
                overall_status = "FAIL"

            evidence_summary = self._generate_evidence_summary(detection_results, url)
            if cta_results:
                evidence_summary.update(
                    {
                        "cta_total_interactions": cta_results.get("total_interactions", 0),
                        "cta_successful_interactions": cta_results.get("successful_interactions", 0),
                    }
                )
            if form_results:
                evidence_summary.update(
                    {
                        "form_total_scenarios": form_results.get("total_scenarios", 0),
                        "forms_found": form_results.get("forms_found", 0),
                    }
                )

            technical_details = {
                "audit_type": "aep_websdk",
                "config_id": detection_results.get("config_id"),
                "aep_org_id": detection_results.get("aep_org_id"),
                "alloy_versions": ",".join((detection_results.get("implementation_details") or {}).get("versions") or []),
                "interact_ee_requests": detection_results.get("interact_ee_requests", []),
                "launch_scripts_detected": detection_results.get("launch_scripts", []),
                "category_scores": weighted_result.get("category_scores", {}),
                # Parity with the Adobe engine so the dashboard's category breakdown + health label
                # populate for AEP too (was missing -> AEP showed no numbers). category_breakdown uses
                # the same per-status shape; score_interpretation gives the Critical/Poor/.../Excellent label.
                "category_breakdown": weighted_result.get("category_scores", {}),
                "score_interpretation": self._aep_score_interpretation(health_score),
                # Per-page evidence to reduce "everything looks the same" in multi-URL exports
                "event_type_counts": detection_results.get("event_type_counts") or {},
                "page_names_found": detection_results.get("page_names_found") or [],
                "page_urls_found": detection_results.get("page_urls_found") or [],
                "site_sections_found": detection_results.get("site_sections_found") or [],
                "requested_url": requested_url,
                "landed_url_after_detection": landed_url_after_detection,
                "requested_url_matched_landed_url": requested_url_matched_landed_url,
            }
            if discovered_interactions:
                from core.interaction.discovery.discovery_engine import (
                    attach_discovery_metadata,
                )

                attach_discovery_metadata(technical_details, discovered_interactions)
            self._merge_stage_timings(technical_details, url)
            # Store per-URL scroll depth metrics so exports can show different values per page
            if scroll_results:
                technical_details["scroll_depth_analysis"] = {
                    "result": scroll_results.get("result"),
                    "scroll_events_count": scroll_results.get("scroll_events_count", 0),
                    "adobe_analytics_scroll_count": scroll_results.get("adobe_analytics_scroll_count", 0),
                    "adobe_analytics_scroll_pev2_count": scroll_results.get("adobe_analytics_scroll_pev2_count", 0),
                    "adobe_aa_scroll_milestones_summary": scroll_results.get("adobe_aa_scroll_milestones_summary", ""),
                    "adobe_aa_scroll_milestones": scroll_results.get("adobe_aa_scroll_milestones", {}),
                    "websdk_scroll_count": scroll_results.get("websdk_scroll_count", 0),
                    "websdk_scroll_percents": scroll_results.get("websdk_scroll_percents", []),
                    "websdk_scroll_buckets": scroll_results.get("websdk_scroll_buckets", []),
                    "websdk_scroll_event_samples": scroll_results.get("websdk_scroll_event_samples", []),
                    "websdk_scroll_milestones": scroll_results.get("websdk_scroll_milestones", {}),
                    "websdk_scroll_milestones_met_count": scroll_results.get("websdk_scroll_milestones_met_count", 0),
                    "websdk_scroll_milestones_all_met": scroll_results.get("websdk_scroll_milestones_all_met", False),
                    "websdk_scroll_milestones_summary": scroll_results.get("websdk_scroll_milestones_summary", ""),
                    "ga4_scroll_count": scroll_results.get("ga4_scroll_count", 0),
                    "ga4_scroll_percents": scroll_results.get("ga4_scroll_percents", []),
                }

            recommendations = self._generate_recommendations(detection_results, health_score)
            if cta_results:
                recommendations.extend(self._generate_cta_recommendations(cta_results))
            if not requested_url_matched_landed_url:
                recommendations.append(
                    "Requested URL did not match the landed URL during detection; verify redirects/canonical routing before treating this page audit as final."
                )

            log_validation_step(
                audit_logger,
                url,
                health_score=health_score,
                total_scenarios=total_scenarios,
                passed_scenarios=passed_scenarios,
                failed_scenarios=failed_scenarios,
                warning_scenarios=warning_scenarios,
                overall_status=overall_status,
            )

            return {
                "audit_session_id": audit_session_id,
                "url": url,
                "overall_status": overall_status,
                "health_score": health_score,
                "total_scenarios": total_scenarios,
                "passed_scenarios": passed_scenarios,
                "failed_scenarios": failed_scenarios,
                "warning_scenarios": warning_scenarios,
                "info_scenarios": info_scenarios,
                "orphan_scenarios": orphan_scenarios,
                "scenario_results": scenario_results,
                "evidence_summary": evidence_summary,
                "technical_details": technical_details,
                "recommendations": recommendations,
                "discovered_interactions": discovered_interactions,
            }

        except Exception as e:
            from core.audit.step_tracker import STEP_VALIDATION

            failing_step = audit_logger.step_tracker_for(url).current_step or STEP_VALIDATION
            audit_logger.log_flow_failure(
                failing_step,
                reason=f"AEP Web SDK audit failed: {str(e)}",
                evidence={"exception_type": type(e).__name__},
                url=url,
            )
            audit_logger.error(f"AEP Web SDK audit failed: {str(e)}")
            logger.exception(f"AEP Web SDK audit failed for {url}")
            raise

        finally:
            await self._cleanup_browser()

    @staticmethod
    def _has_valid_page_view_in_xdm(payload: Dict) -> Tuple[bool, List[str]]:
        """Check if payload has valid AEP page view: web.webPageDetails.pageViews.value=1 or eventType=web.webpagedetails.pageViews."""
        evidence: List[str] = []

        def _check_xdm(xdm: Any) -> bool:
            if not isinstance(xdm, dict):
                return False
            try:
                web = xdm.get("web")
                if isinstance(web, dict):
                    wpd = web.get("webPageDetails")
                    if isinstance(wpd, dict):
                        pv = wpd.get("pageViews")
                        if isinstance(pv, dict) and pv.get("value") == 1:
                            return True
                        if pv == 1:
                            return True
            except (AttributeError, TypeError):
                pass
            # Normalise the eventType on a separator-stripped form so the plural pageViews (Adobe's
            # canonical spelling), the singular pageView, and custom page-view / page_view (e.g. mlb.com)
            # ALL count as a valid page view — not just the exact lowercase plural. Mirrors
            # beacon_capture._AEP_PAGE_VIEW_EVENT_TYPES so this page-view scenario agrees with the
            # interaction-exclusion logic used everywhere else (BUG N1, 2026-07-01).
            et = xdm.get("eventType") or ""
            if re.sub(r"[^a-z0-9]", "", et.lower()) in {
                "webwebpagedetailspageview",
                "webwebpagedetailspageviews",
                "pageview",
                "pageviews",
            }:
                return True
            return False

        if isinstance(payload.get("events"), list):
            for ev in payload["events"]:
                if not isinstance(ev, dict):
                    continue
                xdm = ev.get("xdm")
                if _check_xdm(xdm):
                    evidence.append("web.webPageDetails.pageViews.value=1 or eventType=web.webpagedetails.pageViews in events[].xdm")
                    return True, evidence
        if isinstance(payload.get("xdm"), dict):
            if _check_xdm(payload["xdm"]):
                evidence.append("web.webPageDetails.pageViews.value=1 or eventType=web.webpagedetails.pageViews in xdm")
                return True, evidence
        return False, evidence

    def _is_audit_cancelled(self, audit_session_id: str) -> bool:
        """Check if audit session has been cancelled."""
        from core.audit.orchestrator import ComprehensiveAuditService
        return ComprehensiveAuditService.is_audit_cancelled(audit_session_id)

    def _create_cancelled_result(self, url: str) -> Dict[str, Any]:
        """Create result for cancelled audit."""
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
            "cancelled": True,
        }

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

    async def _initialize_browser(self):
        """Initialize Playwright browser and context."""
        if self.browser and self.context:
            self.page = await self.context.new_page()
            self.audit_logger.info("Using shared browser context")
            return

        if self.browser and not self.context:
            from core.browser.audit_browser import new_audit_browser_context

            self.audit_logger.info("Using shared browser with isolated audit context")
            self.context = await new_audit_browser_context(
                self.browser, audit_logger=self.audit_logger
            )
            self.page = await self.context.new_page()
            return

        from core.browser.pool import audit_browser_pool
        from core.browser.audit_browser import new_audit_browser_context

        self._browser_lease = await audit_browser_pool.checkout()
        self.playwright = self._browser_lease.playwright
        self.browser = self._browser_lease.browser
        self.owns_browser = False
        self.context = await new_audit_browser_context(
            self.browser, audit_logger=self.audit_logger
        )
        self.page = await self.context.new_page()
        self.audit_logger.info("Browser initialized from audit pool")

    async def _cleanup_browser(self):
        """Clean up browser resources."""
        if not _has_running_event_loop():
            return
        try:
            if self.page:
                await self.page.close()
                self.page = None
            if self.context:
                await self.context.close()
                self.context = None
            if self._browser_lease is not None:
                from core.browser.pool import audit_browser_pool

                await audit_browser_pool.checkin(self._browser_lease)
                self._browser_lease = None
                self.browser = None
                self.playwright = None
        except Exception as e:
            logger.debug(f"Error during browser cleanup: {e}")

    async def _detect_aep_websdk(self, url: str) -> Dict[str, Any]:
        """Detect AEP Web SDK: window.alloy + /interact or /ee, config ID from datastreamId/configId (URL or POST body)."""
        self.audit_logger.info(f"Starting AEP Web SDK detection for {url}")

        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        launch_scripts = []
        interact_ee_requests = []
        interact_ee_requests_with_timestamps = []  # Track requests with timestamps for duplicate detection
        xdm_payloads = []
        config_ids = []
        alloy_object_present = False
        websdk_detected_via_ee = False
        ee_requests: List[Dict[str, Any]] = []
        ee_event_records: List[Dict[str, Any]] = []
        ee_event_issues: List[str] = []
        ee_classification_counts: Dict[str, int] = {}
        ee_interact_calls = 0
        internal_search_attempted = False
        failed_requests = []  # Track failed /interact or /ee requests
        console_errors = []  # Track JavaScript console errors
        request_timestamps = []  # Track request timestamps for duplicate/excessive firing detection
        page_view_evidence = []  # Valid page view: web.webPageDetails.pageViews.value=1 or eventType
        event_type_counts: Dict[str, int] = {}
        page_names_found: List[str] = []
        page_urls_found: List[str] = []
        site_sections_found: List[str] = []
        implementation_detail_names: List[str] = []
        implementation_detail_versions: List[str] = []
        org_id_console: Optional[str] = None

        def _bump_event_type(et: Optional[str]) -> None:
            try:
                key = (et or "unknown").strip()
                if not key:
                    key = "unknown"
                event_type_counts[key] = event_type_counts.get(key, 0) + 1
            except Exception:
                pass

        def _bump_implementation_details(payload: Optional[Dict[str, Any]]) -> None:
            """
            Best-effort extraction of Alloy implementation details from /ee payloads.
            Expected shape (example):
              implementationDetails: { name: ".../alloy/reactor", version: "2.31.1+2.34.1", environment: "browser" }
            Some payloads may nest it under meta.implementationDetails.
            """
            try:
                if not isinstance(payload, dict):
                    return
                impl = payload.get("implementationDetails")
                if not isinstance(impl, dict):
                    meta = payload.get("meta")
                    if isinstance(meta, dict):
                        impl = meta.get("implementationDetails")
                if not isinstance(impl, dict):
                    # Some payloads nest implementationDetails under xdm or events[].xdm
                    xdm = payload.get("xdm")
                    if isinstance(xdm, dict) and isinstance(xdm.get("implementationDetails"), dict):
                        impl = xdm.get("implementationDetails")
                    else:
                        events = payload.get("events")
                        if isinstance(events, list):
                            for ev in events:
                                if not isinstance(ev, dict):
                                    continue
                                exdm = ev.get("xdm")
                                if not isinstance(exdm, dict):
                                    continue
                                exdm_impl = exdm.get("implementationDetails")
                                if isinstance(exdm_impl, dict):
                                    name = exdm_impl.get("name")
                                    version = exdm_impl.get("version")
                                    if isinstance(name, str) and name.strip():
                                        implementation_detail_names.append(name.strip())
                                    if isinstance(version, str) and version.strip():
                                        implementation_detail_versions.append(version.strip())
                        return

                name = impl.get("name")
                version = impl.get("version")

                if isinstance(name, str) and name.strip():
                    implementation_detail_names.append(name.strip())
                if isinstance(version, str) and version.strip():
                    implementation_detail_versions.append(version.strip())
            except Exception:
                return

        def _extract_page_fields_from_xdm(xdm: Any) -> None:
            """
            Best-effort extraction of page-identifying fields to make per-URL results more distinct.
            Looks for xdm.web.webPageDetails.name / URL / siteSection.
            """
            try:
                if not isinstance(xdm, dict):
                    return
                web = xdm.get("web")
                if not isinstance(web, dict):
                    return
                wpd = web.get("webPageDetails")
                if not isinstance(wpd, dict):
                    return
                name = wpd.get("name")
                if isinstance(name, str) and name.strip():
                    page_names_found.append(name.strip())
                page_url = wpd.get("URL") or wpd.get("url")
                if isinstance(page_url, str) and page_url.strip():
                    page_urls_found.append(page_url.strip())
                section = wpd.get("siteSection")
                if isinstance(section, str) and section.strip():
                    site_sections_found.append(section.strip())
            except Exception:
                pass

        async def handle_request(request):
            nonlocal websdk_detected_via_ee, ee_interact_calls
            url_str = request.url
            url_lower = url_str.lower()
            request_time = datetime.now(timezone.utc)

            # Detect Web SDK Edge Network calls via the strict, host-agnostic Edge PATH predicate
            # (services.aep_xdm_utils.is_aep_tracking_url — /ee/…/v{N}/(interact|collect)). Fix 3:
            # this REPLACES a former brittle substring test ("/ee/" in url, OR adobedc.net + "/ee")
            # that also counted Adobe housekeeping (/ee/v1/identity|privacy) and ANY first-party URL
            # containing "/ee/" as active Web SDK tracking. First-party CNAME edges still count (the
            # predicate is host-agnostic); Google's /pagead/interaction/ is correctly excluded. This
            # aligns the audit engine's /ee event-quality signals with quick_scan (single source of
            # truth) so the two detection engines no longer disagree on what counts as an Edge call.
            if is_aep_tracking_url(url_str):
                websdk_detected_via_ee = True  # type: ignore[misc]
                if "/interact" in url_lower.split("?", 1)[0]:  # interact vs collect; query stripped
                    ee_interact_calls += 1  # type: ignore[misc]
                if url_str not in interact_ee_requests:
                    interact_ee_requests.append(url_str)
                
                # Extract config_id from URL query parameters
                config_id_from_url = None
                try:
                    from urllib.parse import urlparse, parse_qs
                    parsed = urlparse(url_str)
                    params = parse_qs(parsed.query)
                    
                    # Check for datastreamId first (preferred), then fall back to configId
                    if "datastreamId" in params and params["datastreamId"]:
                        config_id_from_url = params["datastreamId"][0]
                    elif "configId" in params and params["configId"]:
                        config_id_from_url = params["configId"][0]
                    
                    if config_id_from_url:
                        config_ids.append(config_id_from_url)
                except Exception:
                    pass
                
                # Extract event records from POST body if available (eventType + payload timestamp)
                # This is required to detect duplicates even when requests are batched/delayed.
                event_type = None
                event_records: List[Dict[str, Optional[str]]] = []
                config_id_from_body = None
                
                if request.method == "POST":
                    try:
                        post_body = _request_post_body_str(request)
                        if post_body:
                            payload = json.loads(post_body)
                            
                            # Extract config_id from POST body if not found in URL
                            if not config_id_from_url:
                                # Check common Config ID field names in AEP payloads
                                # Direct fields
                                for field in ["configId", "datastreamId", "datasetId", "config_id", "datastream_id"]:
                                    if field in payload and payload[field]:
                                        config_id_from_body = str(payload[field])
                                        break
                                
                                # Nested in meta/config objects
                                if not config_id_from_body:
                                    if "meta" in payload and isinstance(payload["meta"], dict):
                                        for field in ["configId", "datastreamId", "datasetId"]:
                                            if field in payload["meta"] and payload["meta"][field]:
                                                config_id_from_body = str(payload["meta"][field])
                                                break
                                
                                if not config_id_from_body and "config" in payload and isinstance(payload["config"], dict):
                                    for field in ["configId", "datastreamId", "datasetId", "id"]:
                                        if field in payload["config"] and payload["config"][field]:
                                            config_id_from_body = str(payload["config"][field])
                                            break
                                
                                if config_id_from_body:
                                    config_ids.append(config_id_from_body)

                            # Common AEP Web SDK format: payload.events[].xdm
                            if isinstance(payload.get("events"), list):
                                for ev in payload["events"]:
                                    if not isinstance(ev, dict):
                                        continue
                                    xdm = ev.get("xdm")
                                    if not isinstance(xdm, dict):
                                        continue
                                    et = xdm.get("eventType")
                                    ts = xdm.get("timestamp")
                                    if et and not event_type:
                                        event_type = et
                                    event_records.append({"event_type": et, "event_ts": ts})
                                    _bump_event_type(et)
                                    _extract_page_fields_from_xdm(xdm)

                            # Fallback format: payload.xdm
                            if not event_records and isinstance(payload.get("xdm"), dict):
                                xdm = payload["xdm"]
                                et = xdm.get("eventType")
                                ts = xdm.get("timestamp")
                                if et and not event_type:
                                    event_type = et
                                event_records.append({"event_type": et, "event_ts": ts})
                                _bump_event_type(et)
                                _extract_page_fields_from_xdm(xdm)

                            # Last-resort: payload.eventType
                            if not event_type and payload.get("eventType"):
                                event_type = payload.get("eventType")
                    except (json.JSONDecodeError, KeyError, TypeError):
                        pass

                # Parse the /ee POST JSON and extract XDM fields from payload.events[].xdm. Already
                # inside the strict is_aep_tracking_url(url_str) branch, so the URL is a confirmed
                # Edge interact/collect call — only the POST-method check remains (Fix 3: dropped a
                # redundant brittle "/ee" substring gate).
                if request.method == "POST":
                    parsed = _safe_json_loads(_request_post_body_str(request))
                    if parsed is not None:
                        _bump_implementation_details(parsed)
                        records, issues = _extract_ee_event_records(parsed)
                        ee_event_records.extend(records)  # type: ignore[misc]
                        ee_event_issues.extend(issues)  # type: ignore[misc]
                        for r in records:
                            cls = r.get("classified_as")
                            if cls:
                                ee_classification_counts[cls] = ee_classification_counts.get(cls, 0) + 1  # type: ignore[misc]
                        ee_requests.append({  # type: ignore[misc]
                            "url": url_str,
                            "events_count": len(records),
                        })
                
                # Use config_id from URL first, then from POST body
                config_id = config_id_from_url or config_id_from_body
                
                interact_ee_requests_with_timestamps.append({
                    "url": url_str,
                    "timestamp": request_time,
                    "method": request.method,
                    "event_type": event_type,
                    "event_records": event_records,  # Event-level data for duplicate detection
                    "config_id": config_id,  # Store config_id for duplicate detection
                })
                request_timestamps.append(request_time)

            # Launch library (Launch or _satellite)
            if is_launch_script_url(url_str) or "adobedtm.com" in url_lower:
                if url_str not in launch_scripts:
                    launch_scripts.append(url_str)

            # Capture POST body for XDM (interact/collect) and extract Config ID
            if request.method == "POST" and is_aep_tracking_url(url_str):
                try:
                    post_body = _request_post_body_str(request)
                    if post_body:
                        try:
                            payload = json.loads(post_body)
                            xdm_payloads.append({"url": url_str[:100], "payload_keys": list(payload.keys())[:10]})
                            # Check for valid page view: web.webPageDetails.pageViews.value=1 or eventType=web.webpagedetails.pageViews
                            found, ev_list = AepWebSdkAuditEngine._has_valid_page_view_in_xdm(payload)
                            if found:
                                page_view_evidence.extend(ev_list)
                            # Extract page-identifying fields for per-URL distinct evidence
                            try:
                                if isinstance(payload.get("events"), list):
                                    for ev in payload.get("events") or []:
                                        if isinstance(ev, dict):
                                            _extract_page_fields_from_xdm(ev.get("xdm"))
                                elif isinstance(payload.get("xdm"), dict):
                                    _extract_page_fields_from_xdm(payload.get("xdm"))
                            except Exception:
                                pass
                            # Extract Config ID from POST body if not found in URL
                            if not config_ids:
                                # Check common Config ID field names in AEP payloads
                                config_id_from_body = None
                                
                                # Direct fields
                                for field in ["configId", "datastreamId", "datasetId", "config_id", "datastream_id"]:
                                    if field in payload and payload[field]:
                                        config_id_from_body = str(payload[field])
                                        break
                                
                                # Nested in meta/config objects
                                if not config_id_from_body:
                                    if "meta" in payload and isinstance(payload["meta"], dict):
                                        for field in ["configId", "datastreamId", "datasetId"]:
                                            if field in payload["meta"] and payload["meta"][field]:
                                                config_id_from_body = str(payload["meta"][field])
                                                break
                                
                                if not config_id_from_body and "config" in payload and isinstance(payload["config"], dict):
                                    for field in ["configId", "datastreamId", "datasetId", "id"]:
                                        if field in payload["config"] and payload["config"][field]:
                                            config_id_from_body = str(payload["config"][field])
                                            break
                                
                                if config_id_from_body:
                                    config_ids.append(config_id_from_body)
                        except json.JSONDecodeError:
                            pass
                except Exception:
                    pass

        async def handle_response(response):
            """Monitor responses for failed /interact or /ee requests."""
            url_str = response.url
            if is_aep_tracking_url(url_str):
                status = response.status
                if status >= 400:
                    failed_requests.append({
                        "url": url_str[:100],
                        "status": status,
                        "timestamp": datetime.now(timezone.utc)
                    })

        from core.interaction.detection_logger import get_run_for_logger

        detection_run = get_run_for_logger(self.audit_logger)

        async def handle_console(msg):
            """Capture console errors related to AEP Web SDK."""
            nonlocal org_id_console
            try:
                txt_full = msg.text or ""
            except Exception:
                txt_full = ""
            if txt_full and not org_id_console:
                m = ORG_ID_RE.search(txt_full)
                if m:
                    org_id_console = m.group(1)

            if msg.type == "error":
                text = msg.text.lower()
                # Check if error is related to AEP Web SDK, Alloy, or Launch
                if any(keyword in text for keyword in ["alloy", "adobe", "launch", "satellite", "websdk", "interact", "edge"]):
                    console_errors.append({
                        "text": msg.text[:200],
                        "type": msg.type,
                        "timestamp": datetime.now(timezone.utc)
                    })

            # Forward ALL error/warning console messages (not just Adobe ones) to the
            # interaction-detection detail log — blocked scripts / CSP / JS errors are
            # often the real reason an interaction fired no tracking.
            try:
                if detection_run is not None and msg.type in ("error", "warning"):
                    detection_run.console_event(url, msg.type, txt_full)
            except Exception:
                pass

        def handle_pageerror(err):
            """Uncaught page exceptions -> interaction-detection detail log."""
            try:
                if detection_run is not None:
                    detection_run.console_event(url, "pageerror", str(err))
            except Exception:
                pass

        self.page.on("request", handle_request)
        self.page.on("response", handle_response)
        self.page.on("console", handle_console)
        self.page.on("pageerror", handle_pageerror)

        try:
            nav_response = await self.page.goto(url, wait_until="domcontentloaded", timeout=60000)
            # Detect a bot/security block page (Akamai/Cloudflare/etc.). A block page loads
            # fine but is not the real site, so detection would silently look empty. Record it
            # so the audit result can say "site blocked us" rather than "site has no AEP".
            try:
                from core.interaction.block_detection import detect_block_from_page

                block = await detect_block_from_page(self.page, nav_response)
                if block.blocked:
                    self.audit_logger.warning(
                        f"AEP Web SDK: page appears BLOCKED — {block.reason}"
                    )
                    if detection_run is not None:
                        detection_run.line(f"PAGE BLOCKED: {block.reason}")
            except Exception as block_err:
                logger.debug("AEP block detection failed: %s", block_err)
            # Poll early for page-view /interact before cookie/scroll; ~5s post-goto budget when PV is fast
            loop = asyncio.get_running_loop()
            t_after_goto = loop.time()
            initial_pv_deadline = t_after_goto + 8.0
            while loop.time() < initial_pv_deadline:
                if page_view_evidence:
                    self.audit_logger.info("AEP Web SDK: page view evidence captured in initial window")
                    break
                await asyncio.sleep(0.25)
            if not page_view_evidence:
                self.audit_logger.info(
                    "AEP Web SDK: no page view evidence in first 8s after domcontentloaded; continuing detection"
                )
            elapsed = loop.time() - t_after_goto
            tail = max(0.0, 5.0 - elapsed)
            if tail > 0:
                await asyncio.sleep(tail)

            landed_url = self.page.url  # the page the audit must keep auditing (post-redirect)

            # Handle cookie consent
            try:
                for selector in ['button:has-text("Accept")', '[id*="accept"]', '.cookie-accept']:
                    try:
                        btn = self.page.locator(selector).first
                        if await btn.is_visible(timeout=1000):
                            await btn.click()
                            await asyncio.sleep(2)
                            break
                    except Exception:
                        continue
            except Exception:
                pass

            await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight / 2)")
            await asyncio.sleep(2)
            await self.page.evaluate("window.scrollTo(0, 0)")
            await asyncio.sleep(3)

            # Trigger interactions to encourage /ee events (best-effort).
            try:
                await _try_click_interactions(self.page, detection_run=detection_run, url=url)
            except Exception:
                pass
            # Fix 2 (2026-07-03): a nudge click can open a modal (seen live: troweprice
            # country picker) that then poisons DISCOVERY and CTA - their "visible
            # elements" become the modal's links. Close any overlay before moving on.
            # Exception (2026-07-13): an audit scoped TO overlay subtypes needs that very
            # element alive — escape_popup's JS removal deletes the probe's target node
            # (fullscreen_overlay matched 0 on the bench while bare Playwright matched 1).
            try:
                from core.interaction.cta_engine import check_popup_exists, escape_popup

                if _overlay_dismissal_skipped(getattr(self, "interaction_scope_runner", None)):
                    self.audit_logger.info(
                        "AEP Web SDK: overlay dismissal skipped — the audit scope targets "
                        "overlay subtypes whose probes need the overlay element intact"
                    )
                elif await check_popup_exists(self.page):
                    closed, method = await escape_popup(self.page)
                    if closed:
                        self.audit_logger.info(
                            f"AEP Web SDK: dismissed overlay left by interaction nudges (via {method})"
                        )
                        if detection_run is not None:
                            detection_run.detail_line(
                                f"Overlay dismissed via {method} (after nudge phase)"
                            )
            except Exception:
                pass
            try:
                from core.audit.interaction_scope import internal_search_enabled

                scope_runner = getattr(self, "interaction_scope_runner", None)
                if internal_search_enabled(scope_runner, self.audit_logger):
                    internal_search_attempted = await _try_internal_search(self.page)  # type: ignore[misc]
                else:
                    internal_search_attempted = False
            except Exception:
                internal_search_attempted = False

            # The nudges above (best-effort clicks + typing into site search) can NAVIGATE the tab —
            # e.g. a GET search form lands on /search?q=test — and every stage after this point
            # (discovery, CTA, forms, scroll, probes) would then audit the wrong page. Restore the
            # landed page if we drifted. Duplicate detection is unaffected: its window is 1 second
            # and this reload happens much later than the original page view.
            try:
                await asyncio.sleep(2.0)  # let the last nudge's beacons flush before restoring
                if not _audit_page_urls_equivalent(self.page.url, landed_url):
                    self.audit_logger.info(
                        f"AEP Web SDK: interaction nudges navigated to {self.page.url}; restoring {landed_url}"
                    )
                    await self.page.goto(landed_url, wait_until="domcontentloaded", timeout=30000)
                    await asyncio.sleep(2.0)
            except Exception:
                pass

            # Wait for network to settle to ensure all POST requests are captured
            try:
                await self.page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                # Network may not settle within timeout, continue anyway
                pass
            
            # Additional wait to ensure POST body extraction completes
            await asyncio.sleep(2)

            # Poll window.alloy and Launch; globals often register after network idle (redirect, CMP, late rules)
            js_check: Dict[str, Any] = {}
            alloy_object_present = False
            launch_present = False
            aep_org_id = None
            loop_tm = asyncio.get_running_loop()
            alloy_launch_deadline = loop_tm.time() + 12.0
            while loop_tm.time() < alloy_launch_deadline:
                try:
                    raw = await self.page.evaluate("""
                        () => ({
                            hasAlloy: typeof window.alloy !== 'undefined',
                            hasAlloyNS: Array.isArray(window.__alloyNS) && window.__alloyNS.length > 0,
                            hasSatellite: typeof window._satellite !== 'undefined',
                            hasAdobe: typeof window.adobe !== 'undefined',
                            has_alloy_configured: typeof window.alloy === 'function',
                            aep_org_id: (window._satellite && window._satellite.company && window._satellite.company.orgId) ? window._satellite.company.orgId : null
                        })
                    """)
                    js_check = raw if isinstance(raw, dict) else {}
                except Exception as exc:
                    logger.debug("AEP Web SDK: js_check poll failed: %s", exc)
                    js_check = {}
                # Include __alloyNS (alloy's instance-name registry, set even when the Web SDK is given a
                # CUSTOM instance name so window.alloy is absent) — mirrors the quick_scan detector so the
                # audit engine no longer misses custom-named alloy instances (item 5b, 2026-07-01).
                alloy_object_present = bool(
                    js_check.get("hasAlloy")
                    or js_check.get("has_alloy_configured")
                    or js_check.get("hasAlloyNS")
                )
                launch_present = len(launch_scripts) > 0 or bool(js_check.get("hasSatellite"))
                aep_org_id = js_check.get("aep_org_id") if isinstance(js_check, dict) else None
                if alloy_object_present and launch_present:
                    self.audit_logger.info("AEP Web SDK: alloy and Launch detected within poll window")
                    break
                await asyncio.sleep(0.4)
            else:
                self.audit_logger.info(
                    "AEP Web SDK: alloy/Launch poll finished without both (launch_scripts=%s hasSatellite=%s alloy=%s)",
                    len(launch_scripts),
                    js_check.get("hasSatellite"),
                    alloy_object_present,
                )

            # Some sites populate _satellite.company.orgId late; wait briefly if missing.
            if not aep_org_id:
                try:
                    await self.page.wait_for_function(
                        "() => window._satellite && window._satellite.company && window._satellite.company.orgId",
                        timeout=5000,
                    )
                    aep_org_id = await self.page.evaluate(
                        "() => window._satellite.company.orgId"
                    )
                except Exception:
                    pass

            # Final fallback: parse Org ID from any console messages.
            if not aep_org_id and org_id_console:
                aep_org_id = org_id_console

            # AEP Web SDK: (Launch AND window.alloy) AND /interact or /ee
            has_launch_and_alloy = launch_present and alloy_object_present
            has_interact_ee = len(interact_ee_requests) > 0
            has_alloy_library = has_launch_and_alloy and has_interact_ee

            # Fix 3: also compute the UNIFIED presence verdict shared with quick_scan (single source
            # of truth, services.aep_presence.aep_websdk_present — the alloy global alone counts).
            # Recorded as evidence always; only ADOPTED as the presence gate when AEP_UNIFIED_PRESENCE
            # is on (default OFF -> has_alloy_library unchanged -> audit behaviour byte-identical).
            aep_present_unified = aep_websdk_present(
                has_alloy=alloy_object_present,
                has_launch=launch_present,
                has_interact_ee=has_interact_ee,
            )
            try:
                from env_defaults import env_aep_unified_presence_enabled
                _unified_on = env_aep_unified_presence_enabled()
            except Exception:
                _unified_on = False
            if _unified_on:
                has_alloy_library = aep_present_unified

            # Final config_id extraction after all network requests have been processed
            config_id = config_ids[0] if config_ids else None
            unique_impl_names = list(dict.fromkeys([x for x in implementation_detail_names if isinstance(x, str) and x.strip()]))
            unique_impl_versions = list(dict.fromkeys([x for x in implementation_detail_versions if isinstance(x, str) and x.strip()]))

            self.audit_logger.info(
                f"AEP Detection: launch_and_alloy={has_launch_and_alloy}, interact_ee={len(interact_ee_requests)}, "
                f"config_id={config_id}"
            )
            if aep_org_id:
                try:
                    self.audit_logger.info(f"AEP Org ID detected via _satellite: {aep_org_id}")
                except Exception:
                    pass
            if unique_impl_versions:
                try:
                    self.audit_logger.info(f"Alloy implementation version(s): {', '.join(unique_impl_versions)}")
                except Exception:
                    pass

            # Analyze tag firing behavior
            tag_firing_analysis = self._analyze_aep_tag_firing_behavior(
                interact_ee_requests_with_timestamps, config_ids, request_timestamps
            )
            
            # Analyze tracking stability
            stability_analysis = self._analyze_aep_tracking_stability(
                failed_requests, console_errors, js_check, alloy_object_present
            )

            # BUG N1 (2026-07-01): the network handler above reads /ee bodies via _request_post_body_str,
            # but a page view (or any event) delivered by navigator.sendBeacon to /ee/.../v1/collect is a
            # Blob that Chromium hides from Playwright (post_data AND post_data_buffer both None) — so it
            # was invisible to the page-view check, and aep_page_view read FAIL on sites whose page view
            # fires via sendBeacon (e.g. chipotle.com). The interaction probes already recover these via an
            # in-page hook (services.audit_sendbeacon_hook, installed on THIS context by
            # new_audit_browser_context); read that same hook here and feed any recovered /ee bodies
            # through the page-view check. Only runs when the readable path found nothing, and is fully
            # defensive so it can never break detection.
            if not page_view_evidence:
                # NOTE: do NOT re-import is_aep_tracking_url here. A function-local import shadows
                # the module-level name for the WHOLE enclosing function, which made the
                # handle_request/handle_response closures raise NameError on every network request
                # fired before this line ran — killing beacon capture during page load (2026-07-02).
                try:
                    sb_entries = await self.page.evaluate(
                        "() => (window.__aepSendBeaconCapture || []).map(function(e){"
                        " return {url: (e && e.url) || '', body: (e && e.body) || ''}; })"
                    )
                    for entry in sb_entries or []:
                        if not isinstance(entry, dict):
                            continue
                        sb_url = str(entry.get("url") or "")
                        sb_body = entry.get("body") or ""
                        if not (sb_url and sb_body and is_aep_tracking_url(sb_url)):
                            continue
                        try:
                            sb_payload = json.loads(sb_body)
                        except Exception:
                            continue
                        found, ev_list = AepWebSdkAuditEngine._has_valid_page_view_in_xdm(sb_payload)
                        if found:
                            page_view_evidence.extend(ev_list)
                            self.audit_logger.info(
                                "AEP Web SDK: page view evidence recovered from sendBeacon /collect (BUG N1 fix)"
                            )
                            break
                except Exception as exc:
                    logger.debug("AEP Web SDK: sendBeacon page-view recovery failed: %s", exc)

            has_valid_page_view = len(page_view_evidence) > 0
            # Align interact count with collected URLs (demdex /ee/v1/interact, edge /ee/.../interact).
            ee_interact_calls = count_ee_interact_requests(interact_ee_requests)

            return {
                "launch_scripts": launch_scripts,
                "alloy_object_present": alloy_object_present,
                "interact_ee_requests": interact_ee_requests,
                "interact_ee_requests_with_timestamps": interact_ee_requests_with_timestamps,
                "config_id": config_id,
                "config_ids": config_ids,  # Keep all config IDs for multiple datastream detection
                "aep_org_id": aep_org_id,
                "implementation_details": {
                    "names": unique_impl_names,
                    "versions": unique_impl_versions,
                },
                "xdm_payloads": xdm_payloads,
                "has_alloy_library": has_alloy_library,
                "aep_present_unified": aep_present_unified,
                "has_interact_ee": has_interact_ee,
                "js_check": js_check,
                "websdk_detected_via_ee": websdk_detected_via_ee,
                "ee_interact_calls": ee_interact_calls,
                "internal_search_attempted": internal_search_attempted,
                "ee_requests": ee_requests,
                "ee_event_records": ee_event_records[:500],  # cap to avoid huge DB payloads
                "ee_event_issues": ee_event_issues[:200],
                "ee_classification_counts": ee_classification_counts,
                "tag_firing_analysis": tag_firing_analysis,
                "stability_analysis": stability_analysis,
                "failed_requests": failed_requests,
                "console_errors": console_errors,
                "has_valid_page_view": has_valid_page_view,
                "page_view_evidence": page_view_evidence,
                "event_type_counts": event_type_counts,
                "page_names_found": list(dict.fromkeys(page_names_found))[:10],
                "page_urls_found": list(dict.fromkeys(page_urls_found))[:10],
                "site_sections_found": list(dict.fromkeys(site_sections_found))[:10],
            }

        except Exception as e:
            self.audit_logger.error(f"Error during AEP detection: {str(e)}")
            return {
                "alloy_object_present": False,
                "interact_ee_requests": [],
                "interact_ee_requests_with_timestamps": [],
                "config_id": None,
                "config_ids": [],
                "aep_org_id": None,
                "implementation_details": {"names": [], "versions": []},
                "xdm_payloads": [],
                "has_alloy_library": False,
                "aep_present_unified": False,
                "has_interact_ee": False,
                "js_check": {},
                "websdk_detected_via_ee": False,
                "ee_interact_calls": 0,
                "internal_search_attempted": False,
                "ee_requests": [],
                "ee_event_records": [],
                "ee_event_issues": ["detection_failed"],
                "ee_classification_counts": {},
                "tag_firing_analysis": {
                    "duplicate_events": False,
                    "multiple_datastreams": False,
                    "excessive_firing": False,
                },
                "stability_analysis": {
                    "has_failed_requests": False,
                    "has_console_errors": False,
                    "sdk_init_issues": True,  # True because detection failed
                },
                "failed_requests": [],
                "console_errors": [],
                "has_valid_page_view": False,
                "page_view_evidence": [],
                "event_type_counts": {},
                "page_names_found": [],
                "page_urls_found": [],
                "site_sections_found": [],
            }

    async def _run_cta_tracking_analysis(self, url: str) -> Optional[Dict]:
        """Run AEP Web SDK CTA tracking (web.webInteraction) with page-based analyzer."""
        try:
            from core.audit.interaction_scope import scoped_cta_filter_keys
            from core.interaction.cta_engine import run_cta_tracking_analysis_with_page
            from core.interaction.discovery.platform_utils import prescriptive_probe_context

            normalize = lambda u: (u or "").replace("https://", "").replace("http://", "").rstrip("/")
            include_nav_ctas = normalize(url) == normalize(self.base_url or url)
            prescriptive_mode, platform = prescriptive_probe_context(
                getattr(self, "discovery_mode", "off") or "off",
                "aep_websdk",
            )
            scope_runner = getattr(self, "interaction_scope_runner", None)
            return await run_cta_tracking_analysis_with_page(
                url,
                self.page,
                self.audit_logger,
                include_nav_ctas=include_nav_ctas,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                interaction_inventory=getattr(self, "_interaction_inventory", None),
                cta_filter_keys=scoped_cta_filter_keys(scope_runner),
            )
        except Exception as e:
            self.audit_logger.error(f"CTA tracking analysis failed: {e}")
            return None

    async def _run_form_tracking_analysis(self, url: str) -> Optional[Dict]:
        """Run form tracking analysis (reuses existing engine with AEP support)."""
        try:
            from core.interaction.form_engine import run_form_tracking_analysis
            from core.interaction.discovery.platform_utils import prescriptive_probe_context

            prescriptive_mode, platform = prescriptive_probe_context(
                getattr(self, "discovery_mode", "off") or "off",
                "aep_websdk",
            )
            results = await run_form_tracking_analysis(
                url,
                self.page,
                self.audit_logger,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
            )
            # Per-bulb addresses for forms (2026-07-05): capture each visible form's durable
            # selector while the page is still live, so _generate_aep_scenario_results can emit
            # one healable submit row per SPECIFIC form (same Phase-1 ladder the CTA rows use).
            if isinstance(results, dict) and int(results.get("forms_found", 0) or 0) > 0:
                try:
                    results["form_addresses"] = await self._capture_form_addresses()
                except Exception as exc:
                    self.audit_logger.warning(
                        f"Form selector capture failed (form rows will heal grouped): {exc}"
                    )
            return results
        except Exception as e:
            self.audit_logger.error(f"Form tracking analysis failed: {e}")
            return None

    async def _capture_form_addresses(self) -> List[Dict]:
        """Durable selector + label for each visible form — the per-bulb address for form rows.

        Mirrors form_tracking_engine's form enumeration (document order, offsetWidth/offsetHeight
        visibility, 1-based index) so ``form_index`` lines up with its ``scenario_results`` rows.
        Selector comes from the services.element_selector ladder (uniqueness-verified in-page).
        Capture must never break an audit: failures yield [] / selector-less entries, which heal
        grouped instead of per-element.
        """
        from core.interaction.element_selector import build_element_selector

        addresses: List[Dict] = []
        handles = await self.page.query_selector_all("form")
        index = 0
        for handle in handles:
            try:
                visible = await handle.evaluate("el => !!(el.offsetWidth || el.offsetHeight)")
            except Exception:
                visible = False
            if not visible:
                continue
            index += 1
            info = await build_element_selector(handle)
            try:
                form_meta = await handle.evaluate(
                    """(el) => {
                      const s = (x) => (typeof x === 'string' ? x : '');
                      const aria = s(el.getAttribute && el.getAttribute('aria-label'));
                      const id = s(el.getAttribute && el.getAttribute('id'));
                      const name = s(el.getAttribute && el.getAttribute('name'));
                      const findHeading = () => {
                        let cur = el;
                        for (let i = 0; i < 6 && cur; i++) {
                          const prev = cur.previousElementSibling;
                          if (prev) {
                            const h = prev.querySelector && prev.querySelector('h1,h2,h3,h4,h5,h6');
                            const txt = (h && (h.innerText || h.textContent)) || '';
                            if (txt && String(txt).trim().length >= 3) {
                              return String(txt).trim().slice(0, 120);
                            }
                          }
                          cur = cur.parentElement;
                        }
                        return '';
                      };
                      return {
                        label: aria || id || name || '',
                        section_heading: findHeading(),
                      };
                    }"""
                )
            except Exception:
                form_meta = {"label": "", "section_heading": ""}
            label = str((form_meta or {}).get("label") or "").strip() or f"Form {index}"
            section_heading = str((form_meta or {}).get("section_heading") or "").strip()
            addresses.append({
                "form_index": index,
                "selector": str(info.get("selector") or ""),
                "selector_source": str(info.get("source") or ""),
                "selector_unique": bool(info.get("unique")),
                "label": label,
                "section_heading": section_heading,
            })
        return addresses

    async def _run_scroll_depth_analysis(self, url: str) -> Optional[Dict]:
        """Run scroll depth analysis (reuses existing engine with Web SDK support)."""
        try:
            from core.interaction.scroll_engine import run_scroll_depth_analysis
            from core.interaction.scroll_probes.scroll_subtype_probes import (
                run_scroll_subtype_audits,
                scroll_subtype_keys_for_scope,
            )

            self._scroll_subtype_scenario_results = []
            scope_runner = getattr(self, "interaction_scope_runner", None)
            scope_keys = (
                set(scope_runner.interaction_scope or [])
                if scope_runner and scope_runner.is_scoped
                else None
            )
            run_vertical = scope_keys is None or "scroll" in scope_keys
            results = None
            if run_vertical:
                results = await run_scroll_depth_analysis(
                    self.page, url, self.audit_logger, audit_mode="aep_websdk"
                )
            subtype_keys = scroll_subtype_keys_for_scope(scope_keys)
            if scope_keys is not None:
                subtype_keys = {k for k in subtype_keys if k in scope_keys}
            vertical_scroll_evidence = None
            if results and int(results.get("websdk_scroll_count", 0) or 0) > 0:
                vertical_scroll_evidence = {
                    "vertical_scroll_present": True,
                    "websdk_scroll_count": int(results.get("websdk_scroll_count", 0)),
                    "websdk_scroll_milestones_summary": str(
                        results.get("websdk_scroll_milestones_summary") or ""
                    ),
                }
            if subtype_keys:
                self._scroll_subtype_scenario_results = await run_scroll_subtype_audits(
                    self.page,
                    url=url,
                    audit_logger=self.audit_logger,
                    subtype_keys=subtype_keys,
                    # F4: verdict from captured AEP tracking evidence, not DOM behavior alone
                    audit_mode="aep_websdk",
                    vertical_scroll_evidence=vertical_scroll_evidence,
                )
            return results
        except Exception as e:
            self.audit_logger.error(f"Scroll depth analysis failed: {e}")
            return None

    async def _run_interaction_probes(self, url: str) -> List[Dict[str, Any]]:
        """Run lightweight interaction probes (phone, dropdown, etc.) for AEP audits."""
        try:
            from core.interaction.probes.runner import run_interaction_probes

            scope_runner = getattr(self, "interaction_scope_runner", None)
            scenarios = await run_interaction_probes(
                self.page,
                audit_logger=self.audit_logger,
                scope_runner=scope_runner,
                audit_type="aep_websdk",
                discovery_mode=getattr(self, "discovery_mode", "off") or "off",
                interaction_inventory=getattr(self, "_interaction_inventory", None),
                include_hover=False,
            )
            return self._apply_interaction_filter_keys(scenarios)
        except Exception as exc:
            self.audit_logger.warning(f"AEP interaction probes failed: {exc}")
            logger.warning("AEP interaction probes failed for %s: %s", url, exc)
            return []

    async def _run_hover_probe(self, url: str) -> List[Dict[str, Any]]:
        """Run hover probe before CTA/form stages mutate the page."""
        try:
            from core.audit.interaction_scope import (
                scoped_hover_subtype_keys,
                should_run_generic_hover,
            )
            from core.interaction.discovery.platform_utils import prescriptive_probe_context
            from core.interaction.probes.hover_probe import run_hover_probe
            from core.interaction.probes.hover_subtype_probes import run_hover_subtype_probes

            scope_runner = getattr(self, "interaction_scope_runner", None)
            prescriptive_mode, platform = prescriptive_probe_context(
                getattr(self, "discovery_mode", "off") or "off",
                "aep_websdk",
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
                        audit_type="aep_websdk",
                        prescriptive_mode=prescriptive_mode,
                        platform=platform,
                        interaction_inventory=inventory,
                    )
                )
            return self._apply_interaction_filter_keys(scenarios)
        except Exception as exc:
            self.audit_logger.warning(f"AEP hover probe failed: {exc}")
            logger.warning("AEP hover probe failed for %s: %s", url, exc)
            return []

    async def _run_internal_search_probe(self, url: str) -> List[Dict[str, Any]]:
        """Run internal site search probe for AEP audits (parity with Launch/GTM)."""
        try:
            from core.interaction.discovery.platform_utils import prescriptive_probe_context
            from core.interaction.probes.internal_search_probe import run_internal_search_probe

            prescriptive_mode, platform = prescriptive_probe_context(
                getattr(self, "discovery_mode", "off") or "off",
                "aep_websdk",
            )
            scenarios = await run_internal_search_probe(
                self.page,
                audit_logger=self.audit_logger,
                audit_type="aep_websdk",
                prescriptive_mode=prescriptive_mode,
                platform=platform,
                interaction_inventory=getattr(self, "_interaction_inventory", None),
            )
            return self._apply_interaction_filter_keys(scenarios)
        except Exception as exc:
            self.audit_logger.warning(f"AEP internal search probe failed: {exc}")
            logger.warning("AEP internal search probe failed for %s: %s", url, exc)
            return []

    async def _run_404_tracking_analysis(self, base_url: str) -> Optional[Dict]:
        """Run 404 tracking analysis (already has Web SDK detection)."""
        try:
            from core.interaction.page404_engine import run_404_tracking_analysis
            return await run_404_tracking_analysis(
                base_url, self.audit_logger, audit_mode="aep"
            )
        except Exception as e:
            self.audit_logger.error(f"404 tracking analysis failed: {e}")
            return None

    def _normalize_payload_for_comparison(self, payload: Dict) -> str:
        """
        Normalize XDM payload by removing timestamp fields for duplicate comparison.
        Returns a JSON string representation that can be used for comparison.
        """
        if not payload:
            return ""
        
        # Create a deep copy to avoid modifying original
        import copy
        normalized = copy.deepcopy(payload)
        
        # Remove timestamp-related fields from various locations
        def remove_timestamps(obj):
            if isinstance(obj, dict):
                # Remove timestamp fields
                fields_to_remove = [
                    "timestamp", "localTime", "localTimezoneOffset",
                    "serverTimestamp", "clientTimestamp"
                ]
                for field in fields_to_remove:
                    obj.pop(field, None)
                
                # Recursively process nested objects
                if "xdm" in obj and isinstance(obj["xdm"], dict):
                    # Remove timestamp from xdm
                    obj["xdm"].pop("timestamp", None)
                    if "placeContext" in obj["xdm"]:
                        obj["xdm"]["placeContext"].pop("localTime", None)
                        obj["xdm"]["placeContext"].pop("localTimezoneOffset", None)
                
                # Process events array
                if "events" in obj and isinstance(obj["events"], list):
                    for event in obj["events"]:
                        if isinstance(event, dict) and "xdm" in event:
                            event["xdm"].pop("timestamp", None)
                            if "placeContext" in event["xdm"]:
                                event["xdm"]["placeContext"].pop("localTime", None)
                                event["xdm"]["placeContext"].pop("localTimezoneOffset", None)
                
                # Recursively process all nested dicts
                for key, value in obj.items():
                    remove_timestamps(value)
            elif isinstance(obj, list):
                for item in obj:
                    remove_timestamps(item)
        
        remove_timestamps(normalized)
        
        # Return sorted JSON string for consistent comparison
        return json.dumps(normalized, sort_keys=True)

    def _analyze_aep_tag_firing_behavior(
        self, 
        interact_ee_requests_with_timestamps: List[Dict], 
        config_ids: List[str],
        request_timestamps: List[datetime]
    ) -> Dict[str, Any]:
        """Analyze AEP Web SDK tag firing behavior for duplicate events, multiple datastreams, and excessive firing."""
        analysis = {
            "duplicate_events": False,
            "duplicate_page_view_events": False,
            "multiple_datastreams": False,
            "excessive_firing": False,
            "duplicate_count": 0,
            "unique_datastreams": [],
            "request_count": len(interact_ee_requests_with_timestamps),
        }
        
        # Setup dedicated duplicate detection log file
        from pathlib import Path
        logs_dir = Path("logs")
        logs_dir.mkdir(exist_ok=True)
        
        # Create duplicate detection log file
        audit_session_id = getattr(self, 'audit_session_id', None) or 'unknown'
        dup_log_file = logs_dir / f"duplicate_detection_{audit_session_id}.txt"
        dup_logger = logging.getLogger(f"duplicate_detection_{audit_session_id}")
        dup_logger.setLevel(logging.DEBUG)
        dup_logger.handlers.clear()  # Clear existing handlers
        
        # File handler for duplicate detection
        file_handler = logging.FileHandler(dup_log_file)
        file_handler.setLevel(logging.DEBUG)
        formatter = logging.Formatter(
            '%(asctime)s - [DUPLICATE_DETECTION] - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(formatter)
        dup_logger.addHandler(file_handler)
        
        # Also log to audit_logger if available
        audit_log = self.audit_logger if hasattr(self, 'audit_logger') and self.audit_logger else None
        
        # 1. Duplicate detection (AEP Web SDK)
        # Rule: same endpoint + same eventType + within 1 second => DUPLICATE
        # Use payload event timestamps (events[].xdm.timestamp) when available to avoid missing delayed/batched sends.
        def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
            if not ts:
                return None
            try:
                # Handles "2026-03-12T02:57:27.169Z" and variations
                ts_clean = ts.strip()
                # Remove 'Z' and replace with '+00:00' for fromisoformat
                if ts_clean.endswith("Z"):
                    ts_clean = ts_clean[:-1] + "+00:00"
                # Handle timestamps without timezone (assume UTC)
                elif "+" not in ts_clean and "-" not in ts_clean[-6:]:
                    ts_clean = ts_clean + "+00:00"
                return datetime.fromisoformat(ts_clean)
            except Exception as e:
                # Log parsing failures for debugging
                dup_logger.debug(f"Failed to parse timestamp '{ts}': {e}")
                if audit_log:
                    audit_log.log("DEBUG", f"Failed to parse timestamp '{ts}': {e}")
                return None

        seen_events: Dict[tuple, datetime] = {}  # (base_url, event_type_norm) -> last_seen_dt
        duplicate_count = 0
        total_events_processed = 0

        dup_logger.info("=" * 80)
        dup_logger.info("DUPLICATE DETECTION ANALYSIS STARTED")
        dup_logger.info(f"Total requests to analyze: {len(interact_ee_requests_with_timestamps)}")
        dup_logger.info("=" * 80)

        for req in interact_ee_requests_with_timestamps:
            url = req["url"]
            capture_dt: datetime = req["timestamp"]
            records = req.get("event_records") or []
            config_id = req.get("config_id")  # Get config_id from request

            # Normalize URL to only use path (ignore domain) for comparison
            # Only consider /interact or /ee path, not the domain
            from urllib.parse import urlparse
            parsed = urlparse(url)
            path = parsed.path  # Keep leading slash
            
            # Normalize path: extract just /interact or /ee (ignore sub-paths and domain)
            if '/interact' in path or path.endswith('/interact') or path.endswith('interact'):
                normalized_path = '/interact'
            elif '/ee' in path or path.startswith('/ee'):
                normalized_path = '/ee'  # All /ee/* variations become /ee
            else:
                normalized_path = '/interact'  # Default fallback

            # If we couldn't parse payload, fall back to a single event_type on the request
            if not records:
                records = [{"event_type": req.get("event_type", "unknown"), "event_ts": None}]

            # Detect duplicates within the same request too (events[] can contain repeats)
            seen_in_same_request = set()

            for r in records:
                total_events_processed += 1
                et_raw = r.get("event_type") if isinstance(r, dict) else None
                et_norm = (et_raw or "unknown").strip().lower()
                payload_dt = _parse_iso(r.get("event_ts") if isinstance(r, dict) else None)
                current_dt = payload_dt or capture_dt  # prefer payload timestamp

                # Comparison key: (normalized_path, config_id, event_type)
                # Domain is ignored, only path, config_id, and event_type matter
                config_id_key = config_id or "unknown"
                key = (normalized_path, config_id_key, et_norm)

                # Debug logging to dedicated file
                dup_logger.debug(f"Processing event #{total_events_processed}: path={normalized_path}, config_id={config_id_key}, eventType={et_norm}, "
                               f"payload_ts={r.get('event_ts') if isinstance(r, dict) else None}, "
                               f"parsed_dt={payload_dt}, using_dt={current_dt}")

                # Same-request duplication
                if key in seen_in_same_request:
                    duplicate_count += 1
                    analysis["duplicate_events"] = True
                    if _classify_ee_event(et_norm, {}, None, None, None) == "page_view":
                        analysis["duplicate_page_view_events"] = True
                    dup_logger.warning(f"⚠️  DUPLICATE DETECTED (same request): path={normalized_path}, config_id={config_id_key}, eventType={et_norm}")
                    if audit_log:
                        audit_log.log("WARNING", f"Duplicate detected (same request): path={normalized_path}, config_id={config_id_key}, eventType={et_norm}")
                    continue
                seen_in_same_request.add(key)

                if key in seen_events:
                    # Use absolute value to handle out-of-order processing
                    diff = abs((current_dt - seen_events[key]).total_seconds())
                    dup_logger.debug(f"Comparing with previous: diff={diff:.3f}s, key={key}, "
                                   f"current={current_dt}, previous={seen_events[key]}")
                    if diff < 1.0:
                        duplicate_count += 1
                        analysis["duplicate_events"] = True
                        if _classify_ee_event(et_norm, {}, None, None, None) == "page_view":
                            analysis["duplicate_page_view_events"] = True
                        dup_logger.warning(f"⚠️  DUPLICATE DETECTED (cross-request): path={normalized_path}, config_id={config_id_key}, eventType={et_norm}, timeDiff={diff:.3f}s")
                        if audit_log:
                            audit_log.log("WARNING", f"Duplicate detected (cross-request): path={normalized_path}, config_id={config_id_key}, eventType={et_norm}, timeDiff={diff:.3f}s")
                    # Rolling window update always
                    seen_events[key] = current_dt
                else:
                    seen_events[key] = current_dt
        
        analysis["duplicate_count"] = duplicate_count
        
        # Summary logging
        dup_logger.info("=" * 80)
        dup_logger.info("DUPLICATE DETECTION SUMMARY")
        dup_logger.info(f"Total events processed: {total_events_processed}")
        dup_logger.info(f"Duplicates found: {duplicate_count}")
        dup_logger.info(f"Unique (base_url, eventType) combinations: {len(seen_events)}")
        dup_logger.info(f"Duplicate detection status: {'FAIL' if duplicate_count > 0 else 'PASS'}")
        dup_logger.info("=" * 80)
        
        if audit_log:
            audit_log.log("INFO", f"Duplicate detection summary: {duplicate_count} duplicates found out of {total_events_processed} events processed, "
                       f"{len(seen_events)} unique (base_url, eventType) combinations")
        
        # Clean up handler to prevent file locks
        dup_logger.removeHandler(file_handler)
        file_handler.close()
        
        # 2. Check for multiple datastream IDs
        unique_config_ids = list(set(config_ids))
        analysis["unique_datastreams"] = unique_config_ids
        if len(unique_config_ids) > 1:
            analysis["multiple_datastreams"] = True
        
        # 3. Check for excessive firing (more than 20 requests in 10 seconds)
        if len(request_timestamps) > 1:
            time_span = (request_timestamps[-1] - request_timestamps[0]).total_seconds()
            if time_span > 0 and len(request_timestamps) / time_span > 2.0:  # More than 2 requests per second
                if len(request_timestamps) > 20:  # And more than 20 total requests
                    analysis["excessive_firing"] = True
        
        return analysis

    def _analyze_aep_tracking_stability(
        self,
        failed_requests: List[Dict],
        console_errors: List[Dict],
        js_check: Dict,
        alloy_object_present: bool
    ) -> Dict[str, Any]:
        """Analyze AEP Web SDK tracking stability for failed requests, console errors, and SDK initialization issues."""
        analysis = {
            "has_failed_requests": len(failed_requests) > 0,
            "has_console_errors": len(console_errors) > 0,
            "sdk_init_issues": False,
            "failed_request_count": len(failed_requests),
            "console_error_count": len(console_errors),
            "error_details": [],
        }
        
        # Check SDK initialization issues
        if not alloy_object_present:
            analysis["sdk_init_issues"] = True
            analysis["error_details"].append("window.alloy not available")
        
        if js_check.get("hasAlloy") is False and js_check.get("has_alloy_configured") is False:
            analysis["sdk_init_issues"] = True
            if "window.alloy not available" not in analysis["error_details"]:
                analysis["error_details"].append("Alloy SDK not initialized")
        
        # Add failed request details
        if failed_requests:
            for req in failed_requests[:3]:  # Limit to first 3
                analysis["error_details"].append(f"Failed request: {req['status']} - {req['url']}")
        
        # Add console error details
        if console_errors:
            for err in console_errors[:3]:  # Limit to first 3
                analysis["error_details"].append(f"Console error: {err['text'][:100]}")
        
        return analysis

    def _generate_aep_scenario_results(
        self,
        detection: Dict,
        cta_results: Optional[Dict],
        form_results: Optional[Dict],
        scroll_results: Optional[Dict],
    ) -> List[Dict]:
        """Generate AEP-specific scenario results."""
        scenarios = []
        logger.info(
            "AEP Web SDK audit: omitting aep_websdk_ee_detected, aep_websdk_loaded, aep_tracking_stability, "
            "aep_ee_event_fields_valid, aep_scroll_tracking_classified from scenario results"
        )

        # Web SDK /ee signal still drives downstream /ee scenarios; no standalone /ee or alloy-loaded rows.
        websdk_ee = bool(detection.get("websdk_detected_via_ee"))
        ee_event_records = detection.get("ee_event_records") or []
        ee_event_issues = detection.get("ee_event_issues") or []
        ee_counts = detection.get("ee_classification_counts") or {}

        if websdk_ee:
            ee_interact_calls = int(detection.get("ee_interact_calls", 0) or 0)
            scenarios.append({
                "scenario_id": "aep_ee_interact_active",
                "scenario_title": "AEP /ee Interact Calls (active tracking)",
                "status": "PASS" if ee_interact_calls > 0 else "FAIL",
                "evidence": [f"/ee interact request(s): {ee_interact_calls}"],
                "details": (
                    f"Observed {ee_interact_calls} /ee interact call(s)"
                    if ee_interact_calls > 0
                    else "No /ee interact calls observed"
                ),
                "recommendation": "Active tracking detected" if ee_interact_calls > 0 else "Ensure sendEvent calls reach /ee/.../interact on user interactions",
            })

        # If /ee exists but no events -> WARN. If no /ee, these blocks are skipped (no standalone /ee FAIL row).
        if websdk_ee:
            scenarios.append({
                "scenario_id": "aep_ee_events_present",
                "scenario_title": "AEP /ee Event Payloads (events[].xdm)",
                "status": "PASS" if len(ee_event_records) > 0 else "WARN",
                "evidence": [
                    f"Extracted event records: {len(ee_event_records)}",
                    f"Payload issues: {len(ee_event_issues)}",
                ] + (ee_event_issues[:3] if ee_event_issues else []),
                "details": "Parsed /ee POST payload(s) and extracted events[].xdm" if len(ee_event_records) > 0 else "Found /ee requests but could not extract any events[].xdm records",
                "recommendation": "Event payloads look valid" if len(ee_event_records) > 0 else "Verify sendEvent payload includes events[].xdm with eventType and required objects",
            })

        # window.alloy AND Launch (_satellite) - both must be detected
        has_both_launch_and_alloy = detection.get("alloy_object_present") and (len(detection.get("launch_scripts", [])) > 0 or detection.get("js_check", {}).get("hasSatellite", False))
        scenarios.append({
            "scenario_id": "aep_alloy_launch",
            "scenario_title": "window.alloy AND Launch (_satellite)",
            "status": "PASS" if has_both_launch_and_alloy else "WARN",
            "evidence": (
                ["window.alloy present"] if detection.get("alloy_object_present") else []
            ) + (detection.get("launch_scripts", [])[:2] or []),
            "details": "window.alloy AND Launch both present" if has_both_launch_and_alloy else "Both window.alloy and Launch must be detected",
            "recommendation": "Both Alloy and Launch initialized" if has_both_launch_and_alloy else "Load both Launch and window.alloy for proper SDK detection",
        })

        # /interact or /ee requests (no Edge host). Derive from the LIVE request list, not the
        # boolean frozen inside _detect_aep_websdk: the network listener stays attached after the
        # detection window closes, so a site whose first Edge call fires late (post-consent/idle —
        # seen on ibm.com) grows interact_ee_requests AFTER has_interact_ee was computed. Using the
        # list keeps this row consistent with the beacon-capture step and aep_ee_interact_active.
        interact_ee_requests = detection.get("interact_ee_requests", []) or []
        has_interact_ee_live = bool(interact_ee_requests) or bool(detection.get("has_interact_ee"))
        scenarios.append({
            "scenario_id": "aep_interact_ee",
            "scenario_title": "AEP /interact or /ee Requests",
            "status": "PASS" if has_interact_ee_live else "FAIL",
            "evidence": [u[:80] + "..." for u in interact_ee_requests[:3]],
            "details": f"Found {len(interact_ee_requests)} /interact or /ee request(s)" if has_interact_ee_live else "No /interact or /ee requests detected",
            "recommendation": "Interact/ee requests firing" if has_interact_ee_live else "Verify config and sendEvent calls",
        })

        # AEP Config ID (from datastreamId)
        config_id = detection.get("config_id")
        scenarios.append({
            "scenario_id": "aep_config_id",
            "scenario_title": "AEP Config ID (datastream)",
            "status": "PASS" if config_id else "WARN",
            "evidence": [config_id] if config_id else [],
            "details": f"Config ID: {config_id}" if config_id else "Config ID not found in request",
            "recommendation": "Config is set" if config_id else "Configure datastream in AEP Data Collection",
        })

        # Page view (XDM)
        # Page view: requires web.webPageDetails.pageViews.value=1 or eventType=web.webpagedetails.pageViews
        # Derive from the LIVE evidence list (the request handler keeps appending to it after the
        # detection window closes — same late-Edge-call staleness as aep_interact_ee above).
        page_view_evidence = detection.get("page_view_evidence", []) or []
        page_view_valid = bool(page_view_evidence) or detection.get("has_valid_page_view", False)
        tag_firing_pv = detection.get("tag_firing_analysis", {}) or {}
        page_view_dup = bool(tag_firing_pv.get("duplicate_page_view_events"))
        xdm_payloads = detection.get("xdm_payloads", [])
        if page_view_valid and page_view_dup:
            pv_status = "WARN"
            pv_details = (
                "Valid page view detected but duplicate page-view /ee|/interact calls "
                "observed within 1 second — mistracked."
            )
            pv_rec = "Ensure only one page-view sendEvent fires per page load."
        elif page_view_valid:
            pv_status = "PASS"
            pv_details = (
                "Valid page view detected: web.webPageDetails.pageViews.value=1 or eventType=web.webpagedetails.pageViews"
            )
            pv_rec = "Page view events correctly configured"
        else:
            pv_status = "FAIL"
            pv_details = (
                "Page view not found. Ensure XDM includes web.webPageDetails.pageViews.value=1 or eventType=web.webpagedetails.pageViews"
            )
            pv_rec = "Add web.webPageDetails.pageViews.value=1 to XDM in sendEvent for page loads"
        aep_page_view_scenario = {
            "scenario_id": "aep_page_view",
            "scenario_title": "AEP Page View (web.webPageDetails.pageViews.value=1)",
            "status": pv_status,
            "evidence": page_view_evidence if page_view_evidence else [str(p) for p in xdm_payloads[:2]],
            "details": pv_details,
            "recommendation": pv_rec,
            "interaction_filter_key": "page_load",
        }
        from core.contract.data_layer_globals import NAMESPACE_ADOBE_DATA_LAYER
        from core.interaction.tracking_evidence import (
            aep_page_view_fallback_pushes,
            stamp_page_load_observed_evidence,
        )

        scenarios.append(
            stamp_page_load_observed_evidence(
                aep_page_view_scenario,
                beacons=[
                    str(url).strip()
                    for url in (interact_ee_requests or [])
                    if str(url or "").strip()
                ],
                datalayer_pushes=[
                    dict(push)
                    for push in (getattr(self, "_audit_data_layer_pushes", None) or [])
                    if isinstance(push, dict)
                ],
                fallback_pushes=aep_page_view_fallback_pushes(
                    page_view_valid=bool(page_view_valid),
                    page_view_evidence=page_view_evidence,
                ),
                data_layer_namespace=NAMESPACE_ADOBE_DATA_LAYER,
            )
        )

        # ------------------------------------------------------------------
        # Event classification scenarios (derived from /ee events)
        # These focus on whether the expected categories are present in /ee payloads.
        # ------------------------------------------------------------------
        if websdk_ee:
            def _status_for(key: str, required: bool = True) -> str:
                present = int(ee_counts.get(key, 0) or 0) > 0
                if present:
                    return "PASS"
                return "FAIL" if required else "INFO"

            # Click tracking aggregate — skip when per-button CTA probes ran (avoids duplicate summary row).
            click_total = int(ee_counts.get("cta_click", 0) or 0) + int(ee_counts.get("button_click", 0) or 0) + int(ee_counts.get("link_click", 0) or 0)
            per_button_cta = bool(
                cta_results
                and any(
                    str(s.get("scenario_id") or "").lower().startswith("aep_cta_")
                    for s in (cta_results.get("cta_scenarios") or [])
                )
            )
            if not per_button_cta:
                scenarios.append({
                    "scenario_id": "aep_click_tracking_classified",
                    "scenario_title": "AEP Click Tracking (web.webInteraction.linkClicks)",
                    "status": "PASS" if click_total > 0 else "FAIL",
                    "evidence": [
                        f"CTA clicks: {int(ee_counts.get('cta_click', 0) or 0)}",
                        f"Button clicks: {int(ee_counts.get('button_click', 0) or 0)}",
                        f"Link clicks: {int(ee_counts.get('link_click', 0) or 0)}",
                    ],
                    "details": "Click interactions were classified from /ee XDM payloads" if click_total > 0 else "No click interactions were classified from /ee payloads",
                    "recommendation": "Click tracking detected in /ee payloads" if click_total > 0 else "Ensure click interactions fire sendEvent with eventType=web.webInteraction.linkClicks and webInteraction context",
                })

            # Internal search: not every site has search -> INFO if absent
            scenarios.append({
                "scenario_id": "aep_internal_search_classified",
                "scenario_title": "AEP Internal Search Tracking",
                "status": _status_for("internal_search", required=False),
                "evidence": [f"Internal search events: {int(ee_counts.get('internal_search', 0) or 0)}"],
                "details": "Internal search events detected" if int(ee_counts.get("internal_search", 0) or 0) > 0 else "No internal search events detected in /ee payloads",
                "recommendation": (
                    "Search tracking detected"
                    if int(ee_counts.get("internal_search", 0) or 0) > 0
                    else (
                        "Search interaction was attempted but no internal_search event was classified; ensure search triggers sendEvent (eventType contains 'search' or xdm.siteSearch)."
                        if bool(detection.get("internal_search_attempted"))
                        else "If the site has internal search, ensure search interactions send an XDM eventType containing 'search' or set xdm.siteSearch"
                    )
                ),
            })

            # Form submit page-level summary. When per-form submit rows exist (with
            # newsletterForm-style metadata), skip this aggregate so the UI does not show a
            # second formSubmit with Metadata "Not Applicable".
            forms_found_for_submit = int((form_results or {}).get("forms_found", 0) or 0)
            form_addresses_for_submit = (form_results or {}).get("form_addresses") or []
            if forms_found_for_submit > 0 and form_addresses_for_submit:
                pass  # per-form aep_form_submit_{idx} rows carry status + metadata
            else:
                scenarios.append({
                    "scenario_id": "aep_form_submit_classified",
                    "scenario_title": "AEP Form Submit Tracking",
                    "status": _status_for("form_submit", required=False),
                    "evidence": [f"Form submit events: {int(ee_counts.get('form_submit', 0) or 0)}"],
                    "details": "Form submit events detected" if int(ee_counts.get("form_submit", 0) or 0) > 0 else "No form submit events detected in /ee payloads",
                    "recommendation": "Form submit tracking detected" if int(ee_counts.get("form_submit", 0) or 0) > 0 else "Ensure form submissions trigger sendEvent with a form-related eventType and relevant XDM context",
                    "interaction_filter_key": "form",
                })

            # Commerce: INFO if absent (not every site is e-commerce)
            commerce_total = int(ee_counts.get("add_to_cart", 0) or 0) + int(ee_counts.get("purchase", 0) or 0) + int(ee_counts.get("product_view", 0) or 0) + int(ee_counts.get("commerce", 0) or 0)
            scenarios.append({
                "scenario_id": "aep_commerce_events_classified",
                "scenario_title": "AEP Commerce Events",
                "status": "PASS" if commerce_total > 0 else "INFO",
                "evidence": [
                    f"Product views: {int(ee_counts.get('product_view', 0) or 0)}",
                    f"Add to cart: {int(ee_counts.get('add_to_cart', 0) or 0)}",
                    f"Purchases: {int(ee_counts.get('purchase', 0) or 0)}",
                ],
                "details": "Commerce-related events detected in /ee payloads" if commerce_total > 0 else "No commerce-related events detected in /ee payloads",
                "recommendation": "Commerce tracking detected" if commerce_total > 0 else "If the site is e-commerce, ensure commerce actions trigger sendEvent with commerce XDM fields and commerce-related eventType",
            })

        # Scroll depth (AEP Web SDK)
        if scroll_results:
            aa_pev2_n = int(scroll_results.get("adobe_analytics_scroll_pev2_count", 0) or 0)
            aa_ms_summary = (scroll_results.get("adobe_aa_scroll_milestones_summary") or "").strip()
            ws_ms_summary = (scroll_results.get("websdk_scroll_milestones_summary") or "").strip()
            websdk_n = int(scroll_results.get("websdk_scroll_count", 0) or 0)
            all_ms = bool(scroll_results.get("websdk_scroll_milestones_all_met"))
            evidence = [
                f"Scroll events: {scroll_results.get('scroll_events_count', 0)}",
                f"Adobe AA pev2 scroll: {aa_pev2_n}",
                f"WebSDK scroll: {websdk_n}",
            ]
            if aa_pev2_n > 0 and aa_ms_summary:
                evidence.append(f"Adobe AA pev2 depth milestones: {aa_ms_summary}")
            elif websdk_n > 0 and ws_ms_summary:
                evidence.append(f"WebSDK depth milestones: {ws_ms_summary}")
            details = "Scroll depth analysis completed for AEP Web SDK"
            if aa_pev2_n > 0 and aa_ms_summary:
                details = f"{details}. {aa_ms_summary}"
            elif websdk_n > 0 and ws_ms_summary:
                details = f"{details}. {ws_ms_summary}"
            rec_ok = "Scroll depth analysis completed successfully"
            rec_fail = (
                "No AEP /ee or /interact call was observed while scrolling. "
                "Implement scroll depth tracking with alloy sendEvent "
                "(eventType web.webinteraction.scroll)."
            )
            rec_partial = (
                "Web SDK scroll hits were captured but 25%/75%/100% depth was not all visible in payload "
                "(e.g. prop71/eVar171); confirm scroll milestones are sent in XDM or Analytics mapping."
            )
            # Vertical scroll Accurate requires scroll-shaped WebSDK /ee|/interact; else Dark Data.
            if websdk_n > 0:
                if not all_ms:
                    scenario_status = "WARN"
                    recommendation = rec_partial
                else:
                    scenario_status = "PASS"
                    recommendation = rec_ok
            else:
                scenario_status = "FAIL"
                recommendation = rec_fail

            scenarios.append({
                "scenario_id": "aep_scroll_depth",
                "scenario_title": "AEP Scroll Depth Tracking",
                "status": scenario_status,
                "evidence": evidence,
                "details": (
                    details
                    if websdk_n > 0
                    else "No AEP /ee or /interact scroll call (web.webinteraction.scroll) occurred while scrolling this page."
                ),
                "recommendation": recommendation,
                "interaction_filter_key": "scroll",
            })
            from core.interaction.discovery.platform_utils import prescriptive_probe_context

            prescriptive_mode, platform = prescriptive_probe_context(
                getattr(self, "discovery_mode", "off") or "off",
                "aep_websdk",
            )
            if prescriptive_mode:
                from core.interaction.probes.prescriptive_probe import enrich_scroll_scenario_prescriptive

                scenarios[-1] = enrich_scroll_scenario_prescriptive(
                    scenarios[-1],
                    scroll_events=scroll_results.get("scroll_events") or [],
                    platform=platform,
                )
            # Prescriptive enrich must never invent Accurate without scroll-shaped Edge evidence.
            if websdk_n <= 0 and str(scenarios[-1].get("status") or "").upper() == "PASS":
                scenarios[-1]["status"] = "FAIL"
                scenarios[-1]["details"] = (
                    "No AEP /ee or /interact scroll call (web.webinteraction.scroll) "
                    "occurred while scrolling this page."
                )
                scenarios[-1]["recommendation"] = rec_fail

        # Tag Firing Behavior Analysis (button/form-agnostic)
        tag_firing = detection.get("tag_firing_analysis", {})
        
        # Duplicate Events Detection
        if tag_firing.get("duplicate_events", False):
            scenarios.append({
                "scenario_id": "aep_duplicate_events",
                "scenario_title": "AEP Duplicate Event Detection",
                "status": "WARN",
                "evidence": [f"Found {tag_firing.get('duplicate_count', 0)} duplicate /interact or /ee request(s)"],
                "details": f"Duplicate events detected: {tag_firing.get('duplicate_count', 0)} duplicate request(s) found within 1 second",
                "recommendation": "Review event handlers to prevent duplicate sendEvent calls. Ensure events are not fired multiple times for the same action.",
            })
        else:
            scenarios.append({
                "scenario_id": "aep_duplicate_events",
                "scenario_title": "AEP Duplicate Event Detection",
                "status": "PASS",
                "evidence": [f"Total requests: {tag_firing.get('request_count', 0)}"],
                "details": "No duplicate /interact or /ee requests detected",
                "recommendation": "Event firing is clean - no duplicates detected",
            })
        
        # Multiple Datastream Detection
        unique_datastreams = tag_firing.get("unique_datastreams", [])
        if tag_firing.get("multiple_datastreams", False):
            scenarios.append({
                "scenario_id": "aep_multiple_datastreams",
                "scenario_title": "AEP Multiple Datastream Detection",
                "status": "WARN",
                "evidence": unique_datastreams[:5],  # Limit to first 5
                "details": f"Multiple datastream IDs detected: {', '.join(unique_datastreams)}",
                "recommendation": "Multiple datastreams detected. Verify if this is intentional. For most implementations, a single datastream per environment is recommended.",
            })
        elif len(unique_datastreams) == 1:
            scenarios.append({
                "scenario_id": "aep_multiple_datastreams",
                "scenario_title": "AEP Multiple Datastream Detection",
                "status": "PASS",
                "evidence": unique_datastreams,
                "details": f"Single datastream configured: {unique_datastreams[0]}",
                "recommendation": "Single datastream configured correctly",
            })
        
        # Excessive Firing Detection
        if tag_firing.get("excessive_firing", False):
            scenarios.append({
                "scenario_id": "aep_excessive_firing",
                "scenario_title": "AEP Excessive Event Firing",
                "status": "WARN",
                "evidence": [f"Total requests: {tag_firing.get('request_count', 0)}"],
                "details": f"Excessive event firing detected: {tag_firing.get('request_count', 0)} requests in short time period",
                "recommendation": "Review event handlers to prevent excessive sendEvent calls. Consider debouncing or throttling event triggers.",
            })
        else:
            scenarios.append({
                "scenario_id": "aep_excessive_firing",
                "scenario_title": "AEP Excessive Event Firing",
                "status": "PASS",
                "evidence": [f"Total requests: {tag_firing.get('request_count', 0)}"],
                "details": f"Event firing rate is normal: {tag_firing.get('request_count', 0)} request(s)",
                "recommendation": "Event firing rate is within acceptable limits",
            })

        # stability_analysis remains on detection for diagnostics; excluded from reported scenarios.

        # ------------------------------------------------------------------
        # AEP Form Start Tracking (only when forms exist; skip when no forms)
        # ------------------------------------------------------------------
        forms_found = form_results.get("forms_found", 0) if form_results else 0
        if form_results is not None and forms_found > 0:
            scenario_results = form_results.get("scenario_results", []) or []

            # AEP-only hits for formStart
            aep_formstart_results = [
                r for r in scenario_results
                if r.get("phase") == "formStart" and r.get("platform") == "AEP"
            ]

            forms_with_aep: Dict[int, int] = {}
            for r in aep_formstart_results:
                form_id = int(r.get("form", 0) or 0)
                if form_id not in forms_with_aep:
                    forms_with_aep[form_id] = 0
                forms_with_aep[form_id] += 1

            total_forms = len({r.get("form") for r in scenario_results if r.get("phase") == "formStart"})
            forms_with_aep_count = len(forms_with_aep)
            forms_with_duplicates = [fid for fid, cnt in forms_with_aep.items() if cnt > 1]

            if not detection.get("has_alloy_library"):
                form_status = "FAIL"
                form_details = (
                    f"Detected {total_forms} visible form(s), but AEP Web SDK was not detected "
                    "(missing Launch + window.alloy + /interact or /ee). Form start tracking cannot be validated."
                )
                form_reco = "Implement AEP Web SDK and ensure sendEvent fires (/interact or /ee) before validating form start tracking."
            else:
                if forms_with_aep_count == 0:
                    form_status = "FAIL"
                    form_details = (
                        f"Detected {total_forms} visible form(s), but none of the simulated formStart "
                        "interactions produced AEP Web SDK events. Form start is not tracked in AEP."
                    )
                    form_reco = "Configure AEP Web SDK sendEvent for form start (e.g., field focus/input)."
                else:
                    if forms_with_duplicates:
                        form_status = "WARN"
                        dup_list = ", ".join(str(fid) for fid in forms_with_duplicates)
                        form_details = (
                            f"Detected {total_forms} visible form(s); {forms_with_aep_count} form(s) "
                            "produced AEP events for formStart. Some forms appear to fire multiple "
                            f"events for a single formStart interaction (forms: {dup_list})."
                        )
                        form_reco = (
                            "Review AEP Web SDK form tracking rules to avoid generating multiple sendEvent "
                            "calls for a single form start."
                        )
                    else:
                        form_status = "PASS"
                        form_details = (
                            f"Detected {total_forms} visible form(s); {forms_with_aep_count} form(s) "
                            "produced AEP Web SDK events for formStart with no apparent duplicates."
                        )
                        form_reco = "Form start tracking via AEP Web SDK is implemented correctly."

            form_addresses = form_results.get("form_addresses") or []
            # Per-form aep_form_start_{idx} rows carry healable verdicts + metadata.
            # Skip the aggregate when addresses exist — same dedupe as form_submit_classified
            # so the UI does not show two formStart rows (INFO summary + per-form Dark Data).
            if not form_addresses:
                scenarios.append({
                    "scenario_id": "aep_form_start_tracking",
                    "scenario_title": "AEP Form Start Tracking",
                    "status": form_status,
                    "evidence": [
                        f"Forms detected (formStart attempts): {total_forms}",
                        f"AEP-tracked forms (formStart): {forms_with_aep_count}",
                        f"AEP formStart result entries: {len(aep_formstart_results)}",
                    ],
                    "details": form_details,
                    "recommendation": form_reco,
                    "interaction_filter_key": "form",
                    "expected_contract": {
                        "datalayer_event_name": "web.webinteraction.formStart",
                        "interaction_filter_key": "form",
                    },
                })

            # Per-form START + SUBMIT + validation + load/view + abandon rows.
            # Simulation phases in form_engine produce per-form AEP hits in scenario_results;
            # page-level ee_counts remain a fallback when a phase was not simulated (older runs).
            def _aep_hits_for(phase: str) -> Dict[int, int]:
                hits: Dict[int, int] = {}
                for r in scenario_results:
                    if r.get("phase") != phase or r.get("platform") != "AEP":
                        continue
                    if str(r.get("status") or "").upper() != "PASS":
                        continue
                    form_id = int(r.get("form", 0) or 0)
                    hits[form_id] = hits.get(form_id, 0) + 1
                return hits

            forms_with_aep_submit = _aep_hits_for("formSubmit")
            forms_with_aep_error = _aep_hits_for("fieldError")
            forms_with_aep_view = _aep_hits_for("formView")
            forms_with_aep_abandon = _aep_hits_for("formAbandon")

            form_start_events = int(ee_counts.get("form_start", 0) or 0)
            form_submit_events = int(ee_counts.get("form_submit", 0) or 0)
            form_error_events = int(ee_counts.get("form_error", 0) or 0)
            form_view_events = int(ee_counts.get("form_view", 0) or 0)
            form_abandon_events = int(ee_counts.get("form_abandon", 0) or 0)
            has_alloy = bool(detection.get("has_alloy_library"))
            for address in form_addresses:
                idx = int(address.get("form_index", 0) or 0)
                form_label = str(address.get("label") or "").strip() or f"Form {idx}"
                form_selector = str(address.get("selector") or "")
                form_section = str(address.get("section_heading") or "").strip()
                form_metadata = {
                    "selector": form_selector,
                    "selector_source": str(address.get("selector_source") or ""),
                    "selector_unique": bool(address.get("selector_unique")),
                    "control_label": form_label,
                    "interaction_kind": "form",
                }
                if form_section:
                    form_metadata["section_heading"] = form_section
                    form_metadata["nearest_heading"] = form_section

                def _phase_row(
                    *,
                    scenario_id: str,
                    title: str,
                    event_name: str,
                    sim_hits: int,
                    page_events: int,
                    present_ok_detail: str,
                    missing_detail: str,
                    missing_reco: str,
                    evidence_extra: str,
                ) -> Dict[str, Any]:
                    # Prefer this form's simulated /ee hit; fall back to page-level bucket.
                    tracked = sim_hits > 0 or page_events > 0
                    if not has_alloy:
                        status = "FAIL"
                        details = (
                            f'Form "{form_label}" is present but AEP Web SDK was not detected, '
                            "so this form phase cannot reach AEP."
                        )
                        reco = "Implement AEP Web SDK, then add form lifecycle tracking."
                    elif tracked:
                        status = "PASS"
                        details = present_ok_detail
                        reco = f"{title} tracking detected for this form."
                    else:
                        status = "FAIL"
                        details = missing_detail
                        reco = missing_reco
                    return {
                        "scenario_id": scenario_id,
                        "scenario_title": title,
                        "status": status,
                        "evidence": [
                            f"Form selector: {form_selector or '(none captured — heals grouped)'}",
                            evidence_extra,
                        ],
                        "details": details,
                        "recommendation": reco,
                        "interaction_filter_key": "form",
                        "element_metadata": dict(form_metadata),
                        "expected_contract": {
                            "datalayer_event_name": event_name,
                            "interaction_filter_key": "form",
                        },
                    }

                # Per-form START — same as other phases: prefer this form's simulation hit,
                # fall back to page-level /ee form_start (healed rules often fire during the
                # wider audit even when the form-engine window alone mis-attributes).
                start_hits = int(forms_with_aep.get(idx, 0) or 0)
                start_tracked = start_hits > 0 or form_start_events > 0
                if not has_alloy:
                    start_status = "FAIL"
                    start_details = (
                        f'Form "{form_label}" is present but AEP Web SDK was not detected, '
                        "so form-start interactions cannot reach AEP."
                    )
                    start_reco = "Implement AEP Web SDK, then add form-start tracking (sendEvent on field focus)."
                elif start_hits > 1:
                    start_status = "WARN"
                    start_details = (
                        f'Form "{form_label}" fired {start_hits} AEP events for a single '
                        "form-start interaction (duplicate tracking)."
                    )
                    start_reco = "Review form-start rules to avoid multiple sendEvent calls per interaction."
                elif start_tracked:
                    start_status = "PASS"
                    start_details = (
                        f'Form "{form_label}" tracked its form-start interaction in AEP '
                        f"(simulation hits={start_hits}, page form_start events={form_start_events})."
                    )
                    start_reco = "Form-start tracking works for this form."
                else:
                    start_status = "FAIL"
                    start_details = (
                        f'Form "{form_label}": no web.webinteraction.formStart in /ee payloads '
                        "during the audit — starting this form is not tracked."
                    )
                    start_reco = (
                        "Deploy a Web SDK rule that fires sendEvent when this form's fields "
                        "receive focus (Core focus event scoped to the form's fields)."
                    )
                scenarios.append({
                    "scenario_id": f"aep_form_start_{idx}",
                    "scenario_title": f'AEP Form Start - "{form_label}"',
                    "status": start_status,
                    "evidence": [
                        f"Form selector: {form_selector or '(none captured — heals grouped)'}",
                        f"AEP formStart simulation hits: {start_hits}; "
                        f"page form_start events: {form_start_events}",
                    ],
                    "details": start_details,
                    "recommendation": start_reco,
                    "interaction_filter_key": "form",
                    "element_metadata": dict(form_metadata),
                    "expected_contract": {
                        "datalayer_event_name": "web.webinteraction.formStart",
                        "interaction_filter_key": "form",
                    },
                })

                submit_sim = int(forms_with_aep_submit.get(idx, 0) or 0)
                scenarios.append(
                    _phase_row(
                        scenario_id=f"aep_form_submit_{idx}",
                        title=f'AEP Form Submit - "{form_label}"',
                        event_name="web.webinteraction.formSubmit",
                        sim_hits=submit_sim,
                        page_events=form_submit_events,
                        present_ok_detail=(
                            f'Form "{form_label}" produced a form-submit event in /ee '
                            f"(simulation hits={submit_sim}, page events={form_submit_events})."
                        ),
                        missing_detail=(
                            f'Form "{form_label}" produced no form-submit event in /ee payloads — '
                            "submissions of this form are not tracked in AEP."
                        ),
                        missing_reco=(
                            "Deploy a Web SDK rule that fires sendEvent on this form's submit "
                            "(Core submit event scoped to the form)."
                        ),
                        evidence_extra=(
                            f"Form-submit simulation AEP hits: {submit_sim}; "
                            f"page form_submit events: {form_submit_events}"
                        ),
                    )
                )

                error_sim = int(forms_with_aep_error.get(idx, 0) or 0)
                scenarios.append(
                    _phase_row(
                        scenario_id=f"aep_form_field_error_{idx}",
                        title=f'AEP Form Field Error - "{form_label}"',
                        event_name="web.webinteraction.formError",
                        sim_hits=error_sim,
                        page_events=form_error_events,
                        present_ok_detail=(
                            f'Form "{form_label}" produced a field-error / validation event in /ee '
                            f"(simulation hits={error_sim}, page events={form_error_events})."
                        ),
                        missing_detail=(
                            f'Form "{form_label}" produced no field-error event in /ee payloads — '
                            "visitors' validation errors in this form are not tracked in AEP."
                        ),
                        missing_reco=(
                            "Deploy a Web SDK rule on this form's fields (Core change event + an "
                            "invalid-field condition) so only REAL validation errors are sent."
                        ),
                        evidence_extra=(
                            f"Field-error simulation AEP hits: {error_sim}; "
                            f"page form_error events: {form_error_events}"
                        ),
                    )
                )

                view_sim = int(forms_with_aep_view.get(idx, 0) or 0)
                scenarios.append(
                    _phase_row(
                        scenario_id=f"aep_form_view_{idx}",
                        title=f'AEP Form View - "{form_label}"',
                        event_name="web.webinteraction.formView",
                        sim_hits=view_sim,
                        page_events=form_view_events,
                        present_ok_detail=(
                            f'Form "{form_label}" produced a form-view / form-load event in /ee '
                            f"(simulation hits={view_sim}, page events={form_view_events})."
                        ),
                        missing_detail=(
                            f'Form "{form_label}" produced no form-view event in /ee payloads — '
                            "AEP never learns this form was even seen."
                        ),
                        missing_reco=(
                            "Deploy a Web SDK rule that fires sendEvent once when this form "
                            "enters the viewport (enters-viewport event, firstEntry)."
                        ),
                        evidence_extra=(
                            f"Form-view simulation AEP hits: {view_sim}; "
                            f"page form_view events: {form_view_events}"
                        ),
                    )
                )

                abandon_sim = int(forms_with_aep_abandon.get(idx, 0) or 0)
                scenarios.append(
                    _phase_row(
                        scenario_id=f"aep_form_abandon_{idx}",
                        title=f'AEP Form Abandon - "{form_label}"',
                        event_name="web.webinteraction.formAbandon",
                        sim_hits=abandon_sim,
                        page_events=form_abandon_events,
                        present_ok_detail=(
                            f'Form "{form_label}" produced a form-abandon event in /ee '
                            f"(simulation hits={abandon_sim}, page events={form_abandon_events})."
                        ),
                        missing_detail=(
                            f'Form "{form_label}" produced no form-abandon event — visitors who '
                            "start this form and leave are invisible to AEP."
                        ),
                        missing_reco=(
                            "Deploy a Web SDK rule that fires when a visitor typed in this form, "
                            "never submitted it, and left the page (custom event with "
                            "started/submitted tracking)."
                        ),
                        evidence_extra=(
                            f"Form-abandon simulation AEP hits: {abandon_sim}; "
                            f"page form_abandon events: {form_abandon_events}"
                        ),
                    )
                )

        return scenarios

    def _map_aep_scenario_to_category(self, scenario_id: str, scenario_title: str) -> str:
        """Map AEP scenario to scoring category."""
        id_lower = scenario_id.lower()
        
        # Tag Firing Behavior (1.3×)
        if "duplicate" in id_lower or "multiple_datastream" in id_lower or "excessive_firing" in id_lower:
            return "Tag Firing Behavior"
        
        # Tracking Stability (1.1×)
        if "tracking_stability" in id_lower or "stability" in id_lower:
            return "Tracking Stability"
        
        # Tag Presence (1.5×)
        if "alloy" in id_lower or "interact" in id_lower or "config" in id_lower or "websdk" in id_lower:
            return "Tag Presence"
        
        # Page View (1.3×)
        if "page_view" in id_lower or "xdm" in id_lower:
            return "Page View"
        
        # Interaction (1.2×) — clicks/links/hover/dropdown/location/commerce, not just button/cta
        # (without these the click family fell through to the "Configuration" default, skewing the
        # category_breakdown the dashboard now reads).
        if any(k in id_lower for k in ("button", "cta", "click", "link", "hover", "dropdown", "location", "commerce")):
            return "Interaction"
        
        # Form (1.2×)
        if "form" in id_lower:
            return "Form"
        
        # Scroll (1.1×)
        if "scroll" in id_lower:
            return "Scroll"
        
        # Error (1.2×)
        if "404" in id_lower or "error" in id_lower:
            return "Error"
        
        return "Configuration"

    def _calculate_aep_weighted_score(self, scenario_results: List[Dict]) -> Dict:
        """Calculate weighted health score for AEP audit."""
        CATEGORY_WEIGHTS = {
            "Tag Presence": 1.5,
            "Configuration": 1.4,
            "Page View": 1.3,
            "Interaction": 1.2,
            "Form": 1.2,
            "Scroll": 1.1,
            "Error": 1.2,
            "Tag Firing Behavior": 1.3,
            "Tracking Stability": 1.1,
        }
        STATUS_POINTS = {"PASS": 1.0, "WARN": 0.5, "INFO": 0.0, "FAIL": 0.0}

        category_scenarios = {}
        for scenario in scenario_results:
            cat = self._map_aep_scenario_to_category(
                scenario.get("scenario_id", ""),
                scenario.get("scenario_title", ""),
            )
            if cat not in category_scenarios:
                category_scenarios[cat] = []
            category_scenarios[cat].append(scenario)

        total_weight = 0
        weighted_sum = 0.0
        category_scores = {}

        for category, scenarios in category_scenarios.items():
            weight = CATEGORY_WEIGHTS.get(category, 1.0)
            total_scenarios = len(scenarios)
            # INFO rows are NEUTRAL: an "N/A on this site" finding (e.g. no internal search box,
            # not an e-commerce site, no form submitted during the audit) emits INFO and must NOT
            # lower the health score. Exclude INFO from BOTH the numerator and the denominator.
            # A category that is ENTIRELY INFO is dropped from the weighted average altogether
            # (it neither adds weight nor sum) so a neutral category can't drag the score to 0.
            # Bug fix 2026-06-30: previously INFO sat in the denominator (pts/len(scenarios)) and
            # silently penalised the score (e.g. coca-cola 61 -> 80 once neutralised).
            scored = [s for s in scenarios if s.get("status") != "INFO"]
            scored_n = len(scored)
            pts = sum(STATUS_POINTS.get(s.get("status", "FAIL"), 0) for s in scored)
            if scored_n:
                cat_score = pts / scored_n
                total_weight += weight
                weighted_sum += cat_score * weight
                counts_toward_score = True
            else:
                # All-INFO (neutral): show full credit for display, exclude from the health score.
                cat_score = 1.0
                counts_toward_score = False
            # Full per-status breakdown — mirrors the Adobe engine's _calculate_weighted_score shape
            # (score_percentage / total / passed / warned / failed / orphaned / info) so AEP emits the
            # same category_breakdown fields the UI/exports expect, instead of the thin {score, weight}.
            # `total` stays the displayed row count (all statuses); `scored` is the scoring denominator.
            category_scores[category] = {
                "score": cat_score,
                "score_percentage": round(cat_score * 100, 2),
                "total": total_scenarios,
                "passed": sum(1 for s in scenarios if s.get("status") == "PASS"),
                "warned": sum(1 for s in scenarios if s.get("status") == "WARN"),
                "failed": sum(1 for s in scenarios if s.get("status") == "FAIL"),
                "orphaned": sum(1 for s in scenarios if s.get("status") == "ORPHAN"),
                "info": sum(1 for s in scenarios if s.get("status") == "INFO"),
                "scored": scored_n,
                "counts_toward_score": counts_toward_score,
                "weight": weight,
            }

        health_score = int(round((weighted_sum / total_weight * 100) if total_weight > 0 else 0))

        return {
            "health_score": health_score,
            "category_scores": category_scores,
        }

    @staticmethod
    def _aep_score_interpretation(health_score: int) -> Dict[str, Any]:
        """Health-score -> status/label/description, using the SAME bands + labels as the
        Launch engine (``core.audit.engines.launch``), so AEP emits the same
        'Critical/Poor/Fair/Good/Excellent' health label Adobe does."""
        if health_score >= 90:
            status, label, desc = "EXCELLENT", "Excellent", "All core Web SDK components implemented successfully"
        elif health_score >= 75:
            status, label, desc = "GOOD", "Good", "Minor gaps or isolated missing elements"
        elif health_score >= 60:
            status, label, desc = "FAIR", "Fair", "Key areas incomplete or partially configured"
        elif health_score >= 40:
            status, label, desc = "POOR", "Poor", "Several components missing or misfiring"
        else:
            status, label, desc = "CRITICAL", "Critical", "Major tracking failure; AEP data unreliable"
        return {"status": status, "label": label, "description": desc, "score": health_score}

    def _generate_evidence_summary(self, detection: Dict, url: str) -> Dict:
        """Generate evidence summary for AEP audit."""
        return {
            "url_audited": url,
            "launch_scripts_count": len(detection.get("launch_scripts", [])),
            "interact_ee_count": len(detection.get("interact_ee_requests", [])),
            "config_id": detection.get("config_id"),
            "audit_type": "aep_websdk",
        }

    def _generate_recommendations(self, detection: Dict, health_score: int) -> List[str]:
        """Generate recommendations based on detection and score."""
        recs = []
        if not detection.get("has_alloy_library"):
            recs.append("Implement AEP Web SDK with window.alloy and sendEvent to /interact or /ee")
        if not detection.get("has_interact_ee"):
            recs.append("Verify config and ensure sendEvent fires to /interact or /ee")
        if not detection.get("config_id"):
            recs.append("Configure datastream ID in AEP Data Collection property")
        if health_score < 60:
            recs.append("Review AEP Web SDK implementation guide for complete setup")
        return recs

    def _generate_cta_recommendations(self, cta_results: Dict) -> List[str]:
        """Generate CTA-specific recommendations."""
        recs = []
        total = cta_results.get("total_interactions", 0)
        success = cta_results.get("successful_interactions", 0)
        if total > 0:
            rate = success / total * 100
            if rate < 40:
                recs.append("Improve CTA/link tracking - low success rate for interaction events")
        return recs
