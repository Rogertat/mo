"""Per-run AEP heal deploy / rollback logs (compat wrapper).

Folder: ``backend/logs/main/aep_heal/<deploy|rollback>/``

Implementation lives in ``core.heal.run_logger`` so Launch / GTM / AEP share one
logger. This module keeps the historical import path and defaults ``platform``
to ``aep_websdk``.
"""
from __future__ import annotations

from typing import Any, Optional

from core.heal.run_logger import HealRunLogger, LoggingTagsClient, LOGS_ROOT

__all__ = ["AepHealRunLogger", "LoggingTagsClient", "LOGS_ROOT"]


class AepHealRunLogger(HealRunLogger):
    """AEP-specific heal run logger (writes under ``logs/main/aep_heal/``)."""

    def __init__(
        self,
        kind: str,
        *,
        property_id: str = "",
        correlation_id: str = "",
        environment: str = "",
        environment_id: str = "",
        config_id: Optional[int] = None,
        implementation_id: str = "",
        base_dir=None,
        platform: str = "aep_websdk",
        **kwargs: Any,
    ) -> None:
        # Prefer this module's LOGS_ROOT so tests can monkeypatch
        # ``core.heal.aep.run_logger.LOGS_ROOT``.
        effective_base = base_dir if base_dir is not None else LOGS_ROOT
        super().__init__(
            kind,
            platform=platform or "aep_websdk",
            property_id=property_id,
            correlation_id=correlation_id,
            environment=environment,
            environment_id=environment_id,
            config_id=config_id,
            implementation_id=implementation_id,
            base_dir=effective_base,
            **kwargs,
        )
