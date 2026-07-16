"""Scroll subtype audit scans (non-vertical scroll patterns)."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

_SCROLL_SUBTYPE_KEYS = frozenset(
    {
        "horizontal_scroll",
        "infinite_scroll",
        "sticky_scroll",
        "scroll_reveal_animation",
        "parallax_scroll",
    }
)

_SCENARIO_IDS = {
    "horizontal_scroll": "horizontal_scroll_tracking",
    "infinite_scroll": "infinite_scroll_tracking",
    "sticky_scroll": "sticky_scroll_tracking",
    "scroll_reveal_animation": "scroll_reveal_animation_tracking",
    "parallax_scroll": "parallax_scroll_tracking",
}


def _build_scenario(
    subtype_key: str,
    *,
    status: str,
    details: str,
    evidence: List[str],
    debug: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    return {
        "scenario_id": _SCENARIO_IDS.get(subtype_key, f"{subtype_key}_tracking"),
        "scenario_title": subtype_key.replace("_", " ").title() + " Tracking",
        "status": status,
        "details": details,
        "evidence": evidence,
        "recommendation": "Verify scroll/interaction analytics fire for this pattern.",
        "interaction_filter_key": subtype_key,
        "debug": debug or {},
    }


async def _finish_with_depth_scroll(page) -> None:
    """Complete the pattern's user journey to the page bottom INSIDE the capture window.

    Sticky/reveal/parallax are vertical-scroll patterns; their tracking story is the page's
    scroll-depth rule, and depth rules use near-bottom sentinels (footer enters-viewport,
    firstEntry per pageview). The pattern checks stop mid-page, so without this final leg
    the sentinel can never enter the viewport and a LIVE depth rule reads as missing
    tracking (no-flip ×3, 2026-07-13 scroll re-run — the per-subtype reloads alone were
    not enough). Horizontal scroll deliberately does NOT get this leg: a vertical depth
    beacon says nothing about horizontal engagement, and flipping it that way would be a
    false pass."""
    try:
        await page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
        await asyncio.sleep(2.0)
    except Exception:
        pass


async def _audit_horizontal_scroll(page) -> Dict[str, Any]:
    result = await page.evaluate(
        """async () => {
          const nodes = Array.from(document.querySelectorAll('*')).filter((el) => {
            try {
              const st = window.getComputedStyle(el);
              const ox = st.overflowX || st.overflow;
              return (ox === 'auto' || ox === 'scroll') && el.scrollWidth > el.clientWidth + 8;
            } catch (e) { return false; }
          }).slice(0, 3);
          let scrolled = 0;
          for (const el of nodes) {
            const before = el.scrollLeft;
            el.scrollLeft = Math.min(el.scrollWidth, el.scrollLeft + 200);
            if (el.scrollLeft !== before) scrolled += 1;
          }
          return { containers: nodes.length, scrolled };
        }"""
    )
    containers = int((result or {}).get("containers") or 0)
    scrolled = int((result or {}).get("scrolled") or 0)
    # Absent pattern → INFO (Not Present). Do not FAIL/Accurate empty pages.
    if containers <= 0:
        status = "INFO"
    elif scrolled > 0:
        status = "PASS"
    else:
        status = "WARN"
    return _build_scenario(
        "horizontal_scroll",
        status=status,
        details=f"Horizontal scroll containers={containers}, scrolled={scrolled}",
        evidence=[f"containers={containers}", f"scrolled={scrolled}"],
        debug=result,
    )


async def _audit_infinite_scroll(page) -> Dict[str, Any]:
    before = await page.evaluate("() => document.body.scrollHeight")
    await page.evaluate("() => window.scrollTo(0, document.body.scrollHeight)")
    await asyncio.sleep(2)
    await page.evaluate("() => window.scrollBy(0, window.innerHeight)")
    await asyncio.sleep(2)
    after = await page.evaluate("() => document.body.scrollHeight")
    grew = int(after or 0) > int(before or 0) + 50
    status = "PASS" if grew else "INFO"
    return _build_scenario(
        "infinite_scroll",
        status=status,
        details=f"Page height before={before}, after={after}",
        evidence=[f"height_growth={after - before}"],
        debug={"before": before, "after": after},
    )


async def _audit_sticky_scroll(page) -> Dict[str, Any]:
    result = await page.evaluate(
        """async () => {
          const candidates = Array.from(
            document.querySelectorAll('header, nav, [class*="sticky"], [class*="fixed"]')
          ).filter((el) => {
            try {
              const st = window.getComputedStyle(el);
              return st.position === 'sticky' || st.position === 'fixed';
            } catch (e) { return false; }
          }).slice(0, 2);
          const before = candidates.map((el) => {
            const r = el.getBoundingClientRect();
            return { top: r.top, visible: r.height > 0 };
          });
          window.scrollBy(0, 600);
          await new Promise((r) => setTimeout(r, 400));
          const after = candidates.map((el) => {
            const r = el.getBoundingClientRect();
            return { top: r.top, visible: r.height > 0 };
          });
          // Sticky/fixed: element remains in/near the viewport after scroll.
          let stuck = 0;
          for (let i = 0; i < candidates.length; i++) {
            const b = before[i];
            const a = after[i];
            if (!a || !a.visible) continue;
            if (Math.abs((a.top || 0) - (b.top || 0)) < 80) stuck += 1;
          }
          return { count: candidates.length, stuck, before, after };
        }"""
    )
    count = int((result or {}).get("count") or 0)
    stuck = int((result or {}).get("stuck") or 0)
    if count <= 0:
        status = "INFO"
    elif stuck > 0:
        status = "PASS"
    else:
        status = "WARN"
    # Do NOT finish-to-bottom here: that fires vertical scroll-depth /ee and false-PASSes
    # sticky as Accurate when only vertical scroll tracking exists (or when none does but
    # incidental edge traffic is miscounted). Sticky Accurate needs scroll XDM during the
    # sticky exercise itself.
    return _build_scenario(
        "sticky_scroll",
        status=status,
        details=f"Sticky/fixed candidates={count}, stuck={stuck}",
        evidence=[f"sticky_candidates={count}", f"stuck={stuck}"],
        debug=result,
    )


async def _audit_scroll_reveal(page) -> Dict[str, Any]:
    result = await page.evaluate(
        """async () => {
          const nodes = Array.from(document.querySelectorAll('[data-aos], [class*="reveal"], [class*="fade-in"], [class*="scroll-reveal"]')).slice(0, 3);
          let revealed = 0;
          for (const el of nodes) {
            el.scrollIntoView({ block: 'center' });
            await new Promise((r) => setTimeout(r, 300));
            const cls = String(el.className || '');
            if (/show|visible|in-view|aos-animate/i.test(cls)) revealed += 1;
          }
          return { candidates: nodes.length, revealed };
        }"""
    )
    candidates = int((result or {}).get("candidates") or 0)
    revealed = int((result or {}).get("revealed") or 0)
    if candidates <= 0:
        status = "INFO"
    elif revealed:
        status = "PASS"
    else:
        status = "WARN"
    return _build_scenario(
        "scroll_reveal_animation",
        status=status,
        details=f"Reveal candidates={candidates}, revealed={revealed}",
        evidence=[f"candidates={candidates}", f"revealed={revealed}"],
        debug=result,
    )


async def _audit_parallax_scroll(page) -> Dict[str, Any]:
    result = await page.evaluate(
        """async () => {
          const nodes = Array.from(document.querySelectorAll('[class*="parallax"], [data-parallax]')).slice(0, 2);
          const samples = [];
          for (const el of nodes) {
            const before = window.getComputedStyle(el).transform;
            window.scrollBy(0, 300);
            await new Promise((r) => setTimeout(r, 200));
            const after = window.getComputedStyle(el).transform;
            samples.push({ before, after, changed: before !== after });
          }
          return { candidates: nodes.length, samples };
        }"""
    )
    candidates = int((result or {}).get("candidates") or 0)
    changed = sum(1 for row in (result or {}).get("samples") or [] if row.get("changed"))
    if candidates <= 0:
        status = "INFO"
    elif changed:
        status = "PASS"
    else:
        status = "WARN"
    return _build_scenario(
        "parallax_scroll",
        status=status,
        details=f"Parallax candidates={candidates}, transform_changed={changed}",
        evidence=[f"candidates={candidates}", f"changed={changed}"],
        debug=result,
    )


_AUDIT_BY_KEY = {
    "horizontal_scroll": _audit_horizontal_scroll,
    "infinite_scroll": _audit_infinite_scroll,
    "sticky_scroll": _audit_sticky_scroll,
    "scroll_reveal_animation": _audit_scroll_reveal,
    "parallax_scroll": _audit_parallax_scroll,
}


def _count_adobe_launch_scroll_beacons(capture) -> tuple[int, int]:
    """Return (aa_b_ss_count, aa_pev2_scroll_count) from a capture window."""
    from core.interaction.scroll_engine import _aa_beacon_pev2, _aa_pev2_indicates_scroll

    aa_scroll = 0
    aa_pev2_scroll = 0
    for beacon in getattr(capture, "beacons", None) or []:
        url = str(getattr(beacon, "url", "") or "")
        if "/b/ss/" not in url:
            continue
        aa_scroll += 1
        pev2 = _aa_beacon_pev2(url, getattr(beacon, "post_data", "") or "")
        if _aa_pev2_indicates_scroll(pev2):
            aa_pev2_scroll += 1
    return aa_scroll, aa_pev2_scroll


def _apply_adobe_launch_tracking_verdict(scenario: Dict[str, Any], capture) -> Dict[str, Any]:
    """Rebase a scroll-subtype verdict on captured Adobe Launch /b/ss/ scroll evidence.

    PASS (Accurate) requires a classic Adobe Analytics ``/b/ss/`` beacon whose ``pev2``
    indicates scroll (e.g. ``scroll 75``) — aligned with vertical ``scroll_depth_tracking``
    in ``adobe_launch`` mode. Pattern-absent rows stay INFO (Not Present).
    """
    behavior_status = str(scenario.get("status") or "").upper()
    aa_scroll, aa_pev2_scroll = _count_adobe_launch_scroll_beacons(capture)
    evidence = list(scenario.get("evidence") or [])
    evidence.append(f"Adobe Analytics /b/ss/ during pattern: {aa_scroll}")
    evidence.append(f"Adobe Analytics pev2 scroll hits: {aa_pev2_scroll}")
    scenario["evidence"] = evidence
    scenario["tracking_count"] = aa_pev2_scroll
    scenario["adobe_analytics_scroll_count"] = aa_scroll
    scenario["adobe_analytics_scroll_pev2_count"] = aa_pev2_scroll

    if behavior_status == "INFO":
        scenario["status"] = "INFO"
        scenario["details"] = (
            f"{scenario.get('details', '')} — pattern not present on this page"
        ).strip(" —")
        scenario["recommendation"] = (
            "This scroll subtype was not detected on the page; no tracking expected."
        )
        return scenario

    if aa_pev2_scroll > 0:
        scenario["status"] = "PASS"
        scenario["details"] = (
            f"{scenario.get('details', '')} — Adobe Launch scroll beacon captured "
            f"(pev2 scroll on /b/ss/, hits={aa_pev2_scroll}) while exercising the pattern"
        ).strip(" —")
        return scenario

    if aa_scroll > 0:
        scenario["status"] = "FAIL"
        scenario["details"] = (
            f"{scenario.get('details', '')} — Adobe /b/ss/ fired during the pattern "
            "but no beacon had pev2 indicating a scroll hit (e.g. pev2=scroll 75)"
        ).strip(" —")
        scenario["recommendation"] = (
            "Configure Adobe Launch scroll rules to emit AppMeasurement scroll link hits "
            "(pev2 scroll) when this pattern is exercised."
        )
        return scenario

    if behavior_status in ("PASS", "WARN"):
        scenario["status"] = "FAIL"
        scenario["details"] = (
            f"{scenario.get('details', '')} — pattern present and exercised but NO Adobe "
            "Launch /b/ss/ scroll beacon fired"
        ).strip(" —")
        scenario["recommendation"] = (
            "Deploy Adobe Launch scroll tracking for this pattern "
            "(no /b/ss/ pev2 scroll beacon was captured while it ran)."
        )
    return scenario


def _apply_aep_tracking_verdict(scenario: Dict[str, Any], capture) -> Dict[str, Any]:
    """Rebase a scroll-subtype verdict on captured AEP tracking evidence (fix plan F4).

    PASS (Accurate) requires ``web.webinteraction.scroll`` XDM on an /ee or /interact call —
    not any incidental Edge beacon, and not DOM presence alone.
    Pattern-absent rows stay INFO (Not Present).
    """
    from core.interaction.probes.expected_signals import SIGNAL_SCROLL, _matches, _pushes

    behavior_status = str(scenario.get("status") or "").upper()
    tracked = int(getattr(capture, "interaction_count", 0) or 0)
    pushes = _pushes(capture) if capture is not None else []
    has_scroll_signal = _matches(SIGNAL_SCROLL, pushes)
    evidence = list(scenario.get("evidence") or [])
    evidence.append(f"AEP interaction tracking calls during pattern: {tracked}")
    evidence.append(
        f"web.webinteraction.scroll observed: {'yes' if has_scroll_signal else 'no'}"
    )
    scenario["evidence"] = evidence
    scenario["tracking_count"] = tracked

    if behavior_status == "INFO":
        scenario["status"] = "INFO"
        scenario["details"] = (
            f"{scenario.get('details', '')} — pattern not present on this page"
        ).strip(" —")
        scenario["recommendation"] = (
            "This scroll subtype was not detected on the page; no tracking expected."
        )
        return scenario

    if has_scroll_signal:
        scenario["status"] = "PASS"
        scenario["details"] = (
            f"{scenario.get('details', '')} — AEP scroll tracking captured "
            f"(web.webinteraction.scroll) while exercising the pattern"
        ).strip(" —")
        return scenario

    if tracked > 0:
        # Some Edge interaction fired, but not scroll-shaped → Dark for scroll subtypes.
        scenario["status"] = "FAIL"
        scenario["details"] = (
            f"{scenario.get('details', '')} — AEP /ee|/interact fired during the pattern "
            "but not as web.webinteraction.scroll"
        ).strip(" —")
        scenario["recommendation"] = (
            "Deploy AEP scroll tracking (eventType web.webinteraction.scroll) for this pattern."
        )
        return scenario

    if behavior_status in ("PASS", "WARN"):
        scenario["status"] = "FAIL"
        scenario["details"] = (
            f"{scenario.get('details', '')} — pattern present and exercised but NO AEP "
            "/ee or /interact scroll call fired"
        ).strip(" —")
        scenario["recommendation"] = (
            "Deploy AEP scroll/interaction tracking for this pattern "
            "(no /ee or /interact web.webinteraction.scroll was captured while it ran)."
        )
    return scenario


async def _reload_page_for_subtype_probe(page, url: str, subtype_key: str) -> None:
    """Fresh navigation before a subtype capture window (scroll rules are per-pageview)."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await asyncio.sleep(2.0)
    except Exception as nav_exc:
        logger.debug(
            "scroll subtype %s: pre-probe reload failed (%s); continuing on the current page state",
            subtype_key,
            nav_exc,
        )


