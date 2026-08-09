"""Popup and overlay interaction probes (modal, alert, tooltip, drawer, fullscreen)."""

from __future__ import annotations

import logging
import re
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from core.audit.interaction_scope import InteractionScopeRunner, scope_includes_key
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import (
    log_subtype_probe_crawls,
    scroll_control_into_view_if_needed,
    subtype_keys_for_scope,
)


LABEL_EL_EL_TAGNAME_TOLOWERCASE = "el => (el.tagName || '').toLowerCase()"
LABEL_APPLY_NOW = "Apply Now"

logger = logging.getLogger(__name__)

MAX_PROBES_PER_SUBTYPE = 2
MAX_POPUP_TRIGGER_PROBES = 12

# Buttons/links whose label announces a fullscreen-overlay opener. Deliberately narrow:
# "open …" verbs guard against matching the overlay's own Close/dismiss controls.
_OVERLAY_TRIGGER_PATTERN = re.compile(
    r"(open|show|view|launch)[^.]{0,40}(overlay|full.?screen)|"
    r"(overlay|full.?screen)[^.]{0,40}(open|show|view|launch)",
    re.IGNORECASE,
)

# Modal / dialog openers — NOT nav menu dropdown toggles.
_POPUP_TRIGGER_SELECTOR = (
    "[data-bs-toggle='modal'], [data-toggle='modal'], "
    "[data-modal], [data-popup], [data-dialog], "
    "[data-modal-open], [data-open-modal], [data-popup-open], "
    "[data-modal-target], [data-popup-target], [data-popup-trigger], [data-modal-trigger], "
    "[data-bs-target*='modal' i], [data-target*='modal' i], "
    "[aria-controls*='modal' i], "
    "[class*='view-profile' i], "
    ".team-card[data-leader-id], "
    "button[data-product], [data-apply-modal], "
    "[class*='open-modal' i], [class*='show-modal' i], "
    "[class*='popup'] button, [class*='popup'] a"
)

_POPUP_TRIGGER_TEXT_RE = re.compile(
    r"\b("
    r"view profile|view details|apply now|express interest|"
    r"open (?:the )?(?:modal|popup|dialog)|show (?:modal|popup)"
    r")\b",
    re.IGNORECASE,
)

_POPUP_OPENER_STAMP_ATTR = "data-audit-popup-opener"

# Explicit modal-wiring attrs (shared by CTA skip + popup discovery).
_POPUP_MODAL_ATTR_KEYS = (
    "data-modal",
    "data-popup",
    "data-dialog",
    "data-modal-open",
    "data-open-modal",
    "data-popup-open",
    "data-modal-target",
    "data-popup-target",
    "data-popup-trigger",
    "data-modal-trigger",
    "data-apply-modal",
    "data-bs-toggle",
    "data-toggle",
)


def looks_like_popup_modal_opener(
    *,
    label: str = "",
    class_name: str = "",
    attrs: Optional[Dict[str, Any]] = None,
    tag: str = "",
) -> bool:
    """True when a control opens a modal/dialog (popup probe owns it, not card_click/CTA).

    Leadership ``View Profile`` / product ``Apply Now`` cards are modal openers; classifying
    them again as card_click duplicates the same physical interaction in audit results.
    """
    text = str(label or "").strip()
    cls = str(class_name or "").lower()
    attr_map = {
        str(k).lower(): str(v or "").strip().lower()
        for k, v in dict(attrs or {}).items()
    }
    if _POPUP_TRIGGER_TEXT_RE.search(text):
        return True
    if "view-profile" in cls or "view_profile" in cls:
        return True
    if "team-card" in cls and (
        attr_map.get("data-leader-id") or "view profile" in text.lower()
    ):
        return True
    for key in _POPUP_MODAL_ATTR_KEYS:
        val = attr_map.get(key)
        if not val:
            continue
        if key in {"data-bs-toggle", "data-toggle"}:
            if val == "modal":
                return True
            continue
        return True
    if attr_map.get("data-product") and (
        "apply" in text.lower() or attr_map.get("data-apply-modal")
    ):
        return True
    _ = tag  # reserved for future tag-specific heuristics
    return False


