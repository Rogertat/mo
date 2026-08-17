"""Shared analytics-tag family grouping for audit scoring.

When many DOM nodes use the same component (e.g. AEM ``a.cmp-button``), one
proven beacon means the tag is present on every sibling in that family.

This module is scoring/reporting only:
- Inherited rows must stay PASS or INFO (never FAIL/WARN), so Auto Heal does
  not attach ``expected_contract`` or deploy per-sibling rules.
- Unique heal selectors on the probed control are not rewritten.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

# Component families that usually share one Launch/AEP/GTM click rule.
_PRIORITY_FAMILIES = (
    "aem_cmp_button",
    "uob_dtm_button",
    "kauvery_wp_button",
)

_STATE_CLASS_TOKENS = frozenset(
    {
        "visible",
        "active",
        "show",
        "shown",
        "hide",
        "hidden",
        "open",
        "opened",
        "closed",
        "is-visible",
        "is-active",
        "is-open",
        "is-hidden",
    }
)

STAMP_ATTR = "data-xdr-shared-tag"

SNAPSHOT_VISIBLE_JS = r"""
(() => {
  const SEL = %SEL%;
  const ATTR = %ATTR%;
  const clean = (t) => String(t || '').replace(/\s+/g, ' ').trim();
  let nodes = [];
  try { nodes = Array.from(document.querySelectorAll(SEL)); } catch (e) { return JSON.stringify([]); }
  const isVisible = (el) => {
    const st = window.getComputedStyle(el);
    if (!st || st.display === 'none' || st.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };
  const out = [];
  nodes.forEach((el, i) => {
    if (!isVisible(el)) return;
    const stamp = 'st' + String(out.length + 1);
    el.setAttribute(ATTR, stamp);
    out.push({
      index: out.length + 1,
      tag: (el.tagName || '').toLowerCase(),
      text: clean(el.getAttribute('aria-label') || el.innerText || el.textContent || el.getAttribute('value') || '').slice(0, 120),
      class_name: clean((typeof el.className === 'string' ? el.className : (el.getAttribute('class') || ''))).slice(0, 240),
      role: clean(el.getAttribute('role') || '').toLowerCase(),
      href: clean(el.getAttribute('href') || el.href || ''),
      input_type: clean(el.getAttribute('type') || '').toLowerCase(),
      placement_id: el.closest('.hero, [class*="hero"], [class*="banner"]') ? 'hero_banner' : '',
      selector: '[' + ATTR + '="' + stamp + '"]',
    });
  });
  return JSON.stringify(out);
})()
"""


def probe_family_cap() -> int:
    """Max component families to exercise per catalog key. 0 = every family.

    Reuses ``AUDIT_CDP_MAX_PER_KEY`` as a click budget, not an inventory cap.
    """
    raw = os.getenv("AUDIT_CDP_MAX_PER_KEY")
    if raw is None or not str(raw).strip():
        raw = os.getenv("AUDIT_CDP_MAX_BUTTONS")
    try:
        current = max(0, int(raw)) if raw is not None and str(raw).strip() else 0
    except ValueError:
        current = 0
    try:
        from core.audit.cdp_slice.fast_probes import effective_probe_cap

        return effective_probe_cap(current)
    except Exception:
        return current


def _norm(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _stable_classes(control: Mapping[str, Any]) -> str:
    raw = _norm(control.get("class_name") or control.get("class") or "")
    tokens = sorted(
        tok
        for tok in raw.replace(",", " ").split()
        if tok and tok not in _STATE_CLASS_TOKENS
    )
    return " ".join(tokens)


def share_family(control: Optional[Mapping[str, Any]]) -> str:
    """Return a component-family id (not a unique heal selector)."""
    if not isinstance(control, Mapping):
        return "unknown"
    tag = _norm(control.get("tag"))
    role = _norm(control.get("role"))
    classes = _stable_classes(control)
    selector = _norm(control.get("selector"))
    href = _norm(control.get("href"))
    input_type = _norm(control.get("input_type"))
    blob = f"{classes} {selector} {href}"

    if "cmp-button" in blob or "data-cmp-clickable" in blob or "data-ctaname" in blob:
        return "aem_cmp_button"
    if "dtm-button" in blob or "button_name" in blob:
        return "uob_dtm_button"
    if "btnlink" in blob or "btn-link" in classes:
        return "kauvery_wp_button"
    class_tokens = classes.split()
    if tag == "a" and "lnk" in class_tokens:
        return "kauvery_wp_button"

    btn_tokens = [
        tok
        for tok in class_tokens
        if tok in {"btn", "button"}
        or tok.startswith("btn-")
        or tok.endswith("-button")
        or tok.endswith("_button")
    ]
    if (
        btn_tokens
        or tag == "button"
        or role == "button"
        or (tag == "input" and input_type in {"button", "submit", "image"})
    ):
        sig = " ".join(sorted(set(btn_tokens))) or tag or "button"
        return f"button:{sig}"

    if tag == "a":
        link_sig = " ".join(class_tokens[:3]) or "a"
        return f"link:{link_sig}"

    parts = [p for p in (tag, role, " ".join(class_tokens[:3])) if p]
    return ":".join(parts) or "unknown"


def family_priority(family: str) -> int:
    fam = str(family or "")
    if fam in _PRIORITY_FAMILIES:
        return _PRIORITY_FAMILIES.index(fam)
    if fam.startswith("button:"):
        return 10
    return 50


def _rep_sort_key(entry: Mapping[str, Any]) -> tuple:
    control = entry.get("control") if isinstance(entry.get("control"), Mapping) else {}
    placement = _norm(control.get("placement_id"))
    mapped = entry.get("mapped_keys") or set()
    mapped_n = len(mapped) if hasattr(mapped, "__len__") else 0
    hero = 0 if placement == "hero_banner" else 1
    return (hero, -mapped_n, _norm(control.get("text") or control.get("selector")))


def assign_probe_roles(
    entries: Sequence[Dict[str, Any]],
    *,
    ordered_keys: Sequence[str],
    probe_cap: int,
) -> None:
    """Mark each mapped-registry entry as probe, inherit, or unprobed."""
    click_every = False
    try:
        from core.audit.cdp_slice.fast_probes import click_every_cta_enabled

        click_every = bool(click_every_cta_enabled())
    except Exception:
        click_every = False

    for entry in entries:
        control = entry.get("control") if isinstance(entry.get("control"), dict) else {}
        family = share_family(control)
        entry["shared_tag_family"] = family
        if click_every:
            entry["shared_tag_role"] = "probe"
            entry["shared_tag_probe_identity"] = str(entry.get("identity") or "")
        else:
            entry["shared_tag_role"] = "unprobed"
            entry["shared_tag_probe_identity"] = ""

    if click_every:
        return

    by_family: Dict[str, List[Dict[str, Any]]] = {}
    for entry in entries:
        by_family.setdefault(str(entry.get("shared_tag_family") or "unknown"), []).append(
            entry
        )

    probed_families: Set[str] = set()
    for key in ordered_keys:
        key_n = str(key or "").strip().lower()
        if not key_n:
            continue
        fams = [
            fam
            for fam, group in by_family.items()
            if any(
                key_n
                in {
                    str(k or "").strip().lower()
                    for k in (entry.get("mapped_keys") or set())
                }
                for entry in group
            )
        ]
        fams.sort(
            key=lambda fam: (
                family_priority(fam),
                -len(by_family.get(fam) or []),
                fam,
            )
        )
        limit = len(fams) if int(probe_cap or 0) <= 0 else min(len(fams), int(probe_cap))
        for fam in fams[:limit]:
            if fam in probed_families:
                continue
            group = by_family.get(fam) or []
            if not group:
                continue
            rep = sorted(group, key=_rep_sort_key)[0]
            rep["shared_tag_role"] = "probe"
            probed_families.add(fam)

    for fam, group in by_family.items():
        probes = [entry for entry in group if entry.get("shared_tag_role") == "probe"]
        if not probes:
            continue
        probe_id = str(probes[0].get("identity") or "")
        for entry in group:
            if entry.get("shared_tag_role") == "probe":
                entry["shared_tag_probe_identity"] = str(entry.get("identity") or "")
                continue
            entry["shared_tag_role"] = "inherit"
            entry["shared_tag_probe_identity"] = probe_id


def inherited_metadata(
    base_meta: Optional[Mapping[str, Any]],
    *,
    family: str,
    probed_label: str,
    sibling_labels: Sequence[str],
    sibling_count: int,
) -> Dict[str, Any]:
    """Reporting metadata for a sibling row. Heal must ignore these rows."""
    meta = dict(base_meta or {})
    meta["shared_tag_inherited"] = True
    meta["heal_eligible"] = False
    meta["shared_tag_family"] = family
    meta["shared_tag_probed_label"] = probed_label
    meta["shared_tag_sibling_count"] = int(sibling_count)
    meta["shared_tag_siblings"] = [str(x) for x in list(sibling_labels)[:40]]
    return meta


def inherited_pass_details(
    *,
    key_label: str,
    probed_label: str,
    family: str,
    count: int,
) -> str:
    return (
        f"Same {key_label} tag as '{probed_label}' "
        f"(shared component family {family}; {count} elements)."
    )


def inherited_info_details(
    *,
    probed_label: str,
    family: str,
    probe_status: str,
) -> str:
    return (
        f"Same component family as '{probed_label}' ({family}); "
        f"not independently scored as missing "
        f"(representative was {probe_status})."
    )


def unprobed_details(*, family: str) -> str:
    return (
        f"Control present (family {family}); not exercised "
        f"(shared-tag probe budget). Not scored as tag-missing."
    )


def snapshot_visible_js(selector: str) -> str:
    return SNAPSHOT_VISIBLE_JS.replace("%SEL%", json.dumps(selector or "")).replace(
        "%ATTR%", json.dumps(STAMP_ATTR)
    )


def parse_snapshot(raw: Any) -> List[Dict[str, Any]]:
    if isinstance(raw, list):
        return [row for row in raw if isinstance(row, dict)]
    if isinstance(raw, str) and raw.strip():
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
    return []


def choose_probe_control(
    controls: Sequence[Mapping[str, Any]],
    *,
    probe_cap: int = 1,
) -> List[Mapping[str, Any]]:
    """Pick up to ``probe_cap`` family representatives from a flat control list."""
    if not controls:
        return []
    entries = [
        {
            "identity": str(i),
            "control": dict(control),
            "mapped_keys": {"_"},
        }
        for i, control in enumerate(controls)
        if isinstance(control, Mapping)
    ]
    assign_probe_roles(
        entries, ordered_keys=["_"], probe_cap=max(0, int(probe_cap or 0))
    )
    return [
        entry["control"]
        for entry in entries
        if entry.get("shared_tag_role") == "probe" and isinstance(entry.get("control"), dict)
    ]


def siblings_in_family(
    controls: Sequence[Mapping[str, Any]],
    *,
    family: str,
    probed_selector: str = "",
) -> List[Mapping[str, Any]]:
    out: List[Mapping[str, Any]] = []
    probed = str(probed_selector or "")
    for control in controls:
        if not isinstance(control, Mapping):
            continue
        if share_family(control) != family:
            continue
        if probed and str(control.get("selector") or "") == probed:
            continue
        out.append(control)
    return out
