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

# Parallax / infinite scroll are exercised during vertical scroll; when the main
# scroll-depth audit already captured web.webinteraction.scroll, inherit that evidence
# instead of requiring a second beacon in this subtype's isolated pageview window.
_VERTICAL_FAMILY_INHERIT_FROM_MAIN_SCROLL = frozenset({"parallax_scroll", "infinite_scroll"})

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
          // Dedicated sideways product strips only — not site-wide hero carousels.
          const DEDICATED =
            '#product-scroll, .horizontal-scroll-section, [data-horizontal-scroll], ' +
            '.horizontal-scroll-track, [class*="horizontal-scroll"], [class*="h-scroll"]';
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
              forced_overflow: false,
            };
          }

          // Prefer the actual overflow track (matches xerabank .horizontal-scroll-track).
          let tracks = Array.from(document.querySelectorAll(
            '#product-scroll .horizontal-scroll-track, .horizontal-scroll-track, [data-horizontal-scroll]'
          ));
          if (!tracks.length) {
            tracks = dedicatedRoots.filter((el) => {
              try {
                const st = window.getComputedStyle(el);
                const ox = String(st.overflowX || st.overflow || '').toLowerCase();
                return ox === 'auto' || ox === 'scroll' || el.scrollWidth > el.clientWidth + 8;
              } catch (e) { return false; }
            });
          }
          if (!tracks.length) tracks = dedicatedRoots.slice(0, 1);

          const beforeY = window.scrollY || 0;
          // Bring the strip into view so scroll listeners (and Launch rules) are active.
          try {
            const anchor = tracks[0].closest?.('#product-scroll, .horizontal-scroll-section') || tracks[0];
            anchor.scrollIntoView({ block: 'center', inline: 'nearest' });
            await new Promise((r) => setTimeout(r, 350));
          } catch (e) {}

          let scrolled = 0;
          let maxScrollSeen = 0;
          let afterLeft = 0;
          let forcedOverflow = false;
          const restored = [];

          for (const el of tracks.slice(0, 3)) {
            try {
              if (!el || !el.isConnected) continue;
              // Audit browser is often 1920px wide — 5×320px cards fit with no overflow, so
              // scrollLeft never changes and horizontal heal never fires. Temporarily narrow
              // the track so scrollWidth > clientWidth, exercise milestones, then restore.
              let max = Math.max(0, (el.scrollWidth || 0) - (el.clientWidth || 0));
              if (max <= 8) {
                restored.push({ el, maxWidth: el.style.maxWidth, width: el.style.width });
                el.style.maxWidth = '420px';
                el.style.width = '420px';
                void el.offsetWidth;
                forcedOverflow = true;
                max = Math.max(0, (el.scrollWidth || 0) - (el.clientWidth || 0));
              }
              maxScrollSeen = Math.max(maxScrollSeen, max);
              const beforeLeft = Number(el.scrollLeft || 0);
              if (max > 8) {
                for (const frac of [0.25, 0.5, 0.75, 1.0]) {
                  el.scrollLeft = Math.min(max, Math.round(max * frac));
                  el.dispatchEvent(new Event('scroll', { bubbles: true }));
                  await new Promise((r) => setTimeout(r, 220));
                }
              } else {
                el.scrollLeft = beforeLeft + 240;
                el.dispatchEvent(new Event('scroll', { bubbles: true }));
                await new Promise((r) => setTimeout(r, 220));
              }
              afterLeft = Number(el.scrollLeft || 0);
              if (afterLeft !== beforeLeft) scrolled += 1;
            } catch (e) {}
          }

          for (const row of restored) {
            try {
              row.el.style.maxWidth = row.maxWidth || '';
              row.el.style.width = row.width || '';
            } catch (e) {}
          }

          const afterY = window.scrollY || 0;
          const vertical_scrolled = Math.abs(afterY - beforeY) > 60;
          return {
            containers: tracks.length,
            scrolled,
            selector_hits: dedicatedRoots.length,
            vertical_scrolled,
            dedicated_present: true,
            max_scroll: maxScrollSeen,
            after_left: afterLeft,
            forced_overflow: forcedOverflow,
          };
        }"""
    )
    containers = int((result or {}).get("containers") or 0)
    scrolled = int((result or {}).get("scrolled") or 0)
    selector_hits = int((result or {}).get("selector_hits") or 0)
    vertical_scrolled = bool((result or {}).get("vertical_scrolled"))
    dedicated_present = bool((result or {}).get("dedicated_present"))
    max_scroll = int((result or {}).get("max_scroll") or 0)
    # Absent dedicated horizontal section → INFO (Not Present).
    if not dedicated_present or selector_hits <= 0:
        status = "INFO"
    elif scrolled > 0 or max_scroll > 8:
        status = "PASS"
    else:
        status = "WARN"
    return _build_scenario(
        "horizontal_scroll",
        status=status,
        details=(
            "Horizontal scroll "
            f"dedicated_present={dedicated_present}, containers={containers}, "
            f"scrolled={scrolled}, selector_hits={selector_hits}, "
            f"max_scroll={max_scroll}, after_left={int((result or {}).get('after_left') or 0)}, "
            f"forced_overflow={bool((result or {}).get('forced_overflow'))}, "
            f"vertical_scrolled={vertical_scrolled}"
        ),
        evidence=[
            f"dedicated_present={dedicated_present}",
            f"containers={containers}",
            f"scrolled={scrolled}",
            f"selector_hits={selector_hits}",
            f"max_scroll={max_scroll}",
            f"vertical_scrolled={vertical_scrolled}",
        ],
        debug=result,
    )


async def _audit_infinite_scroll(page) -> Dict[str, Any]:
    result = await page.evaluate(
        """async () => {
          const DEDICATED_SELECTORS = [
            '.infinite-scroll-section',
            '#blog-infinite',
            '[data-infinite-scroll]',
            '[data-infinite-label]',
            '.infinite-scroll-container',
            '[id*="infinite"][class*="section"]',
          ];
          const dedicatedRoots = [];
          for (const sel of DEDICATED_SELECTORS) {
            try {
              document.querySelectorAll(sel).forEach((el) => {
                if (!dedicatedRoots.includes(el)) dedicatedRoots.push(el);
              });
            } catch (e) {}
          }

          const sections = dedicatedRoots.filter((el) => {
            try {
              const grid = el.querySelector(
                '.cards-grid, [id*="grid"], .blog-card, article, .infinite-scroll-item'
              );
              return !!grid;
            } catch (e) { return false; }
          });
          const roots = sections.length ? sections : dedicatedRoots;

          const heightBefore = document.body.scrollHeight || 0;
          if (!roots.length) {
            window.scrollTo(0, heightBefore);
            await new Promise((r) => setTimeout(r, 2000));
            window.scrollBy(0, window.innerHeight || 800);
            await new Promise((r) => setTimeout(r, 2000));
            const heightAfter = document.body.scrollHeight || 0;
            return {
              dedicated_present: false,
              selector_hits: 0,
              height_before: heightBefore,
              height_after: heightAfter,
              height_grew: heightAfter > heightBefore + 50,
              items_before: 0,
              items_after: 0,
              items_loaded: 0,
              load_more_clicked: false,
            };
          }

          const section = roots[0];
          try { section.scrollIntoView({ block: 'center', behavior: 'instant' }); } catch (e) {}
          await new Promise((r) => setTimeout(r, 600));

          const grid =
            section.querySelector(
              '.cards-grid, #blog-infinite-grid, [data-infinite-grid], .infinite-scroll-list'
            ) || section;
          const countItems = () => {
            const cards = grid.querySelectorAll(
              'article, .blog-card, .infinite-scroll-item, [data-infinite-item]'
            );
            return cards.length || grid.children.length || 0;
          };
          const itemsBefore = countItems();

          const loadMoreSelectors = [
            '.load-more',
            '[data-load-more]',
            '.infinite-load-more',
            'button[class*="load-more"]',
            'a.load-more',
            '[data-infinite-load]',
          ];
          let loadMoreClicked = false;
          for (const sel of loadMoreSelectors) {
            const btn = section.querySelector(sel) || document.querySelector(sel);
            if (!btn) continue;
            try {
              btn.click();
              loadMoreClicked = true;
              await new Promise((r) => setTimeout(r, 1500));
              break;
            } catch (e) {}
          }

          try {
            const rect = section.getBoundingClientRect();
            const sectionBottom = (window.scrollY || 0) + rect.bottom;
            window.scrollTo(0, Math.max(0, sectionBottom - (window.innerHeight || 800) + 120));
            window.dispatchEvent(new Event('scroll', { bubbles: true }));
            await new Promise((r) => setTimeout(r, 800));
          } catch (e) {}

          window.scrollTo(0, document.body.scrollHeight || 0);
          window.dispatchEvent(new Event('scroll', { bubbles: true }));
          await new Promise((r) => setTimeout(r, 2000));
          window.scrollBy(0, window.innerHeight || 800);
          window.dispatchEvent(new Event('scroll', { bubbles: true }));
          await new Promise((r) => setTimeout(r, 1500));

          const itemsAfter = countItems();
          const heightAfter = document.body.scrollHeight || 0;
          return {
            dedicated_present: true,
            selector_hits: roots.length,
            height_before: heightBefore,
            height_after: heightAfter,
            height_grew: heightAfter > heightBefore + 50,
            items_before: itemsBefore,
            items_after: itemsAfter,
            items_loaded: Math.max(0, itemsAfter - itemsBefore),
            load_more_clicked: loadMoreClicked,
            section_id: section.id || '',
            section_label: section.getAttribute('data-infinite-label') || '',
          };
        }"""
    )
    dedicated_present = bool((result or {}).get("dedicated_present"))
    selector_hits = int((result or {}).get("selector_hits") or 0)
    items_loaded = int((result or {}).get("items_loaded") or 0)
    height_grew = bool((result or {}).get("height_grew"))
    load_more_clicked = bool((result or {}).get("load_more_clicked"))
    height_before = int((result or {}).get("height_before") or 0)
    height_after = int((result or {}).get("height_after") or 0)

    if not dedicated_present:
        status = "PASS" if height_grew else "INFO"
    elif items_loaded > 0 or height_grew or load_more_clicked:
        status = "PASS"
    else:
        status = "WARN"

    section_label = str((result or {}).get("section_label") or "").strip()
    label_bit = f", label={section_label!r}" if section_label else ""
    return _build_scenario(
        "infinite_scroll",
        status=status,
        details=(
            "Infinite scroll "
            f"dedicated_present={dedicated_present}, selector_hits={selector_hits}, "
            f"items_before={int((result or {}).get('items_before') or 0)}, "
            f"items_after={int((result or {}).get('items_after') or 0)}, "
            f"items_loaded={items_loaded}, height_before={height_before}, "
            f"height_after={height_after}, load_more_clicked={load_more_clicked}"
            f"{label_bit}"
        ),
        evidence=[
            f"dedicated_present={dedicated_present}",
            f"selector_hits={selector_hits}",
            f"items_loaded={items_loaded}",
            f"height_growth={height_after - height_before}",
            f"load_more_clicked={load_more_clicked}",
        ],
        debug=result,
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
          const nodes = Array.from(
            document.querySelectorAll('[class*="parallax"], [data-parallax]')
          ).slice(0, 2);
          const docH = Math.max(
            document.documentElement.scrollHeight || 0,
            document.body.scrollHeight || 0,
            window.innerHeight || 0
          );
          const maxScroll = Math.max(0, docH - window.innerHeight);
          // Match sticky/reveal depth so vertical scroll milestones can fire in-window.
          const scrollTarget = Math.min(maxScroll, Math.max(600, Math.round(docH * 0.28)));
          const samples = [];
          for (const el of nodes) {
            const before = window.getComputedStyle(el).transform;
            samples.push({ before, after: before, changed: false, el });
          }
          window.scrollTo(0, scrollTarget);
          await new Promise((r) => setTimeout(r, 600));
          for (const row of samples) {
            const after = window.getComputedStyle(row.el).transform;
            row.after = after;
            row.changed = row.before !== after;
            delete row.el;
          }
          return { candidates: nodes.length, samples, scroll_target: scrollTarget };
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


def _apply_aep_tracking_verdict(
    scenario: Dict[str, Any],
    capture,
    *,
    vertical_scroll_evidence: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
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
        # Horizontal scroll Accurate requires an explicit horizontal milestone name
        # (H-25% / Horizontal 25%, etc.). Plain vertical depth names (25%/50%) must NEVER
        # Accurate this row — vertical and horizontal contracts are distinct.
        if str(scenario.get("interaction_filter_key") or "").lower() == "horizontal_scroll":
            def _scroll_names(rows):
                out = []
                for push in rows or []:
                    web = push.get("web") if isinstance(push, dict) else None
                    if not isinstance(web, dict):
                        continue
                    wi = web.get("webInteraction")
                    if isinstance(wi, dict):
                        n = str(wi.get("name") or "").strip()
                        if n:
                            out.append(n)
                    # Some parsers flatten name onto the push root.
                    n2 = str(push.get("name") or "").strip()
                    if n2:
                        out.append(n2)
                return out

            names = _scroll_names(pushes)
            has_horizontal_milestone = any(
                re.search(r"\bH[-_ ]?(25|50|75|100)\s*%", n, re.I)
                or re.search(r"horizontal\s*[-_]?\s*(25|50|75|100)\s*%", n, re.I)
                for n in names
            )
            if has_horizontal_milestone:
                scenario["status"] = "PASS"
                scenario["details"] = (
                    f"{scenario.get('details', '')} — AEP horizontal scroll milestones "
                    f"captured ({', '.join(dict.fromkeys(names)) or 'H-%'})"
                ).strip(" —")
                return scenario

            scenario["status"] = "FAIL"
            scenario["details"] = (
                f"{scenario.get('details', '')} — scroll /ee seen but name is not a "
                f"horizontal milestone (got {names or ['(none)']}; need H-25%/H-50%/…)"
            ).strip(" —")
            scenario["recommendation"] = (
                "Deploy AEP Horizontal Scroll heal so web.webInteraction.name is "
                "H-25%/H-50%/H-75%/H-100% when scrolling .horizontal-scroll-track "
                "(vertical 25%/50% depth alone is not enough)."
            )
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
        filter_key = str(scenario.get("interaction_filter_key") or "").lower()
        vert = vertical_scroll_evidence or {}
        if (
            filter_key in _VERTICAL_FAMILY_INHERIT_FROM_MAIN_SCROLL
            and vert.get("vertical_scroll_present")
        ):
            summary = str(vert.get("websdk_scroll_milestones_summary") or "").strip()
            scenario["status"] = "PASS"
            family_name = "parallax"
            if filter_key == "infinite_scroll":
                family_name = "infinite scroll"
            scenario["details"] = (
                f"{scenario.get('details', '')} — vertical scroll depth tracking verified "
                f"on this page; {family_name} shares the same scroll contract"
                + (f" ({summary})" if summary else "")
            ).strip(" —")
            evidence.append(
                "Inherited vertical scroll tracking from main scroll-depth audit"
            )
            scenario["evidence"] = evidence
            return scenario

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
    # css scroll-behavior:smooth animates (and lets rapid jumps cancel) the plain
    # window.scrollTo(0, y) calls the probes use — the page never reaches depth.
    from core.interaction.scroll_engine import disable_css_smooth_scroll

    await disable_css_smooth_scroll(page)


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
    vertical_scroll_evidence: Optional[Dict[str, Any]] = None,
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
                    scenario = _apply_aep_tracking_verdict(
                        scenario,
                        capture,
                        vertical_scroll_evidence=vertical_scroll_evidence,
                    )
                else:
                    # Adobe Launch path — /b/ss/ pev2 scroll verdict, separate from AEP.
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
                from core.interaction.scroll_engine import disable_css_smooth_scroll

                await disable_css_smooth_scroll(page)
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
