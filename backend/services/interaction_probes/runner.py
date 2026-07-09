"""Orchestrate P3 interaction probes with interaction_scope gating."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, Set

from services.audit_interaction_scope import (
    GATE_AUTH_PROBE,
    GATE_CLICK_TO_TOP_PROBE,
    GATE_DROPDOWN_PROBE,
    GATE_FEEDBACK_PROBE,
    GATE_GESTURE_PROBE,
    GATE_HERO_MEDIA_PROBE,
    GATE_HOVER_PROBE,
    GATE_IMAGE_CLICK_PROBE,
    GATE_INPUT_PROBE,
    GATE_LOCATION_PROBE,
    GATE_NAVIGATION_PROBE,
    GATE_POPUP_OVERLAY_PROBE,
    GATE_SELECTION_PROBE,
    InteractionScopeRunner,
    gate_enabled,
)
from services.interaction_probes.click_to_top_probe import run_click_to_top_probe
from services.interaction_probes.dropdown_probe import run_dropdown_probe
from services.interaction_probes.hover_probe import run_hover_probe
from services.interaction_probes.image_click_probe import run_image_click_probe
from services.interaction_probes.input_probe import run_input_probe
from services.interaction_probes.location_probe import run_location_probe
from services.interaction_probes.navigation_probe import run_navigation_probe
from services.interaction_probes.phone_whatsapp_probe import run_phone_whatsapp_probes
from services.interaction_discovery.discovery_engine import DEFAULT_DISCOVERY_MODE
from services.interaction_probes.auth_probe import run_auth_probe
from services.interaction_probes.feedback_probe import run_feedback_probe
from services.interaction_probes.gesture_probe import run_gesture_probe
from services.interaction_probes.hero_media_probe import run_hero_media_probe
from services.interaction_probes.popup_overlay_probe import run_popup_overlay_probe
from services.interaction_probes.selection_probe import run_selection_probe
from services.interaction_probes.probe_common import (
    build_probe_failure_scenario,
    log_probe_failure,
)

logger = logging.getLogger(__name__)

_PROBE_KWARGS = (
    "prescriptive_mode",
    "platform",
    "session",
)


def _scoped_keys(runner: Optional[InteractionScopeRunner]) -> Optional[Set[str]]:
    if not runner or not runner.is_scoped:
        return None
    return set(runner.interaction_scope or [])


def _should_run_phone_probe(runner: Optional[InteractionScopeRunner]) -> bool:
    scope = _scoped_keys(runner)
    if scope is None:
        return True
    return "click_phone" in scope


def _should_run_whatsapp_probe(runner: Optional[InteractionScopeRunner]) -> bool:
    scope = _scoped_keys(runner)
    if scope is None:
        return True
    return "click_whatsapp" in scope


def _probe_context(
    *,
    prescriptive_mode: bool,
    platform: str,
    session=None,
) -> Dict[str, Any]:
    return {
        "prescriptive_mode": prescriptive_mode,
        "platform": platform,
        "session": session,
    }


def _filtered_probe_kwargs(probe_ctx: Dict[str, Any]) -> Dict[str, Any]:
    return {k: probe_ctx[k] for k in _PROBE_KWARGS if k in probe_ctx}


async def run_interaction_probes(
    page,
    *,
    audit_logger=None,
    scope_runner: Optional[InteractionScopeRunner] = None,
    project_config: Optional[Dict[str, Any]] = None,
    audit_type: Optional[str] = None,
    discovery_mode: str = DEFAULT_DISCOVERY_MODE,
    session=None,
    interaction_inventory: Optional[List[Dict[str, Any]]] = None,
    include_hover: bool = False,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    scenarios: List[Dict[str, Any]] = []
    inventory = list(interaction_inventory or [])

    from services.interaction_discovery.platform_utils import prescriptive_probe_context

    prescriptive_mode, platform = prescriptive_probe_context(discovery_mode, audit_type or "launch")
    probe_ctx = _probe_context(
        prescriptive_mode=prescriptive_mode,
        platform=platform,
        session=session,
    )
    probe_kwargs = _filtered_probe_kwargs(probe_ctx)

    run_phone = _should_run_phone_probe(scope_runner)
    run_whatsapp = _should_run_whatsapp_probe(scope_runner)
    run_hover = include_hover and gate_enabled(scope_runner, GATE_HOVER_PROBE, audit_logger)

    if audit_logger:
        from services.interaction_crawl_logging import log_interaction_crawl

        log_interaction_crawl(
            audit_logger,
            event="probe_batch_plan",
            inventory_available=bool(inventory),
            inventory_count=len(inventory),
            run_phone=run_phone,
            run_whatsapp=run_whatsapp,
            run_hover=run_hover,
            run_dropdown=gate_enabled(scope_runner, GATE_DROPDOWN_PROBE, audit_logger),
            run_location=gate_enabled(scope_runner, GATE_LOCATION_PROBE, audit_logger),
            run_click_to_top=gate_enabled(
                scope_runner, GATE_CLICK_TO_TOP_PROBE, audit_logger
            ),
            run_image_click=gate_enabled(
                scope_runner, GATE_IMAGE_CLICK_PROBE, audit_logger
            ),
            run_navigation=gate_enabled(
                scope_runner, GATE_NAVIGATION_PROBE, audit_logger
            ),
            run_input=gate_enabled(scope_runner, GATE_INPUT_PROBE, audit_logger),
            run_selection=gate_enabled(scope_runner, GATE_SELECTION_PROBE, audit_logger),
            run_popup_overlay=gate_enabled(
                scope_runner, GATE_POPUP_OVERLAY_PROBE, audit_logger
            ),
            run_hero_media=gate_enabled(
                scope_runner, GATE_HERO_MEDIA_PROBE, audit_logger
            ),
            run_feedback=gate_enabled(scope_runner, GATE_FEEDBACK_PROBE, audit_logger),
            run_auth=gate_enabled(scope_runner, GATE_AUTH_PROBE, audit_logger),
            run_gesture=gate_enabled(scope_runner, GATE_GESTURE_PROBE, audit_logger),
        )

    # Hover runs in the dedicated early pipeline stage (before CTA clicks).
    if run_hover:
        try:
            scenarios.extend(
                await run_hover_probe(
                    page,
                    audit_logger=audit_logger,
                    audit_type=audit_type,
                    interaction_inventory=inventory,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="hover",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "hover_interaction_tracking",
                    "Hover Interaction Tracking",
                    diagnostics,
                    interaction_kind="hover",
                )
            )

    async def _phone_whatsapp_task() -> List[Dict[str, Any]]:
        if not run_phone and not run_whatsapp:
            return []
        if scope_runner and scope_runner.is_scoped:
            if run_phone:
                scope_runner.record_run("click_phone")
            if run_whatsapp:
                scope_runner.record_run("click_whatsapp")
        return await run_phone_whatsapp_probes(
            page,
            audit_logger=audit_logger,
            project_config=project_config,
            run_phone=run_phone,
            run_whatsapp=run_whatsapp,
            interaction_inventory=inventory,
            **probe_kwargs,
        )

    async def _dropdown_task() -> List[Dict[str, Any]]:
        return await run_dropdown_probe(page, audit_logger=audit_logger, **probe_kwargs)

    run_dropdown = gate_enabled(scope_runner, GATE_DROPDOWN_PROBE, audit_logger)

    # Phone/WhatsApp and dropdown are independent read/query paths — run concurrently.
    parallel_tasks = []
    if run_phone or run_whatsapp:
        parallel_tasks.append(_phone_whatsapp_task())
    if run_dropdown:
        parallel_tasks.append(_dropdown_task())

    if parallel_tasks:
        try:
            parallel_results = await asyncio.gather(*parallel_tasks, return_exceptions=True)
            for result in parallel_results:
                if isinstance(result, Exception):
                    diagnostics = log_probe_failure(
                        audit_logger=audit_logger,
                        stage="parallel_probe",
                        reason="",
                        exc=result,
                    )
                    scenarios.append(
                        build_probe_failure_scenario(
                            "interaction_probe_parallel",
                            "Interaction Probe Batch",
                            diagnostics,
                        )
                    )
                    continue
                if result:
                    scenarios.extend(result)
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="parallel_probe",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "interaction_probe_parallel",
                    "Interaction Probe Batch",
                    diagnostics,
                )
            )

    if gate_enabled(scope_runner, GATE_LOCATION_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_location_probe(
                    page,
                    audit_logger=audit_logger,
                    project_config=project_config,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="location",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "location_interaction_tracking",
                    "Location Interaction Tracking",
                    diagnostics,
                    interaction_kind="location",
                )
            )

    if gate_enabled(scope_runner, GATE_IMAGE_CLICK_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_image_click_probe(
                    page,
                    audit_logger=audit_logger,
                    interaction_inventory=inventory,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            logger.warning("Image click probe failed: %s", exc)
            if audit_logger:
                audit_logger.warning(f"Image click probe failed: {exc}")

    if gate_enabled(scope_runner, GATE_CLICK_TO_TOP_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_click_to_top_probe(
                    page,
                    audit_logger=audit_logger,
                    project_config=project_config,
                    interaction_inventory=inventory,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            logger.warning("Click-to-top probe failed: %s", exc)
            if audit_logger:
                audit_logger.warning(f"Click-to-top probe failed: {exc}")

    if gate_enabled(scope_runner, GATE_NAVIGATION_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_navigation_probe(
                    page,
                    audit_logger=audit_logger,
                    scope_runner=scope_runner,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="navigation",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "navigation_probe_batch",
                    "Navigation Interaction Tracking",
                    diagnostics,
                )
            )

    if gate_enabled(scope_runner, GATE_INPUT_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_input_probe(
                    page,
                    audit_logger=audit_logger,
                    scope_runner=scope_runner,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="input",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "input_probe_batch",
                    "Input Interaction Tracking",
                    diagnostics,
                )
            )

    if gate_enabled(scope_runner, GATE_SELECTION_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_selection_probe(
                    page,
                    audit_logger=audit_logger,
                    scope_runner=scope_runner,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="selection",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "selection_probe_batch",
                    "Selection Interaction Tracking",
                    diagnostics,
                )
            )

    if gate_enabled(scope_runner, GATE_POPUP_OVERLAY_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_popup_overlay_probe(
                    page,
                    audit_logger=audit_logger,
                    scope_runner=scope_runner,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="popup_overlay",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "popup_overlay_probe_batch",
                    "Popup Overlay Interaction Tracking",
                    diagnostics,
                )
            )

    if gate_enabled(scope_runner, GATE_HERO_MEDIA_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_hero_media_probe(
                    page,
                    audit_logger=audit_logger,
                    scope_runner=scope_runner,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="hero_media",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "hero_media_probe_batch",
                    "Media Interaction Tracking",
                    diagnostics,
                )
            )

    if gate_enabled(scope_runner, GATE_FEEDBACK_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_feedback_probe(
                    page,
                    audit_logger=audit_logger,
                    scope_runner=scope_runner,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="feedback",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "feedback_probe_batch",
                    "Feedback Interaction Tracking",
                    diagnostics,
                )
            )

    if gate_enabled(scope_runner, GATE_AUTH_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_auth_probe(
                    page,
                    audit_logger=audit_logger,
                    scope_runner=scope_runner,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="auth",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "auth_probe_batch",
                    "Authentication Interaction Tracking",
                    diagnostics,
                )
            )

    if gate_enabled(scope_runner, GATE_GESTURE_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_gesture_probe(
                    page,
                    audit_logger=audit_logger,
                    scope_runner=scope_runner,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            diagnostics = log_probe_failure(
                audit_logger=audit_logger,
                stage="gesture",
                reason="",
                exc=exc,
            )
            scenarios.append(
                build_probe_failure_scenario(
                    "gesture_probe_batch",
                    "Gesture Interaction Tracking",
                    diagnostics,
                )
            )

    return scenarios