async def _audit_subtype_with_tracking_capture(
    page,
    *,
    url: str,
    subtype_key: str,
    audit_fn,
) -> tuple[Dict[str, Any], Any]:
    from core.interaction.probes.beacon_capture import capture_tracking_during

    await _reload_page_for_subtype_probe(page, url, subtype_key)
    holder: Dict[str, Any] = {}

    async def _action(fn=audit_fn) -> None:
        holder["scenario"] = await fn(page)

    capture = await capture_tracking_during(page, _action)
    scenario = holder.get("scenario") or _build_scenario(
        subtype_key,
        status="FAIL",
        details="subtype audit produced no scenario",
        evidence=[],
    )
    return scenario, capture


async def run_scroll_subtype_audits(
    page,
    *,
    url: str,
    audit_logger=None,
    subtype_keys: Optional[Set[str]] = None,
    audit_mode: str = "",
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    keys = subtype_keys or set(_SCROLL_SUBTYPE_KEYS)
    scenarios: List[Dict[str, Any]] = []
    mode = str(audit_mode or "").strip().lower()
    aep_mode = mode == "aep_websdk"
    launch_mode = mode == "adobe_launch"

    for subtype_key in sorted(keys):
        key = str(subtype_key or "").strip().lower()
        audit_fn = _AUDIT_BY_KEY.get(key)
        if not audit_fn:
            continue
        attempt_started = time.time()
        try:
            if aep_mode or launch_mode:
                # Per-subtype page reload (live-found, 2026-07-12 scroll closure run):
                # deployed scroll rules fire once per pageview (enters-viewport
                # frequency=firstEntry), so five subtype probes sharing one page load can
                # feed at most ONE capture window — every later subtype false-FAILs. A fresh
                # navigation resets the rule's frequency state (and the scroll position) so
                # each subtype's own scrolling can earn its own beacon. The settle keeps
                # load-time beacons OUT of the capture window.
                scenario, capture = await _audit_subtype_with_tracking_capture(
                    page, url=url, subtype_key=key, audit_fn=audit_fn
                )
                if aep_mode:
                    scenario = _apply_aep_tracking_verdict(scenario, capture)
                else:
                    scenario = _apply_adobe_launch_tracking_verdict(scenario, capture)
                scenario["observed_contract"] = {
                    "datalayer_pushes": list(
                        getattr(capture, "datalayer_pushes", None) or []
                    ),
                    "beacons": [
                        {
                            "url": str(getattr(beacon, "url", "") or ""),
                            "post_data": str(getattr(beacon, "post_data", "") or ""),
                        }
                        for beacon in getattr(capture, "beacons", None) or []
                    ],
                }
            else:
                scenario = await audit_fn(page)
            scenarios.append(scenario)
            if audit_logger:
                from core.interaction.crawl_logging import log_probe_crawl
                from core.interaction.detection_logger import log_interaction_attempt

                log_probe_crawl(
                    audit_logger,
                    url=url,
                    stage="scroll_depth",
                    subtype_key=key,
                    method="scroll_subtype_scan",
                    matched_count=1,
                    probed_count=1,
                    extra={"status": scenario.get("status")},
                )
                status = str(scenario.get("status") or "").upper()
                tracking_summary = None
                if launch_mode:
                    aa = int(scenario.get("adobe_analytics_scroll_count") or 0)
                    pev2 = int(scenario.get("adobe_analytics_scroll_pev2_count") or 0)
                    tracking_summary = (
                        f"AA={aa}, pev2_scroll={pev2}, verdict={status}"
                    )
                log_interaction_attempt(
                    audit_logger,
                    url=url,
                    stage="scroll_depth",
                    action="scroll",
                    label=str(scenario.get("scenario_title") or key),
                    outcome=(
                        "ok"
                        if status == "PASS"
                        else "warn"
                        if status == "WARN"
                        else "failed"
                    ),
                    duration_s=max(0.0, time.time() - attempt_started),
                    tracking=tracking_summary or str(scenario.get("details") or status or None),
                    interaction_type=key,
                )
        except Exception as exc:
            logger.debug("scroll subtype %s failed: %s", key, exc)
            scenarios.append(
                _build_scenario(
                    key,
                    status="FAIL",
                    details=str(exc),
                    evidence=[str(exc)],
                )
            )
            if audit_logger:
                from core.interaction.detection_logger import log_interaction_attempt

                log_interaction_attempt(
                    audit_logger,
                    url=url,
                    stage="scroll_depth",
                    action="scroll",
                    label=key,
                    outcome="failed",
                    duration_s=max(0.0, time.time() - attempt_started),
                    tracking=None,
                    note=str(exc),
                    interaction_type=key,
                )
    return scenarios


def scroll_subtype_keys_for_scope(scope_keys: Optional[Set[str]]) -> Set[str]:
    if not scope_keys:
        return set(_SCROLL_SUBTYPE_KEYS)
    return {k for k in scope_keys if k in _SCROLL_SUBTYPE_KEYS}
