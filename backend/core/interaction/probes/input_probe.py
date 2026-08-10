"""Input interaction probes (text, checkbox, radio, date, file, OTP)."""

from __future__ import annotations

import logging
import os
import tempfile
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from core.audit.interaction_scope import (
    GAP_CODE_INTERACTION_NOT_ON_PAGE,
    InteractionScopeRunner,
    scope_includes_key,
)
from core.interaction.probes.prescriptive_probe import evaluate_probe_interaction
from core.interaction.probes.probe_common import (
    log_subtype_probe_crawls,
    scroll_control_into_view_if_needed,
    subtype_keys_for_scope,
)


WEB_WEBINTERACTION_FIELDCHANGE = "web.webinteraction.fieldChange"

logger = logging.getLogger(__name__)

MAX_PROBES_PER_SUBTYPE = 2

INPUT_SUBTYPE_KEYS = frozenset(
    {
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
    }
)

_SUBTYPE_SELECTORS: Dict[str, str] = {
    "text_input": (
        "input[type='text']:not([role='searchbox']), "
        "input:not([type]):not([role='searchbox']), textarea"
    ),
    "checkbox_selection": "input[type='checkbox'], [role='checkbox']",
    "radio_button_selection": "input[type='radio'], [role='radio']",
    "date_picker": "input[type='date'], input[type='datetime-local'], .datepicker, [class*='datepicker']",
    "file_upload": "input[type='file']",
    "otp_input": (
        "input[autocomplete='one-time-code'], input[inputmode='numeric'][maxlength='1'], "
        "input[name*='otp' i], input[id*='otp' i], input[aria-label*='otp' i]"
    ),
}

_SCENARIO_IDS = {
    "text_input": "text_input_tracking",
    "checkbox_selection": "checkbox_selection_tracking",
    "radio_button_selection": "radio_button_selection_tracking",
    "date_picker": "date_picker_tracking",
    "file_upload": "file_upload_tracking",
    "otp_input": "otp_input_tracking",
}

# Mirrors AEP heal recipe event_type values in core/heal/aep/plan.py.
_AEP_EXPECTED_EVENT_BY_SUBTYPE: Dict[str, str] = {
    "text_input": WEB_WEBINTERACTION_FIELDCHANGE,
    "checkbox_selection": WEB_WEBINTERACTION_FIELDCHANGE,
    "radio_button_selection": WEB_WEBINTERACTION_FIELDCHANGE,
    "date_picker": WEB_WEBINTERACTION_FIELDCHANGE,
    "otp_input": WEB_WEBINTERACTION_FIELDCHANGE,
    "file_upload": "web.webinteraction.fileUpload",
}

InteractBuilder = Callable[[Any], Callable[[], Awaitable[None]]]


def _subtype_label(subtype_key: str) -> str:
    return subtype_key.replace("_", " ").title()


def _build_absent_input_subtype_scenario(subtype_key: str) -> Dict[str, Any]:
    """INFO row when a scoped input subtype has no exercisable control on the page."""
    label = _subtype_label(subtype_key)
    expected_event = _AEP_EXPECTED_EVENT_BY_SUBTYPE.get(subtype_key, "")
    row: Dict[str, Any] = {
        "scenario_id": _SCENARIO_IDS.get(subtype_key, f"{subtype_key}_tracking"),
        "scenario_title": f"{label} Tracking",
        "status": "INFO",
        "interaction_filter_key": subtype_key,
        "gap_code": GAP_CODE_INTERACTION_NOT_ON_PAGE,
        "category": "Interaction Tracking Audit",
        "details": (
            f"No {label.lower()} control was found on this page to exercise, "
            "so tracking could not be verified here."
        ),
        "recommendation": (
            "Verify this page contains the interaction, or audit a page that does. "
            "This row is informational and does not affect the score."
        ),
        "evidence": [
            f"Subtype: {subtype_key}",
            "No matching visible control was found for this input interaction subtype.",
        ],
    }
    if expected_event:
        row["expected_event_name"] = expected_event
    return row


