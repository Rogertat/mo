"""Scroll subtype audit scans (non-vertical scroll patterns)."""

from __future__ import annotations

import asyncio
import logging
import re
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
          // Dedicated horizontal strips only — do NOT use [class*="h-scroll"] (matches every
          // .h-scroll-card and inflates selector_hits without a real track).
          const DEDICATED =
            '#product-scroll, .horizontal-scroll-section, [data-horizontal-scroll], ' +
            '[class*="horizontal-scroll" i]';
          const TRACK_SEL =
            '.horizontal-scroll-track, [data-horizontal-track], ' +
            '.product-scroll-track, .swiper-wrapper, .slick-track, .embla__container';

          const dedicatedRoots = Array.from(document.querySelectorAll(DEDICATED));
          if (!dedicatedRoots.length) {
            return {
              containers: 0,
              scrolled: 0,
              selector_hits: 0,
              vertical_scrolled: false,
              dedicated_present: false,
              max_scroll: 0,
              after_left: 0,
            };
          }

          // Prefer real overflow-x tracks inside dedicated sections.
          const nodes = [];
          const seen = new Set();
          function pushNode(el) {
            if (!el || seen.has(el)) return;
            seen.add(el);
            nodes.push(el);
          }
          for (const root of dedicatedRoots) {
            root.querySelectorAll(TRACK_SEL).forEach(pushNode);
            try {
              const st = window.getComputedStyle(root);
              const ox = String(st.overflowX || st.overflow || '').toLowerCase();
              if ((ox === 'auto' || ox === 'scroll') && root.scrollWidth > root.clientWidth + 8) {
                pushNode(root);
              }
            } catch (e) {}
          }
          // Fallback: any overflow-x:auto descendant of dedicated roots.
          if (!nodes.length) {
            for (const root of dedicatedRoots) {
              for (const el of [root, ...root.querySelectorAll('*')]) {
                if (nodes.length >= 6) break;
                try {
                  const st = window.getComputedStyle(el);
                  const ox = String(st.overflowX || st.overflow || '').toLowerCase();
                  if ((ox === 'auto' || ox === 'scroll') && el.scrollWidth > el.clientWidth + 8) {
                    pushNode(el);
                  }
                } catch (e) {}
              }
            }
          }

          // Bring the first track into view so layout/scrollWidth is stable, then baseline Y
          // so this vertical nudge is NOT counted as vertical_scrolled during the exercise.
          if (nodes[0] && typeof nodes[0].scrollIntoView === 'function') {
            try {
              nodes[0].scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' });
            } catch (e) {
              try { nodes[0].scrollIntoView(true); } catch (e2) {}
            }
            await new Promise((r) => setTimeout(r, 250));
          }

          let scrolled = 0;
          let maxScrollSeen = 0;
          let afterLeftSeen = 0;
          const beforeY = (typeof window !== 'undefined' && window.scrollY) ? window.scrollY : 0;

          for (const el of nodes.slice(0, 4)) {
            try {
              if (!el || !el.isConnected) continue;
              // CSS scroll-behavior:smooth often prevents sync scrollLeft updates in Chromium
              // (live xerabank: scrolled=0 with smooth on). Force instant for the probe.
              const prevBehavior = el.style.scrollBehavior;
              el.style.scrollBehavior = 'auto';
              const max = Math.max(0, (el.scrollWidth || 0) - (el.clientWidth || 0));
              maxScrollSeen = Math.max(maxScrollSeen, max);
              const beforeLeft = Number(el.scrollLeft || 0);

              if (max > 8) {
                for (const frac of [0.25, 0.5, 0.75, 1.0]) {
                  const target = Math.min(max, Math.round(max * frac));
                  if (typeof el.scrollTo === 'function') {
                    el.scrollTo({ left: target, top: 0, behavior: 'instant' });
                  } else {
                    el.scrollLeft = target;
                  }
                  try { el.dispatchEvent(new Event('scroll', { bubbles: true })); } catch (e) {}
                  await new Promise((r) => setTimeout(r, 280));
                }
              } else {
                // Track present but not yet wider than viewport — still try a nudge + wheel.
                el.scrollLeft = beforeLeft + 320;
                try { el.dispatchEvent(new Event('scroll', { bubbles: true })); } catch (e) {}
                await new Promise((r) => setTimeout(r, 280));
              }

              // Wheel / arrow fallbacks for tracks that ignore programmatic scrollLeft.
              try {
                el.dispatchEvent(new WheelEvent('wheel', {
                  deltaX: 400, deltaY: 0, bubbles: true, cancelable: true,
                }));
              } catch (e) {}
              const root = el.closest?.(DEDICATED) || el.parentElement || document;
              const nextBtn = root.querySelector?.(
                '.carousel-next, .product-scroll-next, .horizontal-scroll-next, ' +
                '.swiper-button-next, .slick-next, [data-slide="next"], ' +
                'button[aria-label*="next" i], [class*="scroll-next" i]'
              );
              if (nextBtn && typeof nextBtn.click === 'function') {
                nextBtn.click();
                await new Promise((r) => setTimeout(r, 300));
              }

              const afterLeft = Number(el.scrollLeft || 0);
              afterLeftSeen = Math.max(afterLeftSeen, afterLeft);
              if (Math.abs(afterLeft - beforeLeft) > 4) scrolled += 1;
              el.style.scrollBehavior = prevBehavior;
            } catch (e) {}
          }

          // Give Alloy / Launch a beat to flush scroll beacons from the exercise.
          await new Promise((r) => setTimeout(r, 900));

          const afterY = (typeof window !== 'undefined' && window.scrollY) ? window.scrollY : 0;
          const vertical_scrolled = Math.abs(afterY - beforeY) > 60;
          return {
            containers: nodes.length,
            scrolled,
            selector_hits: dedicatedRoots.length,
            vertical_scrolled,
            dedicated_present: true,
            max_scroll: maxScrollSeen,
            after_left: afterLeftSeen,
          };
        }"""
    )
    containers = int((result or {}).get("containers") or 0)
    scrolled = int((result or {}).get("scrolled") or 0)
    selector_hits = int((result or {}).get("selector_hits") or 0)
    vertical_scrolled = bool((result or {}).get("vertical_scrolled"))
    dedicated_present = bool((result or {}).get("dedicated_present"))
    # Absent dedicated horizontal section → INFO (Not Present).
    if not dedicated_present or selector_hits <= 0:
        status = "INFO"
    elif scrolled > 0 or containers > 0:
        # Track found (and preferably moved). Tracking verdict is applied separately in AEP mode.
        status = "PASS" if scrolled > 0 else "WARN"
    else:
        status = "WARN"
    return _build_scenario(
        "horizontal_scroll",
        status=status,
        details=(
            "Horizontal scroll "
            f"dedicated_present={dedicated_present}, containers={containers}, "
            f"scrolled={scrolled}, selector_hits={selector_hits}, "
            f"max_scroll={int((result or {}).get('max_scroll') or 0)}, "
            f"after_left={int((result or {}).get('after_left') or 0)}, "
            f"vertical_scrolled={vertical_scrolled}"
        ),
        evidence=[
            f"dedicated_present={dedicated_present}",
            f"containers={containers}",
            f"scrolled={scrolled}",
            f"selector_hits={selector_hits}",
            f"max_scroll={int((result or {}).get('max_scroll') or 0)}",
            f"vertical_scrolled={vertical_scrolled}",
        ],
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
            document.querySelectorAll(
              'header, nav, [class*="sticky"], [class*="fixed"], [class*="navbar"], [class*="site-header"]'
            )
          ).filter((el) => {
            try {
              const st = window.getComputedStyle(el);
              if (st.position === 'sticky' || st.position === 'fixed') return true;
              const cls = String(el.className || '');
              return /sticky|fixed-top|navbar-fixed|is-stuck|headroom/i.test(cls);
            } catch (e) { return false; }
          }).slice(0, 4);
          const before = candidates.map((el) => {
            const r = el.getBoundingClientRect();
            return { top: r.top, visible: r.height > 0 };
          });
          const docH = Math.max(
            document.documentElement.scrollHeight || 0,
            document.body.scrollHeight || 0,
            window.innerHeight || 0
          );
          const maxScroll = Math.max(0, docH - window.innerHeight);
          // Short fixed scroll (600px) misses the 25% milestone on tall pages (e.g. home).
          const scrollTarget = Math.min(maxScroll, Math.max(600, Math.round(docH * 0.28)));
          window.scrollTo(0, scrollTarget);
          await new Promise((r) => setTimeout(r, 600));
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
            const delta = Math.abs((a.top || 0) - (b.top || 0));
            if (delta < 80) stuck += 1;
            // Fixed headers pinned to top: before≈0 and after≈0 counts as stuck even if
            // the element never moved relative to the viewport.
            else if ((b.top || 0) <= 24 && (a.top || 0) <= 24) stuck += 1;
          }
          return {
            count: candidates.length,
            stuck,
            before,
            after,
            scroll_target: scrollTarget,
            doc_height: docH,
          };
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
        details=(
            f"Sticky/fixed candidates={count}, stuck={stuck}, "
            f"scroll_target={int((result or {}).get('scroll_target') or 0)}"
        ),
        evidence=[f"sticky_candidates={count}", f"stuck={stuck}"],
        debug=result,
    )


async def _audit_scroll_reveal(page) -> Dict[str, Any]:
    result = await page.evaluate(
        """async () => {
          const nodes = Array.from(document.querySelectorAll(
            '[data-aos], [data-reveal-label], [data-reveal], [data-animate], ' +
            '[class*="reveal" i], [class*="fade-in" i], [class*="scroll-reveal" i], ' +
            '[class*="animate-on-scroll" i], [class*="aos" i]'
          )).slice(0, 6);
          let revealed = 0;
          for (const el of nodes) {
            el.scrollIntoView({ block: 'center' });
            await new Promise((r) => setTimeout(r, 300));
            const cls = String(el.className || '');
            const opacity = Number(window.getComputedStyle(el).opacity || 1);
            const transformed = String(window.getComputedStyle(el).transform || '');
            // Support common reveal naming styles used by sites (including xerabank's
            // animate-on-scroll/data-reveal-label pattern), not only AOS-style classes.
            if (/show|shown|visible|in-view|aos-animate|animate|animated|is-active|active/i.test(cls)) {
              revealed += 1;
              continue;
            }
            if (opacity > 0.02 && transformed !== 'none') revealed += 1;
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
          const SELECTOR =
            '.parallax-section, #parallax-banking, [data-parallax-label], ' +
            '[data-parallax-speed], .parallax-bg, [class*="parallax" i], [data-parallax]';
          const nodes = Array.from(document.querySelectorAll(SELECTOR));
          // Prefer section hosts over bg-only nodes.
          const sections = [];
          const seen = new Set();
          for (const el of nodes) {
            const host = el.matches?.('.parallax-section, #parallax-banking, [data-parallax-label], section')
              ? el
              : (el.closest?.('.parallax-section, #parallax-banking, [data-parallax-label], section') || el);
            if (host && !seen.has(host)) {
              seen.add(host);
              sections.push(host);
            }
          }
          const targets = (sections.length ? sections : nodes).slice(0, 3);
          if (!targets.length) {
            return { candidates: 0, changed: 0, samples: [], progress_max: 0 };
          }

          const samples = [];
          let changed = 0;
          let progressMax = 0;
          for (const section of targets) {
            const bg = section.querySelector?.('.parallax-bg, [data-parallax-speed]') || section;
            const before = window.getComputedStyle(bg).transform;
            // Drive the section through viewport progress milestones (same model as heal).
            const rect0 = section.getBoundingClientRect();
            const sectionTop = rect0.top + (window.scrollY || 0);
            const sectionHeight = section.offsetHeight || rect0.height || 0;
            const viewH = window.innerHeight || 0;
            const range = sectionHeight + viewH * 0.3;
            for (const frac of [0.25, 0.5, 0.75, 1.0]) {
              const targetY = Math.max(
                0,
                Math.round(sectionTop + range * frac - viewH)
              );
              window.scrollTo({ top: targetY, left: 0, behavior: 'instant' });
              await new Promise((r) => setTimeout(r, 280));
              const scrolled = (window.scrollY || 0) + viewH - sectionTop;
              const pct = range > 0
                ? Math.min(100, Math.max(0, Math.round((scrolled / range) * 100)))
                : 0;
              progressMax = Math.max(progressMax, pct);
            }
            const after = window.getComputedStyle(bg).transform;
            const didChange = before !== after;
            if (didChange) changed += 1;
            samples.push({ before, after, changed: didChange });
          }
          await new Promise((r) => setTimeout(r, 900));
          return {
            candidates: targets.length,
            changed,
            samples,
            progress_max: progressMax,
          };
        }"""
    )
    candidates = int((result or {}).get("candidates") or 0)
    changed = int((result or {}).get("changed") or 0)
    if not changed:
        changed = sum(1 for row in (result or {}).get("samples") or [] if row.get("changed"))
    progress_max = int((result or {}).get("progress_max") or 0)
    if candidates <= 0:
        status = "INFO"
    elif changed or progress_max >= 25:
        status = "PASS"
    else:
        status = "WARN"
    return _build_scenario(
        "parallax_scroll",
        status=status,
        details=(
            f"Parallax candidates={candidates}, transform_changed={changed}, "
            f"progress_max={progress_max}"
        ),
        evidence=[
            f"candidates={candidates}",
            f"changed={changed}",
            f"progress_max={progress_max}",
        ],
        debug=result,
    )


_AUDIT_BY_KEY = {
    "horizontal_scroll": _audit_horizontal_scroll,
    "infinite_scroll": _audit_infinite_scroll,
    "sticky_scroll": _audit_sticky_scroll,
    "scroll_reveal_animation": _audit_scroll_reveal,
    "parallax_scroll": _audit_parallax_scroll,
}


def _scroll_interaction_names(pushes) -> list:
    out = []
    for push in pushes or []:
        web = push.get("web") if isinstance(push, dict) else None
        if not isinstance(web, dict):
            continue
        wi = web.get("webInteraction")
        if isinstance(wi, dict):
            n = str(wi.get("name") or "").strip()
            if n:
                out.append(n)
    return out


# Dedicated subtype milestones — Accurate only when the matching prefix appears in
# web.webInteraction.name (vertical V-% / bare % must not Accurate these rows).
_TYPED_SCROLL_MILESTONES = {
    "horizontal_scroll": {
        "label": "horizontal",
        "prefix": "H",
        "patterns": (
            r"\bH[-_ ]?(25|50|75|100)\s*%",
            r"horizontal\s*(25|50|75|100)\s*%",
        ),
        "heal": (
            "Deploy the AEP Horizontal Scroll heal (H-25%/H-50%/H-75%/H-100% on "
            "#product-scroll / .horizontal-scroll-track), not vertical scroll depth alone."
        ),
    },
    "parallax_scroll": {
        "label": "parallax",
        "prefix": "P",
        "patterns": (
            r"\bP[-_ ]?(25|50|75|100)\s*%",
            r"parallax\s*(25|50|75|100)\s*%",
        ),
        "heal": (
            "Deploy the AEP Parallax Scroll heal (P-25%…P-100% on "
            ".parallax-section / #parallax-banking), not vertical scroll depth alone."
        ),
    },
    "sticky_scroll": {
        "label": "sticky",
        "prefix": "S",
        "patterns": (
            r"\bS[-_ ]?(25|50|75|100)\s*%",
            r"sticky\s*(25|50|75|100)\s*%",
        ),
        "heal": (
            "Deploy the AEP Sticky Scroll heal (S-25%…S-100% while a sticky/fixed header "
            "is stuck), not vertical scroll depth alone."
        ),
    },
    "infinite_scroll": {
        "label": "infinite",
        "prefix": "I",
        "patterns": (
            r"\bI[-_ ]?(25|50|75|100)\s*%",
            r"infinite\s*(25|50|75|100)\s*%",
        ),
        "heal": (
            "Deploy the AEP Infinite Scroll heal (I-25%…I-100% as list height grows near "
            "the bottom), not vertical scroll depth alone."
        ),
    },
    "scroll_reveal_animation": {
        "label": "scroll reveal",
        "prefix": "R",
        "patterns": (
            r"\bR[-_ ]?(25|50|75|100)\s*%",
            r"reveal\s*(25|50|75|100)\s*%",
        ),
        "heal": (
            "Deploy the AEP Scroll Reveal heal (R-25%…R-100% as reveal/animate-on-scroll "
            "nodes enter view), not vertical scroll depth alone."
        ),
    },
}


def _apply_aep_tracking_verdict(scenario: Dict[str, Any], capture) -> Dict[str, Any]:
    """Rebase a scroll-subtype verdict on captured AEP tracking evidence (fix plan F4).

    PASS (Accurate) requires ``web.webinteraction.scroll`` XDM on an /ee or /interact call —
    not any incidental Edge beacon, and not DOM presence alone.
    Typed subtypes (horizontal / parallax / sticky / infinite / reveal) additionally require
    their milestone prefix (H-/P-/S-/I-/R-) in ``web.webInteraction.name``.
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
        filter_key = str(scenario.get("interaction_filter_key") or "").lower()
        typed = _TYPED_SCROLL_MILESTONES.get(filter_key)
        if typed:
            names = _scroll_interaction_names(pushes)
            has_typed_milestone = any(
                re.search(pat, n, re.I) for n in names for pat in typed["patterns"]
            )
            if has_typed_milestone:
                scenario["status"] = "PASS"
                scenario["details"] = (
                    f"{scenario.get('details', '')} — AEP {typed['label']} scroll milestones "
                    f"captured ({', '.join(names) or typed['prefix'] + '-%'})"
                ).strip(" —")
                return scenario
            scenario["status"] = "WARN"
            scenario["details"] = (
                f"{scenario.get('details', '')} — AEP scroll beacon captured, but not a "
                f"{typed['label']} milestone ({typed['prefix']}-25%/{typed['prefix']}-50%/"
                f"{typed['prefix']}-75%/{typed['prefix']}-100%); likely another scroll type."
            ).strip(" —")
            scenario["recommendation"] = typed["heal"]
            return scenario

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
    aep_mode = str(audit_mode or "").strip().lower() == "aep_websdk"

    for subtype_key in sorted(keys):
        key = str(subtype_key or "").strip().lower()
        audit_fn = _AUDIT_BY_KEY.get(key)
        if not audit_fn:
            continue
        attempt_started = time.time()
        try:
            if aep_mode:
                from core.interaction.probes.beacon_capture import capture_tracking_during

                # Per-subtype page reload (live-found, 2026-07-12 scroll closure run):
                # deployed scroll rules fire once per pageview (enters-viewport
                # frequency=firstEntry), so five subtype probes sharing one page load can
                # feed at most ONE capture window — every later subtype false-FAILs. A fresh
                # navigation resets the rule's frequency state (and the scroll position) so
                # each subtype's own scrolling can earn its own beacon. The settle keeps
                # load-time beacons OUT of the capture window.
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                    await asyncio.sleep(2.0)
                except Exception as nav_exc:
                    logger.debug(
                        "scroll subtype %s: pre-probe reload failed (%s); continuing on the "
                        "current page state", key, nav_exc,
                    )

                holder: Dict[str, Any] = {}

                async def _action(fn=audit_fn) -> None:
                    holder["scenario"] = await fn(page)

                # Longer settle + quiesce: alloy often flushes scroll /ee 1–3s after scrollLeft
                # changes (live false-FAIL when settle was 1.5s and the probe finished early).
                settle = 3.0 if key in ("horizontal_scroll", "parallax_scroll") else 2.5
                capture = await capture_tracking_during(
                    page, _action, settle_seconds=settle, quiesce=True
                )
                scenario = holder.get("scenario") or _build_scenario(
                    key, status="FAIL", details="subtype audit produced no scenario", evidence=[]
                )
                scenario = _apply_aep_tracking_verdict(scenario, capture)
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
                    tracking=str(scenario.get("details") or status or None),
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
