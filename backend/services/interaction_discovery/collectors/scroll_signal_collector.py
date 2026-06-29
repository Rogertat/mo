"""Detect page-level scroll interaction patterns for discovery inventory."""

from __future__ import annotations

import logging
from typing import List

from services.interaction_discovery.models import RawInteractionCandidate

logger = logging.getLogger(__name__)

_SCROLL_SIGNAL_JS = """() => {
  const kinds = [];
  const hasHorizontal = Array.from(document.querySelectorAll('*')).some((el) => {
    try {
      const st = window.getComputedStyle(el);
      const ox = st.overflowX || st.overflow;
      return (ox === 'auto' || ox === 'scroll') && el.scrollWidth > el.clientWidth + 8;
    } catch (e) { return false; }
  });
  if (hasHorizontal) kinds.push('horizontal_scroll');

  const lazyCount = document.querySelectorAll('img[loading="lazy"], [data-lazy], .lazyload').length;
  const tall = document.documentElement.scrollHeight > (window.innerHeight || 600) * 2.5;
  if (lazyCount >= 2 || tall) kinds.push('infinite_scroll');

  const sticky = Array.from(document.querySelectorAll('header, nav, [class*="sticky"], [class*="fixed"]')).some((el) => {
    try {
      const st = window.getComputedStyle(el);
      return st.position === 'sticky' || st.position === 'fixed';
    } catch (e) { return false; }
  });
  if (sticky) kinds.push('sticky_scroll');

  if (document.querySelector('[data-aos], [class*="reveal"], [class*="fade-in"], [class*="scroll-reveal"]')) {
    kinds.push('scroll_reveal_animation');
  }
  if (document.querySelector('[class*="parallax"], [data-parallax]')) {
    kinds.push('parallax_scroll');
  }
  return kinds;
}"""


async def collect_scroll_signal_candidates(
    page,
    *,
    page_url: str,
) -> List[RawInteractionCandidate]:
    if page is None:
        return []

    try:
        kinds = await page.evaluate(_SCROLL_SIGNAL_JS)
    except Exception as exc:
        logger.debug("scroll_signal_collector failed: %s", exc)
        return []

    candidates: List[RawInteractionCandidate] = []
    for kind in kinds or []:
        key = str(kind or "").strip().lower()
        if not key:
            continue
        candidates.append(
            RawInteractionCandidate(
                element={
                    "tag": "page",
                    "text": key.replace("_", " "),
                    "selector": "document",
                    "href": page_url,
                },
                element_metadata={
                    "interaction_kind": key,
                    "control_label": key.replace("_", " ").title(),
                    "page_level": True,
                },
                discovery_source="scroll_signal_collector",
                classification_signals={"scroll_signal": key},
            )
        )
    return candidates