def _popup_opener_specificity(tag: str, class_name: str) -> int:
    """Higher = prefer as the single opener when card + inner button both match."""
    tag_l = str(tag or "").lower()
    cls = str(class_name or "").lower()
    if tag_l in {"button", "a", "input"} or "view-profile" in cls or "view_profile" in cls:
        return 3
    if "team-card" in cls or tag_l in {"div", "article", "section"}:
        return 1
    return 2


def _canonical_popup_opener_key(
    *,
    stamp_id: str = "",
    label: str = "",
    leader_id: str = "",
    product: str = "",
    section_hint: str = "",
) -> str:
    """Stable identity for one physical modal opener (card vs inner button share this)."""
    if stamp_id:
        return f"stamp:{stamp_id}"
    action = ""
    m = _POPUP_TRIGGER_TEXT_RE.search(str(label or ""))
    if m:
        action = m.group(0).casefold()
    else:
        action = " ".join(str(label or "").split()).casefold()[:40]
    if leader_id:
        return f"leader:{leader_id.casefold()}|action:{action or 'open'}"
    if product:
        return f"product:{product.casefold()}|action:{action or 'open'}"
    if section_hint and action:
        return f"section:{section_hint.casefold()}|action:{action}"
    return " :: ".join(part for part in (action, section_hint.casefold()) if part)


_DISCOVER_MODAL_OPENERS_JS = """
() => {
  const ATTR = %r;
  document.querySelectorAll('[' + ATTR + ']').forEach((el) => el.removeAttribute(ATTR));
  const results = [];
  let stamp = 0;
  const seen = new Set();
  // Do not treat opacity:0 scroll-reveal placeholders as absent — cards like products.html
  // use .animate-on-scroll until IntersectionObserver adds .visible.
  const stampable = (el) => {
    if (!el || !el.getBoundingClientRect) return false;
    const st = window.getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden') return false;
    if (el.getAttribute('aria-hidden') === 'true') return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };
  const clickable = (el) => {
    const tag = (el.tagName || '').toLowerCase();
    return (
      tag === 'button' ||
      tag === 'a' ||
      tag === 'input' ||
      el.getAttribute('role') === 'button' ||
      el.hasAttribute('data-product') ||
      el.hasAttribute('data-apply-modal') ||
      el.hasAttribute('data-modal-open') ||
      el.hasAttribute('data-popup-open') ||
      el.hasAttribute('data-modal-target') ||
      el.hasAttribute('data-popup-target')
    );
  };
  const modals = [
    ...document.querySelectorAll(
      '[role="dialog"], [aria-modal="true"], .modal-overlay, [data-popup-name], ' +
      '[class*="modal-overlay" i], [id*="modal" i][class*="overlay" i], [class*="modal" i][role="presentation"]'
    ),
  ];
  const modalMetas = modals
    .map((m) => {
      const id = m.id || '';
      const popupName = m.getAttribute('data-popup-name') || '';
      const titleEl = m.querySelector('h1,h2,h3,[id*="title" i], .modal-title, .modal-header h2');
      const title = (popupName || (titleEl && titleEl.textContent) || id || 'Modal')
        .replace(/\\s+/g, ' ')
        .trim();
      return { el: m, id, popupName, title: title.slice(0, 80) };
    })
    .filter((m) => m.id || m.popupName || m.el.getAttribute('role') === 'dialog');

  const stampOpener = (el, meta) => {
    if (!el || seen.has(el) || !clickable(el) || !stampable(el)) return;
    seen.add(el);
    stamp += 1;
    el.setAttribute(ATTR, String(stamp));
    const text = (el.textContent || el.getAttribute('aria-label') || '')
      .replace(/\\s+/g, ' ')
      .trim();
    const product = el.getAttribute('data-product') || '';
    let sectionTitle = '';
    const card = el.closest(
      '.product-card, .card, [class*="product-card" i], [data-product], article, section'
    );
    if (card) {
      const h = card.querySelector('h1,h2,h3,h4,h5,h6,[class*="title" i]');
      if (h) sectionTitle = (h.textContent || '').replace(/\\s+/g, ' ').trim();
    }
    results.push({
      stamp: String(stamp),
      text: text.slice(0, 120),
      modalTitle: meta.title,
      modalId: meta.id,
      popupName: meta.popupName,
      product,
      sectionTitle: sectionTitle.slice(0, 80),
    });
  };

  for (const meta of modalMetas) {
    const id = meta.id;
    if (!id) continue;
    const esc =
      window.CSS && typeof window.CSS.escape === 'function'
        ? window.CSS.escape(id)
        : id.replace(/[^a-zA-Z0-9_-]/g, '\\\\$&');
    document
      .querySelectorAll(
        `[aria-controls="${esc}"], [data-target="#${esc}"], [data-bs-target="#${esc}"], [href="#${esc}"]`
      )
      .forEach((el) => stampOpener(el, meta));
  }

  document
    .querySelectorAll(
      '[data-apply-modal], [data-modal-open], [data-open-modal], [data-popup-open], [data-modal-target], ' +
      '[data-popup-target], [data-popup-trigger], [data-modal-trigger], [data-modal], [data-popup]'
    )
    .forEach((el) => {
      const target =
        el.getAttribute('data-modal-target') ||
        el.getAttribute('data-popup-target') ||
        el.getAttribute('data-modal-open') ||
        el.getAttribute('data-open-modal') ||
        el.getAttribute('data-popup-open') ||
        el.getAttribute('data-modal') ||
        el.getAttribute('data-popup') ||
        '';
      const norm = String(target || '').replace(/^#/, '');
      const meta =
        modalMetas.find((m) => m.id && (m.id === norm || m.id === target)) || modalMetas[0];
      if (meta) stampOpener(el, meta);
    });

  if (modalMetas.length) {
    const applyRe = /\\b(apply now|express interest|get quote|enquire now|request info)\\b/i;
    document.querySelectorAll('button, [role="button"], a').forEach((el) => {
      const text = (el.textContent || '').replace(/\\s+/g, ' ');
      if (!applyRe.test(text)) return;
      stampOpener(el, modalMetas[0]);
    });
    document.querySelectorAll('[data-product]').forEach((el) => stampOpener(el, modalMetas[0]));
  }

  return results;
}
""" % _POPUP_OPENER_STAMP_ATTR

