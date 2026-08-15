"""Structured heal → prove → rollback lifecycle logs + in-process counters (Phase 7)."""

from __future__ import annotations

import logging
import threading
from collections import Counter
from typing import Any, Dict, Optional, Sequence

logger = logging.getLogger("heal.lifecycle")

_LOCK = threading.Lock()
_COUNTERS: Counter = Counter()

# Map lifecycle events / verification statuses → counter names (7.2).
_EVENT_COUNTERS = {
    "heal_deploy_complete": "heal_deploy_complete",
    "proof_scheduled": "proof_scheduled",
    "proof_not_scheduled": "proof_not_scheduled",
    "rollback_started": "rollback_started",
    "rollback_succeeded": "rollback_success",
    "rollback_skipped": "rollback_skip",
    "rollback_failed": "rollback_error",
}

_PROOF_STATUS_COUNTERS = {
    "verified": "proof_pass",
    "proof_failed": "proof_fail",
    "proof_inconclusive": "proof_inconclusive",
    "unverifiable": "proof_inconclusive",
    "rolled_back": "rollback_success",
}


def reset_heal_lifecycle_counters() -> None:
    """Clear in-process counters (tests)."""
    with _LOCK:
        _COUNTERS.clear()


def get_heal_lifecycle_counters() -> Dict[str, int]:
    """Snapshot of in-process counters (Prometheus-ready names without a client)."""
    with _LOCK:
        return dict(_COUNTERS)


def _bump(name: str, n: int = 1) -> None:
    if not name:
        return
    with _LOCK:
        _COUNTERS[name] += n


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
    """Emit a single structured lifecycle line and bump matching counters."""
    event_key = str(event or "").strip()
    status_key = str(verification_status or "").strip().lower()
    payload: Dict[str, Any] = {
        "event": event_key,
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

    counter = _EVENT_COUNTERS.get(event_key)
    if counter:
        _bump(counter)
    if event_key == "proof_finished":
        proof_counter = _PROOF_STATUS_COUNTERS.get(status_key)
        if proof_counter:
            _bump(proof_counter)


__all__ = [
    "log_heal_lifecycle",
    "get_heal_lifecycle_counters",
    "reset_heal_lifecycle_counters",
]
