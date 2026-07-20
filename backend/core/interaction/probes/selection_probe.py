"""Extended selection interaction probes (tabs, filters, sort, multi-select, category)."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from core.audit.interaction_scope import InteractionScopeRunner, scope_includes_key
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import (
    log_subtype_probe_crawls,
    scroll_control_into_view_if_needed,
    subtype_keys_for_scope,
)

logger = logging.getLogger(__name__)

MAX_PROBES_PER_SUBTYPE = 12
MAX_TAB_PROBES = 12

SELECTION_SUBTYPE_KEYS = frozenset(
    {
        "multi_select_dropdown",
        "tabs",
        "filters",
        "sort_selection",
    }
)

_SUBTYPE_SELECTORS: Dict[str, str] = {
    "multi_select_dropdown": (
        "[aria-multiselectable='true'], select[multiple], "
        "[class*='multiselect'], [class*='multi-select']"
    ),
    "tabs": "[role='tab'], .tab, [class*='tab-item'], [data-tab]",
    "filters": (
        "[data-filter], [data-filter-group] [role='tab'], [data-filter-group] button, "
        "[data-filter-target] [role='tab'], [data-filter-target] button, "
        "[data-category][role='tab'], button[data-category], a[data-category], "
        "[class*='category' i][role='tab'], "
        "[class*='filter' i][role='tab'], [class*='filter' i] button, "
        "button[aria-label*='filter' i], [aria-pressed], .filter, [class*='facet' i], "
        "button[class*='filter' i], input[type='checkbox'][name*='filter' i]"
    ),
    "sort_selection": (
        "select[aria-label*='sort' i], [class*='sort'] select, "
        "a[href*='sort'], button[aria-label*='sort' i]"
    ),
    "category_selection": (
        "[class*='category'] a, [class*='category'] button, "
        ".category-pill, [data-category], [role='listbox'] [role='option']"
    ),
}

_SCENARIO_IDS = {
    "multi_select_dropdown": "multi_select_dropdown_tracking",
    "tabs": "tabs_tracking",
    "filters": "filters_tracking",
    "sort_selection": "sort_selection_tracking",
    "category_selection": "filters_tracking",
}

InteractBuilder = Callable[[Any], Callable[[], Awaitable[None]]]


async def _is_filter_like_control(control) -> bool:
    """True when an element looks like a real filter/category control, not content cards."""
    try:
        return bool(
            await control.evaluate(
                """(el) => {
                  if (!el || el.nodeType !== 1) return false;
                  const role = (el.getAttribute('role') || '').toLowerCase();
                  const ariaPressed = (el.getAttribute('aria-pressed') || '').toLowerCase();
                  const cls = (el.className || '').toString().toLowerCase();
                  const hasDataFilter = el.hasAttribute('data-filter');
                  const hasCategoryAttr = el.hasAttribute('data-category');
                  const inFilterGroup = !!el.closest('[data-filter-group], [data-filter-target]');
                  const filterishClass = /(\\bfilter\\b|filter-|facet|category-pill|filter-chip)/i.test(cls);
                  const isSelectorControl = ['button', 'a', 'input', 'select'].includes((el.tagName || '').toLowerCase());
                  if (hasDataFilter || inFilterGroup) return true;
                  if (role === 'tab' || ariaPressed === 'true' || ariaPressed === 'false') return true;
                  if (hasCategoryAttr && isSelectorControl) return true;
                  return filterishClass && isSelectorControl;
                }"""
            )
        )
    except Exception:
        return False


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
    element: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    evidence = [f"Control: {label}", f"Subtype: {subtype_key}", f"Selector: {selector}"]
    if extra_evidence:
        evidence.extend(extra_evidence)

    element_payload = dict(element or {})
    element_payload.setdefault("text", label)
    element_payload.setdefault("control_label", label)

    return await evaluate_probe_interaction(
        page,
        interact,
        scenario_id=_SCENARIO_IDS.get(subtype_key, "selection_tracking"),
        scenario_title=f"{subtype_key.replace('_', ' ').title()} Tracking",
        interaction_filter_key=subtype_key,
        element=element_payload,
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
    max_probes: int = MAX_PROBES_PER_SUBTYPE,
) -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(selector)
    total = await locator.count()
    tested = 0

    for index in range(total):
        if tested >= max_probes:
            break
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            if subtype_key in {"filters", "category_selection"} and not await _is_filter_like_control(control):
                continue
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or f"{tag} control"
            # F7: bring the control into view BEFORE the capture window opens, so a
            # site scroll beacon fired by this scroll can't contaminate the evidence
            await scroll_control_into_view_if_needed(control, timeout=3000)
            interact = build_interact(control, tag)
            scenarios.append(
                await _probe_control(
                    page,
                    subtype_key=subtype_key,
                    label=control_label,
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
            logger.debug("Selection probe failed for %s index %s: %s", subtype_key, index, exc)
            continue

    return scenarios


_SWITCH_AWAY_FROM_SELECTED_TAB_JS = """
(el) => {
  const list = el.closest('[role="tablist"]');
  if (!list) return false;
  const tabs = list.querySelectorAll('[role="tab"]');
  for (let i = 0; i < tabs.length; i++) {
    const tab = tabs[i];
    if (tab !== el && tab.getAttribute('aria-selected') !== 'true') {
      tab.click();
      return true;
    }
  }
  return false;
}
"""


async def _run_tabs_subtype(
    page,
    *,
    selector: str,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    """Probe tab controls — up to MAX_TAB_PROBES, unselected tabs first.

    The old path capped at 2 tabs and walked DOM order, so a 4-tab widget on
    contact.html never reached Loans / Digital Banking. It also probed the
    already-active tab with a deliberate no-op click, producing a false FAIL.
    """
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(selector)
    total = await locator.count()
    candidates: List[Dict[str, Any]] = []
    seen_labels: set[str] = set()

    for index in range(total):
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or f"{tag} control"
            label_key = " ".join(control_label.split()).casefold()
            if label_key and label_key in seen_labels:
                continue

            aria_selected = (await control.get_attribute("aria-selected") or "").strip().lower()

            selector_str = ""
            try:
                handle = await control.element_handle()
                if handle:
                    from core.interaction.element_selector import build_element_selector

                    sel_info = await build_element_selector(handle)
                    selector_str = str(sel_info.get("selector") or "").strip()
            except Exception:
                selector_str = ""

            section_heading = ""
            try:
                from core.interaction.cta_engine import read_cta_context_fields

                cta_ctx = await read_cta_context_fields(control)
                section_heading = str(cta_ctx.get("section_heading") or "").strip()
            except Exception:
                section_heading = ""
            if not section_heading:
                try:
                    section_heading = str(
                        await control.evaluate(
                            """(el) => {
                              const list = el.closest('[role="tablist"]');
                              if (!list) return '';
                              const labelled = (list.getAttribute('aria-label') || '').trim();
                              if (labelled) return labelled;
                              const refId = list.getAttribute('aria-labelledby');
                              if (refId) {
                                const ref = document.getElementById(refId);
                                if (ref) return (ref.innerText || ref.textContent || '').trim();
                              }
                              const card = list.closest('section, article, [class*="card" i], .panel, .widget');
                              if (card) {
                                const h = card.querySelector('h1,h2,h3,h4,h5,h6');
                                if (h) return (h.innerText || h.textContent || '').trim();
                              }
                              return '';
                            }"""
                        )
                        or ""
                    ).strip()
                except Exception:
                    section_heading = ""

            candidates.append(
                {
                    "control": control,
                    "tag": tag,
                    "control_label": control_label,
                    "label_key": label_key,
                    "aria_selected": aria_selected,
                    "selector": selector_str,
                    "section_heading": section_heading,
                }
            )
            if label_key:
                seen_labels.add(label_key)
        except Exception as exc:
            logger.debug("Tab candidate scan failed at index %s: %s", index, exc)
            continue

    # Exercise unselected tabs first — clicking the already-active tab is a no-op.
    candidates.sort(key=lambda row: (row["aria_selected"] == "true", row["control_label"].casefold()))

    for cand in candidates[:MAX_TAB_PROBES]:
        control = cand["control"]
        try:
            await scroll_control_into_view_if_needed(control, timeout=3000)

            async def _interact(target=control, selected=cand["aria_selected"]) -> None:
                if selected == "true":
                    try:
                        await target.evaluate(_SWITCH_AWAY_FROM_SELECTED_TAB_JS)
                        await page.wait_for_timeout(150)
                    except Exception:
                        pass
                await target.click(timeout=3000)

            element = {
                "text": cand["control_label"],
                "control_label": cand["control_label"],
                "section_heading": cand["section_heading"],
                "nearest_heading": cand["section_heading"],
                "selector": cand["selector"],
                "interaction_kind": "tabs",
            }
            scenarios.append(
                await _probe_control(
                    page,
                    subtype_key="tabs",
                    label=cand["control_label"],
                    selector=selector,
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    audit_logger=audit_logger,
                    interact=_interact,
                    extra_evidence=[f"Tag: {cand['tag']}", f"aria-selected: {cand['aria_selected'] or 'n/a'}"],
                    element=element,
                )
            )
        except Exception as exc:
            logger.debug("Tab probe failed for %r: %s", cand["control_label"][:80], exc)
            continue

    return scenarios


def selection_subtype_keys_for_scope(
    scope_runner: Optional[InteractionScopeRunner],
) -> Set[str]:
    subtypes = subtype_keys_for_scope(SELECTION_SUBTYPE_KEYS, scope_runner)
    # Backward compatibility: historical scopes may still send category_selection.
    if scope_runner and scope_runner.is_scoped:
        scoped = set(scope_runner.interaction_scope or [])
        if "category_selection" in scoped:
            subtypes.add("filters")
    return subtypes


async def run_selection_probe(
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

    subtypes = selection_subtype_keys_for_scope(scope_runner)
    if not subtypes:
        return []

    scenarios: List[Dict[str, Any]] = []
    probed_counts: Dict[str, int] = {key: 0 for key in SELECTION_SUBTYPE_KEYS}

    def _click_interact(target, _tag=""):
        async def _action() -> None:
            await target.click(timeout=3000)

        return _action

    def _multi_select_interact(target, tag=""):
        async def _action() -> None:
            if tag == "select":
                options = target.locator("option")
                if await options.count() > 1:
                    await target.select_option(index=1, timeout=3000)
                else:
                    await target.click(timeout=3000)
            else:
                await target.click(timeout=3000)

        return _action

    def _sort_interact(target, tag=""):
        async def _action() -> None:
            if tag == "select":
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

        return _action

    subtype_runners = {
        "multi_select_dropdown": lambda: _run_selector_subtype(
            page,
            subtype_key="multi_select_dropdown",
            selector=_SUBTYPE_SELECTORS["multi_select_dropdown"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_multi_select_interact,
        ),
        "tabs": lambda: _run_tabs_subtype(
            page,
            selector=_SUBTYPE_SELECTORS["tabs"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
        ),
        "filters": lambda: _run_selector_subtype(
            page,
            subtype_key="filters",
            selector=_SUBTYPE_SELECTORS["filters"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_click_interact,
        ),
        "sort_selection": lambda: _run_selector_subtype(
            page,
            subtype_key="sort_selection",
            selector=_SUBTYPE_SELECTORS["sort_selection"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_sort_interact,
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
        subtype_keys=SELECTION_SUBTYPE_KEYS,
        active_subtypes=subtypes,
        probed_counts=probed_counts,
    )

    if scope_runner and scope_runner.is_scoped:
        for subtype_key in sorted(subtypes):
            if scope_includes_key(scope_runner, subtype_key):
                scope_runner.record_run(subtype_key)

    return scenarios