_IS_DROPDOWN_TRIGGER_JS = """
(el) => {
  if (!el) return true;
  const cls = String(el.className || '').toLowerCase();
  if (
    cls.includes('nav-dropdown-toggle') ||
    cls.includes('dropdown-toggle') ||
    cls.includes('dropdown-btn') ||
    cls.includes('menu-toggle')
  ) {
    return true;
  }
  const toggle = String(
    el.getAttribute('data-bs-toggle') || el.getAttribute('data-toggle') || ''
  ).toLowerCase();
  if (toggle === 'dropdown' || toggle === 'collapse') return true;
  const haspopup = String(el.getAttribute('aria-haspopup') || '').toLowerCase();
  if (['true', 'menu', 'listbox'].includes(haspopup) && toggle !== 'modal') return true;
  let cur = el;
  for (let depth = 0; cur && depth < 8; depth++) {
    const tag = (cur.tagName || '').toLowerCase();
    if (tag === 'nav' || (tag === 'header' && depth > 0)) {
      const modalWired =
        toggle === 'modal' ||
        el.hasAttribute('data-modal') ||
        el.hasAttribute('data-popup') ||
        el.hasAttribute('data-dialog') ||
        String(el.getAttribute('data-bs-target') || '').toLowerCase().includes('modal') ||
        String(el.getAttribute('data-target') || '').toLowerCase().includes('modal');
      if (!modalWired) return true;
      break;
    }
    cur = cur.parentElement;
  }
  return false;
}
// __popup_dropdown_opener_check__
"""


def _matches_overlay_trigger_text(text: str) -> bool:
    return bool(_OVERLAY_TRIGGER_PATTERN.search(" ".join(str(text or "").split())))

POPUP_OVERLAY_SUBTYPE_KEYS = frozenset(
    {
        "modal_interaction",
        "alert_popup",
        "tooltip",
        "side_drawer",
        "fullscreen_overlay",
    }
)

_SUBTYPE_SELECTORS: Dict[str, str] = {
    "modal_interaction": (
        "[role='dialog']:not([aria-hidden='true']), "
        "[aria-modal='true']:not([aria-hidden='true']), .modal.show, .modal-open [role='dialog']"
    ),
    "alert_popup": "[role='alertdialog'], .alert-dialog, [class*='alert-modal']",
    "tooltip": "[role='tooltip'], [data-tooltip], [data-bs-toggle='tooltip'], .tooltip",
    "side_drawer": (
        "[class*='drawer'], [class*='offcanvas'], aside[class*='slide'], "
        "[aria-expanded='true'][aria-controls*='drawer' i], [class*='side-panel']"
    ),
    "fullscreen_overlay": (
        ".overlay:not([style*='display: none']), [class*='fullscreen-overlay'], "
        "[class*='modal-backdrop'], [style*='position: fixed'][style*='inset: 0']"
    ),
}

