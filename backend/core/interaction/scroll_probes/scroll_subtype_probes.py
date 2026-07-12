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
    status = "PASS" if scrolled > 0 else ("WARN" if containers else "FAIL")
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
    status = "PASS" if grew else "WARN"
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
          const sticky = Array.from(document.querySelectorAll('header, nav, [class*="sticky"], [class*="fixed"]')).slice(0, 2);
          const before = sticky.map((el) => {
            const r = el.getBoundingClientRect();
            return { top: r.top, visible: r.height > 0 };
          });
          window.scrollBy(0, 600);
          await new Promise((r) => setTimeout(r, 400));
          const after = sticky.map((el) => {
            const r = el.getBoundingClientRect();
            return { top: r.top, visible: r.height > 0 };
          });
          return { count: sticky.length, before, after };
        }"""
    )
    count = int((result or {}).get("count") or 0)
    status = "PASS" if count else "WARN"
    return _build_scenario(
        "sticky_scroll",
        status=status,
        details=f"Sticky/fixed candidates={count}",
        evidence=[f"sticky_candidates={count}"],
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
    status = "PASS" if revealed else ("WARN" if candidates else "FAIL")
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
    status = "PASS" if changed else ("WARN" if candidates else "FAIL")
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


async def run_scroll_subtype_audits(
    page,
    *,
    url: str,
    audit_logger=None,
    subtype_keys: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    keys = subtype_keys or set(_SCROLL_SUBTYPE_KEYS)
    scenarios: List[Dict[str, Any]] = []

    for subtype_key in sorted(keys):
        key = str(subtype_key or "").strip().lower()
        audit_fn = _AUDIT_BY_KEY.get(key)
        if not audit_fn:
            continue
        attempt_started = time.time()
        try:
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