async def _probe_control(
    page,
    *,
    control,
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
        scenario_id=_SCENARIO_IDS.get(subtype_key, "input_tracking"),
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
    control_filter=None,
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
            if control_filter and not await control_filter(control):
                continue
            tag = (await control.evaluate("el => (el.tagName || '').toLowerCase()") or "").strip()
            label = (await control.get_attribute("aria-label") or "").strip()
            name = (await control.get_attribute("name") or "").strip()
            control_label = label or name or f"{tag} control"
            interact = build_interact(control)
            scenarios.append(
                await _probe_control(
                    page,
                    control=control,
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
            logger.debug("Input probe failed for %s index %s: %s", subtype_key, index, exc)
            continue

    return scenarios


def input_subtype_keys_for_scope(
    scope_runner: Optional[InteractionScopeRunner],
) -> Set[str]:
    return subtype_keys_for_scope(INPUT_SUBTYPE_KEYS, scope_runner)


async def run_input_probe(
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

    subtypes = input_subtype_keys_for_scope(scope_runner)
    if not subtypes:
        return []

    scenarios: List[Dict[str, Any]] = []
    probed_counts: Dict[str, int] = {key: 0 for key in INPUT_SUBTYPE_KEYS}

    def _text_interact(target):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            await target.click(timeout=3000)
            await target.fill("test", timeout=3000)
            await target.press("Tab", timeout=3000)

        return _action

    def _checkbox_interact(target):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            await target.click(timeout=3000)

        return _action

    def _radio_interact(target):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            checked = await target.is_checked()
            if not checked:
                await target.click(timeout=3000)

        return _action

    def _date_interact(target):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            input_type = (await target.get_attribute("type") or "").strip().lower()
            if input_type in {"date", "datetime-local"}:
                await target.fill("2026-01-01", timeout=3000)
            else:
                await target.click(timeout=3000)

        return _action

    def _file_interact(target):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as handle:
                handle.write("audit-probe")
                temp_path = handle.name
            try:
                await target.set_input_files(temp_path, timeout=3000)
            finally:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass

        return _action

    def _otp_interact(target):
        async def _action() -> None:
            await scroll_control_into_view_if_needed(target, timeout=3000)
            await target.click(timeout=3000)
            await target.fill("1", timeout=3000)

        return _action

    subtype_runners = {
        "text_input": lambda: _run_selector_subtype(
            page,
            subtype_key="text_input",
            selector=_SUBTYPE_SELECTORS["text_input"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_text_interact,
        ),
        "checkbox_selection": lambda: _run_selector_subtype(
            page,
            subtype_key="checkbox_selection",
            selector=_SUBTYPE_SELECTORS["checkbox_selection"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_checkbox_interact,
        ),
        "radio_button_selection": lambda: _run_selector_subtype(
            page,
            subtype_key="radio_button_selection",
            selector=_SUBTYPE_SELECTORS["radio_button_selection"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_radio_interact,
        ),
        "date_picker": lambda: _run_selector_subtype(
            page,
            subtype_key="date_picker",
            selector=_SUBTYPE_SELECTORS["date_picker"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_date_interact,
        ),
        "file_upload": lambda: _run_selector_subtype(
            page,
            subtype_key="file_upload",
            selector=_SUBTYPE_SELECTORS["file_upload"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_file_interact,
        ),
        "otp_input": lambda: _run_selector_subtype(
            page,
            subtype_key="otp_input",
            selector=_SUBTYPE_SELECTORS["otp_input"],
            prescriptive_mode=prescriptive_mode,
            platform=platform,
            session=session,
            audit_logger=audit_logger,
            build_interact=_otp_interact,
        ),
    }

    for subtype_key in sorted(subtypes):
        runner = subtype_runners.get(subtype_key)
        if not runner:
            continue
        rows = await runner()
        scenarios.extend(rows)
        probed_counts[subtype_key] = len(rows)

    for subtype_key in sorted(subtypes):
        if probed_counts.get(subtype_key, 0) > 0:
            continue
        scenarios.append(_build_absent_input_subtype_scenario(subtype_key))

    await log_subtype_probe_crawls(
        audit_logger,
        page,
        subtype_keys=INPUT_SUBTYPE_KEYS,
        active_subtypes=subtypes,
        probed_counts=probed_counts,
    )

    if scope_runner and scope_runner.is_scoped:
        for subtype_key in sorted(subtypes):
            if scope_includes_key(scope_runner, subtype_key):
                scope_runner.record_run(subtype_key)

    return scenarios
