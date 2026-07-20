"""Popup and overlay interaction probes (modal, alert, tooltip, drawer, fullscreen)."""

from __future__ import annotations

import logging
import re
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from core.audit.interaction_scope import InteractionScopeRunner, scope_includes_key
from core.interaction.probes.dropdown_probe import (
    DROPDOWN_SELECTOR,
    _CONTAINER_ROLES,
    _CONTAINER_TAGS,
    _NESTED_TRIGGER_JS,
)
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import (
    log_subtype_probe_crawls,
    scroll_control_into_view_if_needed,
    subtype_keys_for_scope,
)

logger = logging.getLogger(__name__)

MAX_PROBES_PER_SUBTYPE = 2
MAX_POPUP_TRIGGER_PROBES = 4

# Buttons/links whose label announces a fullscreen-overlay opener. Deliberately narrow:
# "open …" verbs guard against matching the overlay's own Close/dismiss controls.
_OVERLAY_TRIGGER_PATTERN = re.compile(
    r"(open|show|view|launch)[^.]{0,40}(overlay|full.?screen)|"
    r"(overlay|full.?screen)[^.]{0,40}(open|show|view|launch)",
    re.IGNORECASE,
)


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
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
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


async def _run_popup_trigger_subtype(
    page,
    *,
    prescriptive_mode: bool,
    platform: str,
    session,
    audit_logger,
) -> List[Dict[str, Any]]:
    """Probe menu/popup openers (nav dropdown toggles, aria-haspopup controls).

    Pages like about.html expose popups only after clicking a header toggle such as
    ``.nav-dropdown-toggle`` — there is no visible dialog on load for the modal/alert
    overlay selectors to match.
    """
    scenarios: List[Dict[str, Any]] = []
    locator = page.locator(DROPDOWN_SELECTOR)
    total = await locator.count()
    seen_labels: set[str] = set()
    tested = 0

    for index in range(total):
        if tested >= MAX_POPUP_TRIGGER_PROBES:
            break
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
            if tag in _CONTAINER_TAGS:
                continue
            role = (await control.get_attribute("role") or "").strip().lower()
            if role in _CONTAINER_ROLES:
                continue
            try:
                if await control.evaluate(_NESTED_TRIGGER_JS):
                    continue
            except Exception:
                pass

            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or f"{tag} control"
            label_key = " ".join(control_label.split()).casefold()
            if label_key and label_key in seen_labels:
                continue

            section_heading = ""
            try:
                from core.interaction.cta_engine import read_cta_context_fields

                cta_ctx = await read_cta_context_fields(control)
                section_heading = str(cta_ctx.get("section_heading") or "").strip()
            except Exception:
                section_heading = ""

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

            element = await stamp_live_selector_on_element(
                control,
                {
                    "text": control_label,
                    "control_label": control_label,
                    "aria_label": aria,
                    "section_heading": section_heading,
                    "nearest_heading": section_heading,
                    "tag": tag,
                    "interaction_kind": "popup",
                },
            )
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
                        "aria_label": aria,
                        "section_heading": section_heading,
                        "nearest_heading": section_heading,
                        "selector": selector,
                        "interaction_kind": "popup",
                    },
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    interaction_kind="popup",
                    control_label=control_label,
                    evidence_lines=[
                        f"Control: {control_label}",
                        f"Tag: {tag}",
                        f"aria-expanded: {expanded or 'n/a'}",
                        "Popup trigger: nav/menu opener",
                    ],
                    audit_logger=audit_logger,
                    log_label=control_label,
                )
            )
            if label_key:
                seen_labels.add(label_key)
            tested += 1
        except Exception as exc:
            logger.debug("Popup trigger probe failed at index %s: %s", index, exc)
            continue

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
