"""Orchestrate P3 interaction probes with interaction_scope gating."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

from services.audit_interaction_scope import (
    GATE_CLICK_TO_TOP_PROBE,
    GATE_DROPDOWN_PROBE,
    GATE_HOVER_PROBE,
    GATE_LOCATION_PROBE,
    InteractionScopeRunner,
    gate_enabled,
)
from services.interaction_probes.click_to_top_probe import run_click_to_top_probe
from services.interaction_probes.dropdown_probe import run_dropdown_probe
from services.interaction_probes.hover_probe import run_hover_probe
from services.interaction_probes.location_probe import run_location_probe
from services.interaction_probes.phone_whatsapp_probe import run_phone_whatsapp_probes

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
    discovery_mode: str = "off",
    session=None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    scenarios: List[Dict[str, Any]] = []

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
    if run_phone or run_whatsapp:
        if scope_runner and scope_runner.is_scoped:
            if run_phone:
                scope_runner.record_run("click_phone")
            if run_whatsapp:
                scope_runner.record_run("click_whatsapp")
        try:
            scenarios.extend(
                await run_phone_whatsapp_probes(
                    page,
                    audit_logger=audit_logger,
                    project_config=project_config,
                    run_phone=run_phone,
                    run_whatsapp=run_whatsapp,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            logger.warning("Phone/WhatsApp probes failed: %s", exc)
            if audit_logger:
                audit_logger.warning(f"Phone/WhatsApp probes failed: {exc}")

    if gate_enabled(scope_runner, GATE_DROPDOWN_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_dropdown_probe(page, audit_logger=audit_logger, **probe_kwargs)
            )
        except Exception as exc:
            logger.warning("Dropdown probe failed: %s", exc)
            if audit_logger:
                audit_logger.warning(f"Dropdown probe failed: {exc}")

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
            logger.warning("Location probe failed: %s", exc)
            if audit_logger:
                audit_logger.warning(f"Location probe failed: {exc}")

    if gate_enabled(scope_runner, GATE_CLICK_TO_TOP_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_click_to_top_probe(
                    page,
                    audit_logger=audit_logger,
                    project_config=project_config,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            logger.warning("Click-to-top probe failed: %s", exc)
            if audit_logger:
                audit_logger.warning(f"Click-to-top probe failed: {exc}")

    if gate_enabled(scope_runner, GATE_HOVER_PROBE, audit_logger):
        try:
            scenarios.extend(
                await run_hover_probe(
                    page,
                    audit_logger=audit_logger,
                    audit_type=audit_type,
                    **probe_kwargs,
                )
            )
        except Exception as exc:
            logger.warning("Hover probe failed: %s", exc)
            if audit_logger:
                audit_logger.warning(f"Hover probe failed: {exc}")

    return scenarios
