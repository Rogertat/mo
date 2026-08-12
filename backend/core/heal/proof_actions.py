"""Drive the healed interaction during post-heal proof (Launch + GTM).

Reuses Launch proof-driver scripts so every inject family — click, nav, hover,
scroll, form, search, feedback, gesture — is exercised the same way on both
platforms instead of a passive page load.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


async def drive_heal_proof_action(
    page: Any, payload: Optional[Dict[str, Any]] = None
) -> None:
    """Run the family-specific proof interaction for one heal row / event."""
    from core.heal.launch.core.proof_drivers.registry import (
        get_proof_driver_key_for_row,
        perform_proof_interaction,
    )
    from core.heal.launch.core.proof_drivers.scripts import MissingElementContextError

    context = dict(payload or {})
    driver_key = get_proof_driver_key_for_row(context)
    try:
        await perform_proof_interaction(page, driver_key, context)
    except MissingElementContextError:
        logger.debug(
            "heal proof found no control for filter=%s driver=%s",
            context.get("interaction_filter_key"),
            driver_key,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "heal proof action failed filter=%s driver=%s: %s",
            context.get("interaction_filter_key"),
            driver_key,
            exc,
        )


__all__ = ["drive_heal_proof_action"]