_SCENARIO_IDS = {
    "modal_interaction": "modal_interaction_tracking",
    "alert_popup": "alert_popup_tracking",
    "tooltip": "tooltip_tracking",
    "side_drawer": "side_drawer_tracking",
    "fullscreen_overlay": "fullscreen_overlay_tracking",
}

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
        scenario_id=_SCENARIO_IDS.get(subtype_key, "popup_overlay_tracking"),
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
            tag = (await control.evaluate(LABEL_EL_EL_TAGNAME_TOLOWERCASE) or "").strip()
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or f"{tag} overlay"
            # F7: bring the control into view BEFORE the capture window opens, so a
            # site scroll beacon fired by this scroll can't contaminate the evidence
            await scroll_control_into_view_if_needed(control, timeout=3000)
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
            logger.debug("Popup overlay probe failed for %s index %s: %s", subtype_key, index, exc)
            continue

    return scenarios


async def _is_dropdown_menu_opener(control) -> bool:
    try:
        return bool(await control.evaluate(_IS_DROPDOWN_TRIGGER_JS))
    except Exception:
        return False


async def _read_popup_control_label(control, *, fallback: str = "") -> str:
    label = (await control.inner_text() or "").strip()
    aria = (await control.get_attribute("aria-label") or "").strip()
    raw = label or aria or fallback
    match = _POPUP_TRIGGER_TEXT_RE.search(raw)
    if match:
        phrase = match.group(0).strip()
        lowered = phrase.casefold()
        if lowered == "view profile":
            return "View Profile"
        if lowered == "apply now":
            return LABEL_APPLY_NOW
        if lowered == "express interest":
            return "Express Interest"
        return phrase
    # Team cards: prefer a short action label when the card opens a profile modal.
    try:
        heading = await control.evaluate(
            """
            (el) => {
              const pick = (node) => {
                if (!node) return '';
                const h = node.querySelector('h1,h2,h3,h4,h5,h6,[class*="name" i]');
                if (h) return (h.textContent || '').trim();
                return '';
              };
              return pick(el) || pick(el.closest('.team-card, [data-leader-id]'));
            }
            """
        )
        heading_text = str(heading or "").strip()
        cls = str(await control.get_attribute("class") or "").casefold()
        if heading_text and ("team-card" in cls or await control.get_attribute("data-leader-id")):
            return "View Profile"
        if await control.get_attribute("data-product"):
            return LABEL_APPLY_NOW
    except Exception:
        pass
    cleaned = " ".join(raw.split())
    return cleaned[:80] if cleaned else fallback


_REVEAL_POPUP_DISCOVERY_TARGETS_JS = """
() => {
  // __popup_discovery_prep__
  document.querySelectorAll('.animate-on-scroll:not(.visible)').forEach((el) => {
    el.classList.add('visible');
  });
  document.querySelectorAll('[data-filter-group]').forEach((group) => {
    const targetSelector = group.getAttribute('data-filter-target');
    if (!targetSelector) return;
    document.querySelectorAll(targetSelector).forEach((item) => {
      item.style.display = '';
    });
  });
}
"""


async def _prepare_page_for_popup_discovery(page) -> None:
    """Reveal scroll-animated and filter-hidden controls before modal opener discovery."""
    try:
        await page.evaluate(_REVEAL_POPUP_DISCOVERY_TARGETS_JS)
    except Exception as exc:
        logger.debug("popup discovery page prep failed: %s", exc)


async def _cleanup_popup_opener_stamps(page) -> None:
    try:
        await page.evaluate(
            """
            (attr) => {
              document.querySelectorAll('[' + attr + ']').forEach((el) => el.removeAttribute(attr));
            }
            """,
            _POPUP_OPENER_STAMP_ATTR,
        )
    except Exception:
        pass


