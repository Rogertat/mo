"""Structured heal → prove → rollback lifecycle logs (Phase 7)."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional, Sequence

logger = logging.getLogger("heal.lifecycle")


def log_heal_lifecycle(
    event: str,
    *,
    platform: str = "",
    config_id: Any = None,
    project_id: Any = None,
    implementation_id: str = "",
    scenario_ids: Optional[Sequence[str]] = None,
    verification_status: str = "",
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Emit a single structured lifecycle line for operators / log aggregation."""
    payload: Dict[str, Any] = {
        "event": str(event or "").strip(),
        "platform": str(platform or "").strip(),
        "config_id": config_id,
        "project_id": project_id,
        "implementation_id": str(implementation_id or "").strip(),
        "scenario_ids": list(scenario_ids or []),
        "verification_status": str(verification_status or "").strip(),
    }
    if extra:
        payload.update(extra)
    logger.info("HEAL_LIFECYCLE %s", payload)


__all__ = ["log_heal_lifecycle"]
