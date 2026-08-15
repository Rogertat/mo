"""Feedback interaction probes (loading, progress, success, error, toast, confirm)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from core.audit.interaction_scope import InteractionScopeRunner
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import (
    log_subtype_probe_crawls,
    scroll_control_into_view_if_needed,
    subtype_keys_for_scope,
)

logger = logging.getLogger(__name__)

MAX_PROBES_PER_SUBTYPE = 2

# Observe-only keys where the IMPRESSION is the interaction: seeing the message IS the event a
# deployed enters-viewport rule tracks. For these, F7's pre-window scroll is self-defeating on
# AEP — it fires (and, with frequency=firstEntry, CONSUMES) the impression before the capture
# window opens (live 2026-07-12: error/success rules deployed + firing, 0 calls in-window). In
# aep mode these probes get a fresh navigation and scroll the message into view INSIDE the
# window instead.
_IMPRESSION_OBSERVE_KEYS = frozenset(
    {"loading_indicators", "progress_bars", "success_messages", "error_messages"}
)

FEEDBACK_SUBTYPE_KEYS = frozenset(
    {
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
        "toast_notifications",
        "confirmation_dialogs",
    }
)

_SUBTYPE_SELECTORS: Dict[str, str] = {
    "loading_indicators": (
        ".spinner, .loader, [aria-busy='true'], [class*='skeleton'], "
        "[class*='loading'], [role='progressbar'][aria-valuenow='0']"
    ),
    "progress_bars": "progress, [role='progressbar'], .progress-bar, [class*='progress-bar']",
    "success_messages": (
        ".alert-success, [role='status'].success, .toast-success, "
        "[class*='success-message'], [class*='alert'][class*='success']"
    ),
    "error_messages": (
        ".alert-error, .alert-danger, [role='alert'], .error-message, "
        "[class*='error-message'], [class*='alert'][class*='error']"
    ),
    "toast_notifications": (
        ".toast, .notification, [role='status'][aria-live], "
        "[class*='toast'], [class*='snackbar']"
    ),
    "confirmation_dialogs": (
        "[role='alertdialog'], .confirm-dialog, [class*='confirm-modal'], "
        "dialog[open], [class*='confirmation']"
    ),
}

_SCENARIO_IDS = {
    "loading_indicators": "loading_indicators_tracking",
    "progress_bars": "progress_bars_tracking",
    "success_messages": "success_messages_tracking",
    "error_messages": "error_messages_tracking",
    "toast_notifications": "toast_notifications_tracking",
    "confirmation_dialogs": "confirmation_dialogs_tracking",
}

InteractBuilder = Callable[[Any, str], Callable[[], Awaitable[None]]]


def _dialog_interact_builder(target, _tag=""):
    """Answer a confirmation dialog the way a user would: through one of its buttons.

    Preference order: an explicit Confirm/OK/Yes, then Cancel/No, then ANY visible button,
    and only then the dialog container itself. The any-button rung exists because click
    rules match `… button` selectors — a click on the dialog DIV can never fire them
    (live 0-calls, 2026-07-13: a dialog whose only button said "Dismiss" fell through
    both text heuristics and the probe clicked the container three runs straight)."""

    async def _action() -> None:
        confirm = target.locator(
            "button:has-text('Confirm'), button:has-text('OK'), "
            "button:has-text('Yes'), [class*='confirm']"
        ).first
        cancel = target.locator(
            "button:has-text('Cancel'), button:has-text('No'), [class*='cancel']"
        ).first
        try:
            if await confirm.is_visible():
                await confirm.click(timeout=3000)
                return
        except Exception:
            pass
        try:
            if await cancel.is_visible():
                await cancel.click(timeout=3000)
                return
        except Exception:
            pass
        try:
            any_button = target.locator("button, [role='button']").first
            if await any_button.is_visible():
                await any_button.click(timeout=3000)
                return
        except Exception:
            pass
        await target.click(timeout=3000)

    return _action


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
        scenario_id=_SCENARIO_IDS.get(subtype_key, "feedback_tracking"),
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
    impression_mode = (
        str(platform or "").strip().lower() == "aep_websdk"
        and subtype_key in _IMPRESSION_OBSERVE_KEYS
    )

    for index in range(total):
        if tested >= MAX_PROBES_PER_SUBTYPE:
            break
        if impression_mode:
            # Fresh navigation: resets the deployed rule's firstEntry state AND the scroll
            # position, so THIS probe's in-window scroll can earn the impression beacon
            # (element handles from before the reload are stale — re-locate).
            try:
                await page.goto(page.url.split("#")[0], wait_until="domcontentloaded",
                                timeout=45000)
                await asyncio.sleep(2.0)
            except Exception as nav_exc:
                logger.debug("feedback %s: pre-probe reload failed (%s); continuing",
                             subtype_key, nav_exc)
            locator = page.locator(selector)
        control = locator.nth(index)
        try:
            if not await control.is_visible():
                continue
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
            label = (await control.inner_text() or "").strip()
            aria = (await control.get_attribute("aria-label") or "").strip()
            control_label = label or aria or f"{tag} feedback"
            if impression_mode:
                # The impression IS the interaction — the scroll happens INSIDE the capture
                # window (wrapping the observe action); no pre-window scroll.
                base_interact = build_interact(control, tag)

                async def _scroll_then_observe(control=control, base=base_interact) -> None:
                    await scroll_control_into_view_if_needed(control, timeout=3000)
                    await base()

                interact = _scroll_then_observe
            else:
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
            logger.debug("Feedback probe failed for %s index %s: %s", subtype_key, index, exc)
            continue

    return scenarios


def feedback_subtype_keys_for_scope(
    scope_runner: Optional[InteractionScopeRunner],
) -> Set[str]:
    return subtype_keys_for_scope(FEEDBACK_SUBTYPE_KEYS, scope_runner)


async def run_feedback_probe(
    page,
    *,
    audit_logger=None,
    scope_runner: Optional[InteractionScopeRunner] = None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> List[Dict[str, Any]]:
    """Run feedback subtype probes gated by interaction_scope."""
    if page is None:
        return []

    subtypes = feedback_subtype_keys_for_scope(scope_runner)
    if not subtypes:
        return []

    scenarios: List[Dict[str, Any]] = []
    probed_counts: Dict[str, int] = {key: 0 for key in FEEDBACK_SUBTYPE_KEYS}

    def _observe_interact(target, _tag=""):
        async def _action() -> None:
            try:
                await page.wait_for_timeout(800)
            except Exception:
                pass

        return _action

    def _click_interact(target, _tag=""):
        async def _action() -> None:
            await target.click(timeout=3000)
            try:
                await page.wait_for_timeout(400)
            except Exception:
                pass

        return _action

    _dialog_interact = _dialog_interact_builder

    subtype_runners = {
        "loading_indicators": lambda: _run_selector_subtype(
            page,
            subtype_key="loading_indicators",
            selector=_SUBTYPE_SELECTORS["loading_indicators"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_observe_interact,
        ),
        "progress_bars": lambda: _run_selector_subtype(
            page,
            subtype_key="progress_bars",
            selector=_SUBTYPE_SELECTORS["progress_bars"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_observe_interact,
        ),
        "success_messages": lambda: _run_selector_subtype(
            page,
            subtype_key="success_messages",
            selector=_SUBTYPE_SELECTORS["success_messages"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_observe_interact,
        ),
        "error_messages": lambda: _run_selector_subtype(
            page,
            subtype_key="error_messages",
            selector=_SUBTYPE_SELECTORS["error_messages"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_observe_interact,
        ),
        "toast_notifications": lambda: _run_selector_subtype(
            page,
            subtype_key="toast_notifications",
            selector=_SUBTYPE_SELECTORS["toast_notifications"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_click_interact,
        ),
        "confirmation_dialogs": lambda: _run_selector_subtype(
            page,
            subtype_key="confirmation_dialogs",
            selector=_SUBTYPE_SELECTORS["confirmation_dialogs"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_dialog_interact,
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
        subtype_keys=FEEDBACK_SUBTYPE_KEYS,
        active_subtypes=subtypes,
        probed_counts=probed_counts,
    )
    return scenarios