async def _gather_modal_wired_openers(page) -> List[tuple[Any, str, str, Dict[str, str]]]:
    """Find openers wired to on-page modals (including hidden overlays like #applyModal)."""
    rows: List[tuple[Any, str, str, Dict[str, str]]] = []
    try:
        opener_meta = await page.evaluate(_DISCOVER_MODAL_OPENERS_JS)
    except Exception as exc:
        logger.debug("modal opener discovery failed: %s", exc)
        return rows

    for meta in opener_meta or []:
        stamp = str(meta.get("stamp") or "").strip()
        if not stamp:
            continue
        control = page.locator(f'[{_POPUP_OPENER_STAMP_ATTR}="{stamp}"]').first
        label = str(meta.get("text") or "").strip()
        if not label:
            label = str(meta.get("modalTitle") or LABEL_APPLY_NOW).strip()
        label = await _read_popup_control_label(control, fallback=label)
        tag = (await control.evaluate(LABEL_EL_EL_TAGNAME_TOLOWERCASE) or "button").strip()
        modal_meta = {
            "stamp": stamp,
            "modal_title": str(meta.get("modalTitle") or "").strip(),
            "modal_id": str(meta.get("modalId") or "").strip(),
            "popup_name": str(meta.get("popupName") or "").strip(),
            "product": str(meta.get("product") or "").strip(),
            "section_title": str(meta.get("sectionTitle") or "").strip(),
        }
        rows.append((control, label, tag, modal_meta))
    return rows


async def _gather_popup_opener_controls(page) -> List[tuple[Any, str, str, Dict[str, str]]]:
    """Collect clickable controls that open modals/dialogs (not nav dropdown menus)."""
    await _prepare_page_for_popup_discovery(page)
    ordered: List[tuple[Any, str, str, Dict[str, str]]] = []
    # canonical_key -> index in ordered (so we can replace a weak card match with a button)
    seen_index: Dict[str, int] = {}

    async def _consider(control, *, prefer_label: str = "", modal_meta: Optional[Dict[str, str]] = None) -> None:
        try:
            stamp_id = str((modal_meta or {}).get("stamp") or "").strip()
            existing_stamp = str(await control.get_attribute(_POPUP_OPENER_STAMP_ATTR) or "").strip()
            if existing_stamp and not stamp_id:
                return
            product_attr = str(await control.get_attribute("data-product") or "").strip()
            apply_modal_attr = str(await control.get_attribute("data-apply-modal") or "").strip()
            if (
                not stamp_id
                and not product_attr
                and not apply_modal_attr
                and not await control.is_visible()
            ):
                return
            if await _is_dropdown_menu_opener(control):
                return
            tag = (await control.evaluate(LABEL_EL_EL_TAGNAME_TOLOWERCASE) or "").strip()
            class_name = str(await control.get_attribute("class") or "")
            label = await _read_popup_control_label(
                control,
                fallback=prefer_label or f"{tag} control",
            )
            # Prefer ancestor card identity so outer .team-card and inner View Profile share a key.
            try:
                leader_id = str(
                    await control.evaluate(
                        """
                        (el) => {
                          const own = el.getAttribute('data-leader-id');
                          if (own) return own;
                          const card = el.closest('[data-leader-id]');
                          return card ? (card.getAttribute('data-leader-id') || '') : '';
                        }
                        """
                    )
                    or ""
                ).strip()
            except Exception:
                leader_id = str(await control.get_attribute("data-leader-id") or "").strip()
            product = product_attr or str(await control.get_attribute("data-product") or "").strip()
            if not product and modal_meta:
                product = str(modal_meta.get("product") or "").strip()
            section_hint = str((modal_meta or {}).get("section_title") or "").strip()
            if not section_hint:
                try:
                    section_hint = str(
                        await control.evaluate(
                            """
                            (el) => {
                              const card = el.closest(
                                '.team-card, [data-leader-id], .product-card, [data-product], .card, article'
                              ) || el;
                              const h = card.querySelector(
                                'h1,h2,h3,h4,h5,h6,[class*="name" i], [class*="title" i]'
                              );
                              return h ? (h.textContent || '').trim() : '';
                            }
                            """
                        )
                        or ""
                    ).strip()
                except Exception:
                    section_hint = ""
            dedupe_key = _canonical_popup_opener_key(
                stamp_id=stamp_id,
                label=label,
                leader_id=leader_id,
                product=product,
                section_hint=section_hint,
            )
            if not dedupe_key:
                return
            specificity = _popup_opener_specificity(tag, class_name)
            meta = dict(modal_meta or {})
            if section_hint and not meta.get("section_title"):
                meta["section_title"] = section_hint
            if product and not meta.get("product"):
                meta["product"] = product
            if leader_id and not meta.get("leader_id"):
                meta["leader_id"] = leader_id
            if dedupe_key in seen_index:
                prev_i = seen_index[dedupe_key]
                prev_control, prev_label, prev_tag, prev_meta = ordered[prev_i]
                prev_cls = ""
                try:
                    prev_cls = str(await prev_control.get_attribute("class") or "")
                except Exception:
                    prev_cls = ""
                prev_spec = _popup_opener_specificity(prev_tag, prev_cls)
                if specificity <= prev_spec:
                    return
                ordered[prev_i] = (control, label, tag, meta)
                return
            seen_index[dedupe_key] = len(ordered)
            ordered.append((control, label, tag, meta))
        except Exception as exc:
            logger.debug("popup opener candidate skipped: %s", exc)

    for control, label, tag, modal_meta in await _gather_modal_wired_openers(page):
        await _consider(control, prefer_label=label, modal_meta=modal_meta)

    selector_loc = page.locator(_POPUP_TRIGGER_SELECTOR)
    selector_total = await selector_loc.count()
    for index in range(selector_total):
        await _consider(selector_loc.nth(index))

    clickables = page.locator("button, [role='button'], a, .team-card")
    clickable_total = min(await clickables.count(), 100)
    for index in range(clickable_total):
        control = clickables.nth(index)
        try:
            text = " ".join(((await control.inner_text()) or "").split())
        except Exception:
            text = ""
        if not _POPUP_TRIGGER_TEXT_RE.search(text):
            continue
        await _consider(control)

    return ordered


