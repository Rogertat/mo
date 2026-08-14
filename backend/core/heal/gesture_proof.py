"""Shared post-heal proof interaction: real swipe/drag, not a click.

Launch Core custom-code, AEP Web SDK custom-code, and GTM Custom HTML all listen
for touch/pointer drags ≥ 40px on carousel surfaces. Proof must replay that
gesture or verification cannot observe the healed beacon.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_SWIPE_SELECTOR = (
    ".swiper, .slick-slider, [class*='carousel'], "
    "[class*='gallery'][class*='swipe'], [data-swipe]"
)

# Playwright/CDP ``page.evaluate(fn, selector)`` form. Dispatches both TouchEvents
# (when the constructor is available) and mouse PointerEvents so headless Chrome
# still satisfies the heal listener (pointerType !== 'touch', abs(dx) > 40).
PROOF_SWIPE_JS = """
(sel) => {
  const fallback =
    ".swiper, .slick-slider, [class*='carousel'], " +
    "[class*='gallery'][class*='swipe'], [data-swipe]";
  let el = null;
  try { el = document.querySelector(sel || fallback); } catch (e) {}
  if (!el) {
    try { el = document.querySelector(fallback); } catch (e2) {}
  }
  if (!el) return false;
  try { el.scrollIntoView({ block: 'center', inline: 'nearest' }); } catch (e3) {}
  const rect = el.getBoundingClientRect();
  const cx = rect.left + Math.max(rect.width / 2, 40);
  const cy = rect.top + Math.max(rect.height / 2, 20);
  const dx = 120;
  try {
    const mkTouch = (type, x) => new TouchEvent(type, {
      bubbles: true,
      cancelable: true,
      touches: type === 'touchend'
        ? []
        : [new Touch({ identifier: 1, target: el, clientX: x, clientY: cy })],
      changedTouches: [new Touch({ identifier: 1, target: el, clientX: x, clientY: cy })]
    });
    el.dispatchEvent(mkTouch('touchstart', cx));
    el.dispatchEvent(mkTouch('touchmove', cx - dx));
    el.dispatchEvent(mkTouch('touchend', cx - dx));
  } catch (touchErr) {}
  const mkPtr = (type, x) => new PointerEvent(type, {
    bubbles: true,
    cancelable: true,
    pointerId: 1,
    pointerType: 'mouse',
    clientX: x,
    clientY: cy,
    view: window
  });
  el.dispatchEvent(mkPtr('pointerdown', cx));
  el.dispatchEvent(mkPtr('pointerup', cx - dx));
  return true;
}
"""


def canonical_gesture_key(raw: Any) -> str:
    """Map trigger / filter / event names onto a gesture family key."""
    text = str(raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    text = text.replace("gesture", "").strip("_") or "swipe"
    if "swipe" in text:
        return "swipe"
    if "drag" in text:
        return "drag_and_drop"
    if "pinch" in text:
        return "pinch_zoom"
    if "pull" in text:
        return "pull_to_refresh"
    if "long" in text or "press" in text:
        return "long_press"
    return "swipe"


def selector_for_gesture_proof(payload: Optional[Dict[str, Any]] = None) -> str:
    """Resolve a carousel/swipe CSS selector from a proof row / contract payload."""
    payload = payload if isinstance(payload, dict) else {}
    for key in ("element_selector", "selector"):
        value = str(payload.get(key) or "").strip()
        if value:
            return value
    element = payload.get("element_context") or payload.get("element_metadata") or {}
    if isinstance(element, dict):
        for key in ("selector", "css_selector", "element_selector"):
            value = str(element.get(key) or "").strip()
            if value:
                return value
    filter_key = canonical_gesture_key(
        payload.get("interaction_filter_key") or payload.get("trigger") or "swipe"
    )
    try:
        from core.heal.launch.core.launch_rule_scope import resolve_element_selector_for_heal

        resolved = resolve_element_selector_for_heal(
            filter_key, element if isinstance(element, dict) else {}
        )
        if str(resolved or "").strip():
            return str(resolved).strip()
    except Exception:
        logger.debug("gesture proof selector lookup failed", exc_info=True)
    return DEFAULT_SWIPE_SELECTOR


async def perform_proof_gesture(page: Any, payload: Optional[Dict[str, Any]] = None) -> bool:
    """Replay a ≥40px horizontal swipe on the healed surface. Returns True if a node was found."""
    selector = selector_for_gesture_proof(payload)
    try:
        result = await page.evaluate(PROOF_SWIPE_JS, selector)
        return bool(result)
    except Exception as exc:
        logger.debug("gesture proof swipe failed: %s", exc)
        return False


__all__ = [
    "DEFAULT_SWIPE_SELECTOR",
    "PROOF_SWIPE_JS",
    "canonical_gesture_key",
    "perform_proof_gesture",
    "selector_for_gesture_proof",
]
