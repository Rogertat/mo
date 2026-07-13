"""Progress percentage for a deploy/heal implementation run (DB-free, unit-testable).

The stored ``current_step`` counts a RUNNING step as already finished (it is set to
``step_index + 1`` on every transition), so ``current_step / total_steps`` reads 100%
the moment the LAST step starts — minutes before the work is done. Progress must come
from the step states themselves: completed steps earn full credit, the running step
half credit, and the bar is capped below 100 until the run status is ``completed``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def implementation_progress_percent(
    steps: Optional[List[Dict[str, Any]]],
    *,
    status: str = "",
    current_step: int = 0,
    total_steps: int = 0,
) -> float:
    """Percent complete for the progress bar, derived from per-step statuses.

    Falls back to the legacy ``current_step / total_steps`` math when the run has no
    step list (very old records). Never returns 100 unless ``status`` is completed.
    """
    step_statuses = [
        str((step or {}).get("status") or "").strip().lower()
        for step in (steps or [])
        if step
    ]

    if step_statuses:
        completed = sum(1 for s in step_statuses if s == "completed")
        running_credit = 0.5 * sum(1 for s in step_statuses if s == "running")
        progress = (completed + running_credit) / len(step_statuses) * 100
    else:
        progress = (current_step / total_steps * 100) if total_steps > 0 else 0

    if str(status or "").strip().lower() != "completed":
        progress = min(progress, 99.0)
    return progress