async def _run_popup_trigger_subtype(
    page,
    *,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    """Probe controls that open modal/dialog overlays (e.g. View Profile), not nav dropdowns."""
    scenarios: List[Dict[str, Any]] = []
    candidates = await _gather_popup_opener_controls(page)
    tested = 0

    try:
        for control, control_label, tag, modal_meta in candidates:
            if tested >= MAX_POPUP_TRIGGER_PROBES:
                break
            try:
                section_heading = ""
                try:
                    from core.interaction.cta_engine import read_cta_context_fields

                    cta_ctx = await read_cta_context_fields(control)
                    section_heading = str(cta_ctx.get("section_heading") or "").strip()
                except Exception:
                    section_heading = ""
                if not section_heading:
                    section_heading = str(modal_meta.get("section_title") or "").strip()

                selector = ""
                try:
                    handle = await control.element_handle()
                    if handle:
                        from core.interaction.element_selector import build_element_selector

                        sel_info = await build_element_selector(handle)
                        selector = str(sel_info.get("selector") or "").strip()
                except Exception:
                    selector = ""

                await scroll_control_into_view_if_needed(control, timeout=3000)

                async def _interact(target=control, target_tag=tag) -> None:
                    if target_tag == "select":
                        options = target.locator("option")
                        if await options.count() > 1:
                            value = await options.nth(1).get_attribute("value")
                            if value:
                                await target.select_option(value=value, timeout=3000)
                            else:
                                await target.click(timeout=3000)
                        else:
                            await target.click(timeout=3000)
                    else:
                        await target.click(timeout=3000)

                expanded = await control.get_attribute("aria-expanded")
                from core.interaction.element_selector import stamp_live_selector_on_element

                product = str(modal_meta.get("product") or "").strip()
                element = await stamp_live_selector_on_element(
                    control,
                    {
                        "text": control_label,
                        "control_label": control_label,
                        "section_heading": section_heading,
                        "nearest_heading": section_heading,
                        "product": product,
                        "tag": tag,
                        "interaction_kind": "popup",
                    },
                )
                modal_title = str(modal_meta.get("modal_title") or modal_meta.get("popup_name") or "").strip()
                evidence_lines = [
                    f"Control: {control_label}",
                    f"Tag: {tag}",
                    f"aria-expanded: {expanded or 'n/a'}",
                    "Popup trigger: modal/dialog opener",
                ]
                if modal_title:
                    evidence_lines.append(f'Modal: "{modal_title}"')
                if modal_meta.get("modal_id"):
                    evidence_lines.append(f"Modal id: {modal_meta['modal_id']}")
                if modal_meta.get("product"):
                    evidence_lines.append(f"Product: {modal_meta['product']}")

                scenarios.append(
                    await evaluate_probe_interaction(
                        page,
                        _interact,
                        scenario_id="popup_tracking",
                        scenario_title="Pop up interaction Tracking",
                        interaction_filter_key="popup",
                        element={
                            "text": control_label,
                            "control_label": control_label,
                            "section_heading": section_heading,
                            "nearest_heading": section_heading,
                            "product": product,
                            "selector": selector,
                            "interaction_kind": "popup",
                        },
                        prescriptive_mode=prescriptive_mode,
                        platform=platform,
                        session=session,
                        interaction_kind="popup",
                        control_label=control_label,
                        evidence_lines=evidence_lines,
                        audit_logger=audit_logger,
                        log_label=control_label,
                    )
                )
                try:
                    from core.interaction.cta_engine import escape_popup

                    await escape_popup(page)
                except Exception:
                    pass
                tested += 1
            except Exception as exc:
                logger.debug("Popup trigger probe failed for %r: %s", control_label[:80], exc)
                continue
    finally:
        await _cleanup_popup_opener_stamps(page)

    return scenarios


_POPUP_OVERLAY_SUBTYPES = frozenset({"modal_interaction", "alert_popup"})


def _popup_triggers_requested(scope_runner: Optional[InteractionScopeRunner]) -> bool:
    """True when a scoped audit explicitly includes the unified pop up interaction key."""
    if not scope_runner or not scope_runner.is_scoped:
        return False
    return "popup" in set(scope_runner.interaction_scope or [])


def popup_overlay_subtype_keys_for_scope(
    scope_runner: Optional[InteractionScopeRunner],
) -> Set[str]:
    subtypes = subtype_keys_for_scope(POPUP_OVERLAY_SUBTYPE_KEYS, scope_runner)
    # Pop up interaction covers modal + alert overlays; keep legacy scope keys working too.
    if scope_runner and scope_runner.is_scoped:
        scoped = set(scope_runner.interaction_scope or [])
        if "popup" in scoped:
            subtypes.update(_POPUP_OVERLAY_SUBTYPES)
        elif scoped.intersection(_POPUP_OVERLAY_SUBTYPES):
            subtypes.update(scoped.intersection(_POPUP_OVERLAY_SUBTYPES))
    return subtypes


async def run_popup_overlay_probe(
    page,
    *,
    audit_logger=None,
    scope_runner: Optional[InteractionScopeRunner] = None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    subtypes = popup_overlay_subtype_keys_for_scope(scope_runner)
    popup_triggers_requested = _popup_triggers_requested(scope_runner)
    if not subtypes and not popup_triggers_requested:
        return []

    scenarios: List[Dict[str, Any]] = []
    probed_counts: Dict[str, int] = {key: 0 for key in POPUP_OVERLAY_SUBTYPE_KEYS}
    probed_counts["popup"] = 0

    def _click_interact(target, _tag=""):
        async def _action() -> None:
            await target.click(timeout=3000)

        return _action

    def _modal_interact(target, _tag=""):
        async def _action() -> None:
            button = target.locator(
                "button, [role='button'], a, input[type='button'], input[type='submit']"
            ).first
            try:
                if await button.is_visible():
                    await button.click(timeout=3000)
                    return
            except Exception:
                pass
            await target.click(timeout=3000)

        return _action

    def _tooltip_interact(target, _tag=""):
        async def _action() -> None:
            # Reveal first (hover keeps hover-shown tooltips honest), then CLICK — the
            # tooltip contract is click-shaped on EVERY platform (tap/ⓘ-icon semantics),
            # so a hover-only interact could never fire a click rule or auto-collection
            # (2026-07-13 backlog-13 alignment; the hover-shown variant stays covered by
            # the separate Hover tooltip key).
            await target.hover(timeout=3000)
            try:
                await page.wait_for_timeout(300)
            except Exception:
                pass
            await target.click(timeout=3000)

        return _action

    def _drawer_interact(target, tag=""):
        async def _action() -> None:
            expanded = await target.get_attribute("aria-expanded")
            if expanded == "false" or tag in {"button", "a"}:
                await target.click(timeout=3000)
            else:
                close = target.locator(
                    "button[aria-label*='close' i], .close, [class*='close']"
                ).first
                try:
                    if await close.is_visible():
                        await close.click(timeout=3000)
                        return
                except Exception:
                    pass
                await target.click(timeout=3000)

        return _action

    def _overlay_dismiss_interact(target, _tag=""):
        async def _action() -> None:
            close = target.locator(
                "button[aria-label*='close' i], .close, [class*='close'], [class*='dismiss']"
            ).first
            try:
                if await close.is_visible():
                    await close.click(timeout=3000)
                    return
            except Exception:
                pass
            try:
                await page.keyboard.press("Escape")
            except Exception:
                await target.click(timeout=3000)

        return _action

    def _overlay_impression_interact(target, _tag=""):
        """AEP impression capture: OPEN a fullscreen overlay inside the window, then dismiss.

        Overlay tracking rules are impressions (enters-viewport, firstEntry PER ELEMENT). An
        always-visible overlay sample consumes its own firstEntry during page-load settle —
        before any capture window exists — so dismissing it can never earn a beacon (live
        0-calls, 2026-07-13). A HIDDEN overlay's firstEntry is still unconsumed: clicking its
        open trigger inside the window makes it enter the viewport right then, which is also
        exactly the user journey the impression rule is meant to record."""

        async def _action() -> None:
            trigger = None
            try:
                candidates = page.locator("button, [role='button'], a")
                count = min(await candidates.count(), 60)
                for index in range(count):
                    btn = candidates.nth(index)
                    try:
                        if not await btn.is_visible():
                            continue
                        text = " ".join([
                            (await btn.inner_text() or ""),
                            (await btn.get_attribute("aria-label") or ""),
                        ])
                        if _matches_overlay_trigger_text(text):
                            trigger = btn
                            break
                    except Exception:
                        continue
            except Exception:
                trigger = None
            if trigger is not None:
                await trigger.click(timeout=3000)
                await page.wait_for_timeout(1500)  # overlay enters viewport; rule fires
                await _overlay_dismiss_interact(target)()
                return
            # No opener on the page — fall back to the legacy dismiss behavior.
            await _overlay_dismiss_interact(target)()

        return _action

    subtype_runners = {
        "modal_interaction": lambda: _run_selector_subtype(
            page,
            subtype_key="modal_interaction",
            selector=_SUBTYPE_SELECTORS["modal_interaction"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_modal_interact,
        ),
        "alert_popup": lambda: _run_selector_subtype(
            page,
            subtype_key="alert_popup",
            selector=_SUBTYPE_SELECTORS["alert_popup"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_modal_interact,
        ),
        "tooltip": lambda: _run_selector_subtype(
            page,
            subtype_key="tooltip",
            selector=_SUBTYPE_SELECTORS["tooltip"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_tooltip_interact,
        ),
        "side_drawer": lambda: _run_selector_subtype(
            page,
            subtype_key="side_drawer",
            selector=_SUBTYPE_SELECTORS["side_drawer"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_drawer_interact,
        ),
        "fullscreen_overlay": lambda: _run_selector_subtype(
            page,
            subtype_key="fullscreen_overlay",
            selector=_SUBTYPE_SELECTORS["fullscreen_overlay"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=(
                _overlay_impression_interact
                if str(platform or "").strip().lower() == "aep_websdk"
                else _overlay_dismiss_interact
            ),
        ),
    }

    for subtype_key in sorted(subtypes):
        runner = subtype_runners.get(subtype_key)
        if not runner:
            continue
        rows = await runner()
        scenarios.extend(rows)
        probed_counts[subtype_key] = len(rows)

    if popup_triggers_requested:
        trigger_rows = await _run_popup_trigger_subtype(
            page,
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
        )
        scenarios.extend(trigger_rows)
        probed_counts["popup"] = len(trigger_rows)

    await log_subtype_probe_crawls(
        audit_logger,
        page,
        subtype_keys=POPUP_OVERLAY_SUBTYPE_KEYS,
        active_subtypes=subtypes,
        probed_counts=probed_counts,
    )

    if scope_runner and scope_runner.is_scoped:
        for subtype_key in sorted(subtypes):
            if scope_includes_key(scope_runner, subtype_key):
                scope_runner.record_run(subtype_key)
        if popup_triggers_requested:
            scope_runner.record_run("popup")

    return scenarios
