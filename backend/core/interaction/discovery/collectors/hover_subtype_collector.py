"""Collect hover subtype candidates (tooltip, dropdown, animation, zoom)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Set

from core.interaction.discovery.models import RawInteractionCandidate

logger = logging.getLogger(__name__)

MAX_PER_KIND = 4

_HOVER_SUBTYPE_JS = """() => {
  const clean = (t) => String(t || '').replace(/\\s+/g, ' ').trim();
  const __aaCaptureAttrs = (node) => {
    const id = (node && node.id && String(node.id)) || '';
    const PREFERRED = ['data-testid', 'data-test', 'data-qa', 'data-tracking', 'data-analytics'];
    const raw = [];
    try {
      for (const a of Array.from((node && node.attributes) || [])) {
        if (!a || !a.name || a.name.indexOf('data-') !== 0) continue;
        const val = String(a.value || '');
        if (!val || val.length > 80) continue;
        raw.push({ name: a.name, value: val });
      }
    } catch (e) {}
    raw.sort((x, y) => {
      const px = PREFERRED.indexOf(x.name); const py = PREFERRED.indexOf(y.name);
      return (px === -1 ? 99 : px) - (py === -1 ? 99 : py);
    });
    const data_attrs = {};
    for (const a of raw.slice(0, 8)) data_attrs[a.name] = a.value;
    return { id, data_attrs };
  };
  const out = [];
  const seen = new Set();
  const push = (el, interaction_kind, extra) => {
    if (!el || seen.has(el)) return;
    seen.add(el);
    const tag = (el.tagName || '').toLowerCase();
    let selector = tag;
    if (el.id) selector += '#' + el.id;
    else if (el.className && typeof el.className === 'string') {
      const cls = el.className.trim().split(/\\s+/).slice(0, 2).join('.');
      if (cls) selector += '.' + cls;
    }
    const text = clean(el.innerText || el.textContent || el.getAttribute('aria-label') || '');
    const attrs = __aaCaptureAttrs(el);
    out.push({
      tag,
      text: text.slice(0, 120),
      selector,
      interaction_kind,
      id: attrs.id,
      data_attrs: attrs.data_attrs,
      ...extra,
    });
  };

  document.querySelectorAll('[aria-describedby], [data-tooltip], [data-bs-toggle="tooltip"], [title]').forEach((el) => {
    push(el, 'hover_tooltip', { signal: 'tooltip_marker' });
  });
  document.querySelectorAll('[aria-haspopup="true"], [data-hover], .dropdown, [class*="dropdown"]').forEach((el) => {
    push(el, 'hover_dropdown', { signal: 'dropdown_marker' });
  });
  document.querySelectorAll('a, button, [role="button"], img').forEach((el) => {
    try {
      const st = window.getComputedStyle(el);
      const cls = String(el.className || '').toLowerCase();
      if (
        (st.transitionProperty && st.transitionProperty !== 'none') ||
        (st.animationName && st.animationName !== 'none') ||
        /animate|transition|hover-effect/.test(cls)
      ) {
        push(el, 'hover_animation', { signal: 'css_animation' });
      }
      if (/zoom|magnify|scale/.test(cls) || st.transform.includes('scale')) {
        push(el, 'hover_zoom', { signal: 'zoom_marker' });
      }
    } catch (e) {}
  });
  return out;
}"""


async def collect_hover_subtype_candidates(
    page,
    *,
    page_url: str,
) -> List[RawInteractionCandidate]:
    if page is None:
        return []

    _ = page_url
    candidates: List[RawInteractionCandidate] = []
    try:
        rows = await page.evaluate(_HOVER_SUBTYPE_JS)
    except Exception as exc:
        logger.debug("hover_subtype_collector evaluate failed: %s", exc)
        return []

    counts: Dict[str, int] = {}
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        kind = str(row.get("interaction_kind") or "").strip().lower()
        if not kind or counts.get(kind, 0) >= MAX_PER_KIND:
            continue
        selector = str(row.get("selector") or "").strip()
        text = str(row.get("text") or "").strip()
        if not selector and not text:
            continue
        element = {
            "tag": row.get("tag"),
            "text": text,
            "selector": selector,
        }
        from core.interaction.discovery.snapshot_attrs import merge_attrs_into_element

        element = merge_attrs_into_element(
            {
                **element,
                "id": row.get("id"),
                "data_attrs": row.get("data_attrs"),
            }
        )
        metadata = {
            "interaction_kind": kind,
            "control_label": text or selector or "",
            "hover_signal": row.get("signal"),
        }
        if selector:
            metadata["selector"] = selector[:256]
        if element.get("id"):
            metadata["id"] = element["id"]
        if element.get("data_attrs"):
            metadata["data_attrs"] = element["data_attrs"]
        candidates.append(
            RawInteractionCandidate(
                element=element,
                element_metadata=metadata,
                discovery_source="hover_subtype_collector",
                classification_signals={"hover_subtype": kind},
            )
        )
        counts[kind] = counts.get(kind, 0) + 1

    return candidates
