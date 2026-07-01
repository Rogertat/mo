"""Gesture interaction probes (swipe, drag-and-drop, pinch, pull-to-refresh, long-press)."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from services.audit_interaction_scope import InteractionScopeRunner
from services.interaction_probes.prescriptive_probe import evaluate_probe_interaction
from services.interaction_probes.probe_common import (
    log_subtype_probe_crawls,
    scroll_control_into_view_if_needed,
    subtype_keys_for_scope,
)

logger = logging.getLogger(__name__)

MAX_PROBES_PER_SUBTYPE = 2

GESTURE_SUBTYPE_KEYS = frozenset(
    {
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    }
)

_SUBTYPE_SELECTORS: Dict[str, str] = {
    "swipe": (
        ".swiper, .slick-slider, [class*='carousel'], "
        "[class*='gallery'][class*='swipe'], [data-swipe]"
    ),
    "drag_and_drop": (
        "[draggable='true'], [class*='sortable'] [class*='handle'], "
        "[class*='drag-handle'], [data-draggable]"
    ),
    "pinch_zoom": (
        "[class*='pinch'], [class*='map'] canvas, .leaflet-container, "
        "[class*='image-viewer'], [data-pinch-zoom]"
    ),
    "pull_to_refresh": (
        "[class*='pull-to-refresh'], [data-pull-refresh], "
        "[class*='ptr'], main[class*='scroll']"
    ),
    "long_press": (
        "[data-long-press], [class*='long-press'], "
        "[class*='context-menu'], [oncontextmenu]"
    ),
}

_SCENARIO_IDS = {
    "swipe": "swipe_tracking",
    "drag_and_drop": "drag_and_drop_tracking",
    "pinch_zoom": "pinch_zoom_tracking",
    "pull_to_refresh": "pull_to_refresh_tracking",
    "long_press": "long_press_tracking",
}

_SWIPE_JS = """
(el) => {
  const rect = el.getBoundingClientRect();
  const cx = rect.left + rect.width / 2;
  const cy = rect.top + rect.height / 2;
  const mk = (type, x) => new TouchEvent(type, {
    bubbles: true, cancelable: true,
    touches: type === 'touchend' ? [] : [new Touch({ identifier: 1, target: el, clientX: x, clientY: cy })],
    changedTouches: [new Touch({ identifier: 1, target: el, clientX: x, clientY: cy })]
  });
  el.dispatchEvent(mk('touchstart', cx));
  el.dispatchEvent(mk('touchmove', cx - 120));
  el.dispatchEvent(mk('touchend', cx - 120));
}
"""

_PINCH_JS = """
(el) => {
  const rect = el.getBoundingClientRect();
  const cx = rect.left + rect.width / 2;
  const cy = rect.top + rect.height / 2;
  const mk = (type, d) => {
    const t1 = new Touch({ identifier: 1, target: el, clientX: cx - d, clientY: cy });
    const t2 = new Touch({ identifier: 2, target: el, clientX: cx + d, clientY: cy });
  return new TouchEvent(type, {
      bubbles: true, cancelable: true,
      touches: type === 'touchend' ? [] : [t1, t2],
      changedTouches: [t1, t2]
    });
  };
  el.dispatchEvent(mk('touchstart', 40));
  el.dispatchEvent(mk('touchmove', 80));
  el.dispatchEvent(mk('touchend', 80));
}
"""

_PULL_JS = """
(el) => {
  const rect = el.getBoundingClientRect();
  const cx = rect.left + rect.width / 2;
  const cy = rect.top + Math.min(rect.height * 0.2, 80);
  const mk = (type, y) => new TouchEvent(type, {
    bubbles: true, cancelable: true,
    touches: type === 'touchend' ? [] : [new Touch({ identifier: 1, target: el, clientX: cx, clientY: y })],
    changedTouches: [new Touch({ identifier: 1, target: el, clientX: cx, clientY: y })]
  });
  el.dispatchEvent(mk('touchstart', cy));
  el.dispatchEvent(mk('touchmove', cy + 140));
  el.dispatchEvent(mk('touchend', cy + 140));
}
"""

_LONG_PRESS_JS = """
async (el) => {
  const rect = el.getBoundingClientRect();
  const cx = rect.left + rect.width / 2;
  const cy = rect.top + rect.height / 2;
  const touch = new Touch({ identifier: 1, target: el, clientX: cx, clientY: cy });
  el.dispatchEvent(new TouchEvent('touchstart', {
    bubbles: true, cancelable: true, touches: [touch], changedTouches: [touch]
  }));
  await new Promise(r => setTimeout(r, 850));
  el.dispatchEvent(new TouchEvent('touchend', {
    bubbles: true, cancelable: true, touches: [], changedTouches: [touch]
  }));
}
"""

InteractBuilder = Callable[[Any, str], Callable[[], Awaitable[None]]]


async def _probe_control(
    page,
    *,
    subtype_key: str,
    label: str,
    selector: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
    interact,
    extra_evidence: Optional[List[str]] = None,
) -> Dict[str, Any]:
    evidence = [f"Control: {label}", f"Subtype: {subtype_key}", f"Selector: {selector}"]
    if extra_evidence:
        evidence.extend(extra_evidence)

    return await evaluate_probe_interaction(
        page,
        interact,
        scenario_id=_SCENARIO_IDS.get(subtype_key, "gesture_tracking"),
        scenario_title=f"{subtype_key.replace('_', ' ').title()} Tracking",
        interaction_filter_key=subtype_key,
        element={"text": label, "control_label": label},
        prescriptive_mode=prescriptive_mode,
        platform=platform,
        session=session,
        interaction_kind=subtype_key,
        control_label=label,
        evidence_lines=evidence,
        audit_logger=audit_logger,
        log_label=label,
    )


async def _run_selector_subtype(
    page,
    *,
    subtype_key: str,
    selector: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
    build_interact: InteractBuilder,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(selector)
    total = await locator.count()
    tested = 0

    for index in range(total):
        if tested >= MAX_PROBES_PER_SUBTYPE:
            break
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or f"{tag} gesture target"
            interact = build_interact(control, tag)
            scenarios.append(
                await _probe_control(
                    page,
                    subtype_key=subtype_key,
                    label=control_label[:80] or subtype_key,
                    selector=selector,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                    interact=interact,
                    extra_evidence=[f"Tag: {tag}"],
                )
            )
            tested += 1
        except Exception as exc:
            logger.debug("Gesture probe failed for %s index %s: %s", subtype_key, index, exc)
            continue

    return scenarios


def gesture_subtype_keys_for_scope(
    scope_runner: Optional[InteractionScopeRunner],
) -> Set[str]:
    return subtype_keys_for_scope(GESTURE_SUBTYPE_KEYS, scope_runner)


async def run_gesture_probe(
    page,
    *,
    audit_logger=None,
    scope_runner: Optional[InteractionScopeRunner] = None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> List[Dict[str, Any]]:
    """Run gesture subtype probes gated by interaction_scope."""
    if page is None:
        return []

    subtypes = gesture_subtype_keys_for_scope(scope_runner)
    if not subtypes:
        return []

    scenarios: List[Dict[str, Any]] = []
    probed_counts: Dict[str, int] = {key: 0 for key in GESTURE_SUBTYPE_KEYS}

    def _swipe_interact(target, _tag=""):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            await target.evaluate(_SWIPE_JS)
            try:
                await page.wait_for_timeout(400)
            except Exception:
                pass

        return _action

    def _drag_interact(target, _tag=""):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            box = await target.bounding_box()
            if not box:
                await target.click(timeout=3000)
                return
            start_x = box["x"] + box["width"] / 2
            start_y = box["y"] + box["height"] / 2
            await page.mouse.move(start_x, start_y)
            await page.mouse.down()
            await page.mouse.move(start_x + 80, start_y + 40, steps=8)
            await page.mouse.up()
            try:
                await page.wait_for_timeout(400)
            except Exception:
                pass

        return _action

    def _pinch_interact(target, _tag=""):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            await target.evaluate(_PINCH_JS)
            try:
                await page.wait_for_timeout(400)
            except Exception:
                pass

        return _action

    def _pull_interact(target, _tag=""):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            await target.evaluate(_PULL_JS)
            try:
                await page.wait_for_timeout(500)
            except Exception:
                pass

        return _action

    def _long_press_interact(target, _tag=""):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            await target.evaluate(_LONG_PRESS_JS)
            try:
                await page.wait_for_timeout(200)
            except Exception:
                pass

        return _action

    subtype_runners = {
        "swipe": lambda: _run_selector_subtype(
            page,
            subtype_key="swipe",
            selector=_SUBTYPE_SELECTORS["swipe"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_swipe_interact,
        ),
        "drag_and_drop": lambda: _run_selector_subtype(
            page,
            subtype_key="drag_and_drop",
            selector=_SUBTYPE_SELECTORS["drag_and_drop"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_drag_interact,
        ),
        "pinch_zoom": lambda: _run_selector_subtype(
            page,
            subtype_key="pinch_zoom",
            selector=_SUBTYPE_SELECTORS["pinch_zoom"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_pinch_interact,
        ),
        "pull_to_refresh": lambda: _run_selector_subtype(
            page,
            subtype_key="pull_to_refresh",
            selector=_SUBTYPE_SELECTORS["pull_to_refresh"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_pull_interact,
        ),
        "long_press": lambda: _run_selector_subtype(
            page,
            subtype_key="long_press",
            selector=_SUBTYPE_SELECTORS["long_press"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_long_press_interact,
        ),
    }

    for subtype_key in sorted(subtypes):
        runner = subtype_runners.get(subtype_key)
        if not runner:
            continue
        rows = await runner()
        scenarios.extend(rows)
        probed_counts[subtype_key] = len(rows)

    await log_subtype_probe_crawls(
        audit_logger,
        page,
        subtype_keys=GESTURE_SUBTYPE_KEYS,
        active_subtypes=subtypes,
        probed_counts=probed_counts,
    )
    return scenarios
