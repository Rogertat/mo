"""Durable CSS selector for a live element — the per-bulb "address" (Phase 1, 2026-07-05).

Per-issue heal/rollback needs each audited element's address so one Launch rule can be
scoped to exactly that element (`elementSelector` on the Core click event). Captured at
audit time FROM THE LIVE ELEMENT the audit exercised — the most truthful moment.

Adobe Launch rules MUST target a unique, stable identifier on the interacting element
itself — never a shared parent, generic class, dynamic framework class, nth-child /
positional path, or XPath when a stable id / data-* attribute is available.

Ladder (first candidate that matches EXACTLY ONE element on the page wins):
  #id  ->  tag[data-*]  (tracking attrs first: data-adobe-id, data-analytics-id,
  data-track, …)  ->  a[href="…"]  ->  tag[aria-label="…"]  ->  tag.class1.class2
  ->  landmark-scoped retry (header/footer/main/nav/aside/section/article or ARIA
      landmark role + the same local candidates, nearest landmark first)
  ->  positional nth-of-type chain anchored at the nearest ancestor with an id
  (last resort — fragile on re-rendered DOMs; flagged via source="position").

Landmark prefix (``source="landmark"``) is approved for Auto Heal inject: it scopes a
shared local selector (e.g. ``a.logo-link``) under a stable page region
(``footer a.logo-link``) so header vs footer vs main body can share markup yet still
resolve to exactly one node. Applies to every interaction capture path that uses this
ladder (links, buttons, forms controls, cards, etc.) — not button-only.

Uniqueness is verified in the page (`querySelectorAll(sel).length === 1` AND the match is
the element itself), so a selector that would cover several elements — e.g. three identical
"Read More" links sharing classes — falls down the ladder until something distinguishes
them (their hrefs). Returns {} on any failure: capture must never break an audit.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from core.interaction.discovery.snapshot_attrs import PREFERRED_DATA_ATTRS

_PREFERRED_JS = ", ".join(f"'{name}'" for name in PREFERRED_DATA_ATTRS)

# Runs in the page. Must stay dependency-free and defensive; returns
# {selector, source, unique} or {selector: ""} when no address could be built.
ELEMENT_SELECTOR_JS = f"""
(el) => {{
  const esc = (v) => {{
    try {{
      return (window.CSS && CSS.escape)
        ? CSS.escape(v)
        : String(v).replace(/[^a-zA-Z0-9_-]/g, '\\\\$&');
    }} catch (e) {{ return String(v); }}
  }};
  const q = (v) => '"' + String(v).replace(/\\\\/g, '\\\\\\\\').replace(/"/g, '\\\\"') + '"';
  const unique = (sel) => {{
    try {{
      const found = document.querySelectorAll(sel);
      return found.length === 1 && found[0] === el;
    }} catch (e) {{ return false; }}
  }};
  const regionUnique = (sel, node) => {{
    try {{
      const found = document.querySelectorAll(sel);
      return found.length === 1 && found[0] === node;
    }} catch (e) {{ return false; }}
  }};

  const tag = (el.tagName || '').toLowerCase();
  const cands = [];

  if (el.id) cands.push({{ sel: '#' + esc(el.id), source: 'id' }});

  const PREFERRED = [{_PREFERRED_JS}];
  const dataAttrs = [];
  for (const a of Array.from(el.attributes || [])) {{
    if (a.name.indexOf('data-') === 0 && a.value && a.value.length <= 80) dataAttrs.push(a);
  }}
  dataAttrs.sort((x, y) => {{
    const px = PREFERRED.indexOf(x.name); const py = PREFERRED.indexOf(y.name);
    return (px === -1 ? 99 : px) - (py === -1 ? 99 : py);
  }});
  for (const a of dataAttrs) cands.push({{ sel: tag + '[' + a.name + '=' + q(a.value) + ']', source: 'data' }});

  const hrefAttr = el.getAttribute ? (el.getAttribute('href') || '') : '';
  if (tag === 'a' && hrefAttr && hrefAttr !== '#') {{
    cands.push({{ sel: 'a[href=' + q(hrefAttr) + ']', source: 'href' }});
  }}

  const aria = el.getAttribute ? (el.getAttribute('aria-label') || '') : '';
  if (aria) cands.push({{ sel: tag + '[aria-label=' + q(aria) + ']', source: 'aria' }});

  if (el.classList && el.classList.length) {{
    const cls = Array.from(el.classList).slice(0, 3).map(esc).join('.');
    if (cls) cands.push({{ sel: tag + '.' + cls, source: 'class' }});
  }}

  for (const c of cands) {{
    if (unique(c.sel)) return {{ selector: c.sel, source: c.source, unique: true }};
  }}

  // Landmark prefix: shared local selectors (same class/href/aria in header + footer +
  // main) become unique when scoped under the nearest identifiable landmark region.
  // source="landmark" is heal-safe (not treated as weak position).
  const LANDMARK_TAGS = {{
    header: 1, footer: 1, main: 1, nav: 1, aside: 1, section: 1, article: 1, form: 1
  }};
  const LANDMARK_ROLES = {{
    banner: 1, contentinfo: 1, main: 1, navigation: 1, complementary: 1, region: 1, form: 1, search: 1
  }};
  const isLandmark = (node) => {{
    if (!node || node.nodeType !== 1) return false;
    const t = (node.tagName || '').toLowerCase();
    if (LANDMARK_TAGS[t]) return true;
    const role = (node.getAttribute && (node.getAttribute('role') || '') || '').toLowerCase();
    return !!LANDMARK_ROLES[role];
  }};
  const landmarkAddress = (node) => {{
    if (!node) return '';
    if (node.id) {{
      const sid = '#' + esc(node.id);
      if (regionUnique(sid, node)) return sid;
    }}
    const t = (node.tagName || '').toLowerCase();
    if (t && regionUnique(t, node)) return t;
    const role = node.getAttribute ? (node.getAttribute('role') || '') : '';
    if (role) {{
      const withRole = t + '[role=' + q(role) + ']';
      if (regionUnique(withRole, node)) return withRole;
      const roleOnly = '[role=' + q(role) + ']';
      if (regionUnique(roleOnly, node)) return roleOnly;
    }}
    if (node.classList && node.classList.length) {{
      const cls = Array.from(node.classList).slice(0, 2).map(esc).join('.');
      if (cls) {{
        const withCls = t + '.' + cls;
        if (regionUnique(withCls, node)) return withCls;
      }}
    }}
    return '';
  }};

  const landmarks = [];
  let walk = el.parentElement, depthLm = 0;
  while (walk && depthLm < 24) {{
    if (isLandmark(walk)) landmarks.push(walk);
    walk = walk.parentElement;
    depthLm++;
  }}
  for (const lm of landmarks) {{
    const lmSel = landmarkAddress(lm);
    if (!lmSel) continue;
    for (const c of cands) {{
      // Absolute ids are already page-global; prefixing does not help.
      if (!c.sel || c.sel.charAt(0) === '#') continue;
      const scoped = lmSel + ' ' + c.sel;
      if (unique(scoped)) {{
        return {{ selector: scoped, source: 'landmark', unique: true }};
      }}
    }}
  }}

  // Positional fallback: nth-of-type chain anchored at the nearest ancestor with an id.
  // Weak — shared-parent / layout-fragile; heal treats source="position" as unsafe.
  let anchor = null, anchorSel = 'body';
  let cur = el.parentElement, depth = 0;
  while (cur && depth < 12) {{
    if (cur.id) {{ anchor = cur; anchorSel = '#' + esc(cur.id); break; }}
    cur = cur.parentElement; depth++;
  }}
  if (!anchor) anchor = document.body;
  const parts = [];
  cur = el; depth = 0;
  while (cur && cur !== anchor && cur.nodeType === 1 && depth < 14) {{
    const t = cur.tagName.toLowerCase();
    let n = 1, sib = cur;
    while ((sib = sib.previousElementSibling)) {{ if (sib.tagName === cur.tagName) n++; }}
    parts.unshift(t + ':nth-of-type(' + n + ')');
    cur = cur.parentElement; depth++;
  }}
  if (cur !== anchor || parts.length === 0) return {{ selector: '', source: 'none', unique: false }};
  const sel = anchorSel + ' > ' + parts.join(' > ');
  return {{ selector: sel, source: 'position', unique: unique(sel) }};
}}
"""

_MAX_SELECTOR_LEN = 400


async def build_element_selector(element: Any) -> Dict[str, Any]:
    """Compute the durable selector for a live Playwright element handle.

    Returns ``{"selector": str,
    "source": "id|data|href|aria|class|landmark|position", "unique": bool}`` or
    ``{}`` when no address could be built (detached handle, evaluate failure,
    empty result) — callers treat missing selectors as "grouped healing" rows,
    never as errors.
    """
    try:
        result = await element.evaluate(ELEMENT_SELECTOR_JS)
    except Exception:
        return {}
    if not isinstance(result, dict):
        return {}
    selector = str(result.get("selector") or "").strip()
    if not selector:
        return {}
    return {
        "selector": selector[:_MAX_SELECTOR_LEN],
        "source": str(result.get("source") or ""),
        "unique": bool(result.get("unique")),
    }


def merge_live_selector_into_metadata(
    meta: Optional[Dict[str, Any]],
    *,
    selector_info: Optional[Dict[str, Any]] = None,
    inventory_item: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Prefer live unique selector; fall back to discovery inventory crude selector.

    Used by Launch CTA scenarios so heal gets a durable ``elementSelector`` when
    live capture succeeded, without inventing uniqueness for inventory fallbacks.
    """
    out = dict(meta or {})
    info = selector_info if isinstance(selector_info, dict) else {}
    live_sel = str(info.get("selector") or "").strip()
    if live_sel:
        out["selector"] = live_sel[:_MAX_SELECTOR_LEN]
        out["selector_source"] = str(info.get("source") or "")
        # ``unique`` may be absent when reconstructing from a stamped scenario row.
        if info.get("unique") is not None:
            out["selector_unique"] = bool(info.get("unique"))
        elif info.get("selector_unique") is not None:
            out["selector_unique"] = bool(info.get("selector_unique"))
        return out
    if out.get("selector"):
        # Preserve caller-stamped uniqueness; otherwise mark inventory crude fallback.
        if "selector_unique" not in out and "selector_source" not in out:
            out["selector_source"] = "inventory"
        return out
    inv = inventory_item if isinstance(inventory_item, dict) else {}
    inv_el = inv.get("element") if isinstance(inv.get("element"), dict) else {}
    inv_meta = (
        inv.get("element_metadata")
        if isinstance(inv.get("element_metadata"), dict)
        else {}
    )
    crude = str(inv_el.get("selector") or inv_meta.get("selector") or "").strip()
    if crude:
        out["selector"] = crude[:_MAX_SELECTOR_LEN]
        out["selector_source"] = "inventory"
    return out


async def stamp_live_selector_on_element(
    handle: Any,
    element: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Merge ``build_element_selector`` (+ Phase 3 id/data_attrs) into an element dict.

    Capture must run while the handle is still attached (before click/hover that
    may navigate). Failures yield the original element unchanged.
    """
    out = dict(element or {})
    info = await build_element_selector(handle)
    if info.get("selector"):
        out["selector"] = str(info["selector"])
        out["selector_source"] = str(info.get("source") or "")
        out["selector_unique"] = bool(info.get("unique"))
    # Discovery-style attrs from the live node (probe remains source of truth).
    try:
        from core.interaction.discovery.snapshot_attrs import (
            SNAPSHOT_ATTRS_FN_JS,
            merge_attrs_into_element,
        )

        attrs_raw = await handle.evaluate(
            "(el) => {\n" + SNAPSHOT_ATTRS_FN_JS + "\nreturn __aaCaptureAttrs(el);\n}"
        )
        if isinstance(attrs_raw, dict):
            out = merge_attrs_into_element({**out, **attrs_raw})
    except Exception:
        pass
    return out
