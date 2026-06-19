"""Orchestrate P3 interaction probes with interaction_scope gating."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from services.audit_interaction_scope import (
    GATE_CLICK_TO_TOP_PROBE,
    GATE_CTA_TRACKING,
    GATE_DROPDOWN_PROBE,
    GATE_LOCATION_PROBE,
    InteractionScopeRunner,
    gate_enabled,
)
from services.interaction_probes.click_to_top_probe import run_click_to_top_probe
from services.interaction_probes.dropdown_probe import run_dropdown_probe
from services.interaction_probes.location_probe import run_location_probe
from services.interaction_probes.phone_whatsapp_probe import run_phone_whatsapp_probes

logger = logging.getLogger(__name__)


def _should_run_link_probes(runner: Optional[InteractionScopeRunner]) -> bool:
    if not runner or not runner.is_scoped:
        return True
    scope = set(runner.interaction_scope or [])
    if scope.intersection({"click_phone", "click_whatsapp"}):
        return True
    return runner.should_run(GATE_CTA_TRACKING)


async def run_interaction_probes(
    page,
    *,
    audit_logger=None,
    scope_runner: Optional[InteractionScopeRunner] = None,
    project_config: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    if page is None:
        return []

    scenarios: List[Dict[str, Any]] = []

    if _should_run_link_probes(scope_runner):
        if scope_runner and scope_runner.is_scoped:
            scope_runner.record_run(GATE_CTA_TRACKING)
        try:
            scenarios.extend(
                await run_phone_whatsapp_probes(
                    page,
                    audit_logger=audit_logger,
                    project_config=project_config,
                )
            )
        except Exception as exc:
            logger.warning("Phone/WhatsApp probes failed: %s", exc)
            if audit_logger:
                audit_logger.warning(f"Phone/WhatsApp probes failed: {exc}")

    if gate_enabled(scope_runner, GATE_DROPDOWN_PROBE, audit_logger):
        try:
            scenarios.extend(await run_dropdown_probe(page, audit_logger=audit_logger))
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
                )
            )
        except Exception as exc:
            logger.warning("Click-to-top probe failed: %s", exc)
            if audit_logger:
                audit_logger.warning(f"Click-to-top probe failed: {exc}")

    return scenarios
