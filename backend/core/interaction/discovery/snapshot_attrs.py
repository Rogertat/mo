"""Shared discovery/probe attribute capture for Phase 3 element addressing.

Captures explicit ``id`` and a capped ``data_attrs`` map. Probe-time live
selectors remain the heal source of truth; discovery attrs support
classification and inventory fallbacks.

Prefer unique, stable identifiers (``id`` / dedicated tracking ``data-*``)
over shared parents, generic classes, or positional selectors when building
Adobe Launch ``elementSelector`` values.
"""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

# Keep in sync with element_selector ladder preferred data-* names.
# Tracking-purpose attrs first, then common test harness attrs.
PREFERRED_DATA_ATTRS = (
    "data-adobe-id",
    "data-analytics-id",
    "data-track",
    "data-tracking",
    "data-analytics",
    "data-track-click",
    "data-testid",
    "data-test",
    "data-qa",
)
MAX_DATA_ATTRS = 8
MAX_DATA_ATTR_VALUE_LEN = 80

_PREFERRED_JS = ", ".join(f"'{name}'" for name in PREFERRED_DATA_ATTRS)

# Function source to prepend inside ``(el) => { ... }`` evaluate bodies.
# Call as: ``const __aaAttrs = __aaCaptureAttrs(el);`` then spread into the return.
SNAPSHOT_ATTRS_FN_JS = f"""
  const __aaCaptureAttrs = (node) => {{
    const id = (node && node.id && String(node.id)) || '';
    const PREFERRED = [{_PREFERRED_JS}];
    const raw = [];
    try {{
      for (const a of Array.from((node && node.attributes) || [])) {{
        if (!a || !a.name || a.name.indexOf('data-') !== 0) continue;
        const val = String(a.value || '');
        if (!val || val.length > 80) continue;
        raw.push({{ name: a.name, value: val }});
      }}
    }} catch (e) {{}}
    raw.sort((x, y) => {{
      const px = PREFERRED.indexOf(x.name); const py = PREFERRED.indexOf(y.name);
      return (px === -1 ? 99 : px) - (py === -1 ? 99 : py);
    }});
    const data_attrs = {{}};
    for (const a of raw.slice(0, 8)) data_attrs[a.name] = a.value;
    return {{ id, data_attrs }};
  }};
"""


def normalize_element_attrs(payload: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Sanitize id / data_attrs from a collector or evaluate payload."""
    out: Dict[str, Any] = {}
    if not isinstance(payload, dict):
        return out
    element_id = str(payload.get("id") or "").strip()
    if element_id:
        out["id"] = element_id[:120]
    raw_attrs = payload.get("data_attrs")
    if not isinstance(raw_attrs, dict):
        return out
    preferred = {name: None for name in PREFERRED_DATA_ATTRS}
    others: Dict[str, str] = {}
    for key, value in raw_attrs.items():
        name = str(key or "").strip()
        if not name.startswith("data-"):
            continue
        text = str(value or "").strip()
        if not text or len(text) > MAX_DATA_ATTR_VALUE_LEN:
            continue
        if name in preferred:
            preferred[name] = text
        else:
            others[name] = text
    data_attrs: Dict[str, str] = {}
    for name in PREFERRED_DATA_ATTRS:
        if preferred.get(name):
            data_attrs[name] = preferred[name]  # type: ignore[assignment]
        if len(data_attrs) >= MAX_DATA_ATTRS:
            break
    if len(data_attrs) < MAX_DATA_ATTRS:
        for name, text in others.items():
            data_attrs[name] = text
            if len(data_attrs) >= MAX_DATA_ATTRS:
                break
    if data_attrs:
        out["data_attrs"] = data_attrs
    return out


def merge_attrs_into_element(element: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Return element dict with normalized id / data_attrs merged in."""
    out = dict(element or {})
    attrs = normalize_element_attrs(out)
    if attrs.get("id"):
        out["id"] = attrs["id"]
    elif "id" in out and not out.get("id"):
        out.pop("id", None)
    if attrs.get("data_attrs"):
        out["data_attrs"] = attrs["data_attrs"]
    elif "data_attrs" in out and not out.get("data_attrs"):
        out.pop("data_attrs", None)
    return out
