"""Deep Scan durable state machine (Phase 4 / E4-S2).

Idempotent transitions. In-memory by default; optional Redis when durable
orchestration Redis URL is available and ``AUDIT_DEEP_STATE_REDIS=1``.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Tuple

logger = logging.getLogger(__name__)

CREATED = "CREATED"
DISCOVERING = "DISCOVERING"
QUEUING_PAGES = "QUEUING_PAGES"
SCANNING_PAGES = "SCANNING_PAGES"
AGGREGATING = "AGGREGATING"
VERIFYING = "VERIFYING"
COMPLETED = "COMPLETED"
PARTIAL = "PARTIAL"
FAILED = "FAILED"
CANCELLED = "CANCELLED"

TERMINAL: FrozenSet[str] = frozenset({COMPLETED, PARTIAL, FAILED, CANCELLED})

ALLOWED_TRANSITIONS: Dict[str, FrozenSet[str]] = {
    CREATED: frozenset({DISCOVERING, CANCELLED, FAILED}),
    DISCOVERING: frozenset({QUEUING_PAGES, CANCELLED, FAILED}),
    QUEUING_PAGES: frozenset({SCANNING_PAGES, CANCELLED, FAILED}),
    SCANNING_PAGES: frozenset({AGGREGATING, CANCELLED, FAILED, PARTIAL}),
    AGGREGATING: frozenset({VERIFYING, CANCELLED, FAILED, PARTIAL}),
    VERIFYING: frozenset({COMPLETED, PARTIAL, FAILED, CANCELLED}),
    COMPLETED: frozenset(),
    PARTIAL: frozenset(),
    FAILED: frozenset(),
    CANCELLED: frozenset(),
}


@dataclass
class StateSnapshot:
    session_id: str
    state: str
    fencing_token: int = 0
    updated_at: float = field(default_factory=time.time)
    history: List[Tuple[str, str, float]] = field(default_factory=list)
    reason: str = ""

    def as_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "state": self.state,
            "fencing_token": self.fencing_token,
            "updated_at": self.updated_at,
            "history": [
                {"from": a, "to": b, "at": ts} for a, b, ts in self.history
            ],
            "reason": self.reason,
            "terminal": self.state in TERMINAL,
        }


class InvalidTransition(ValueError):
    pass


class StaleFenceError(ValueError):
    pass


class DeepScanStateMachine:
    """Process-local Deep Scan orchestrator state with fencing tokens."""

    def __init__(self, session_id: str) -> None:
        self.session_id = str(session_id)
        self._lock = threading.RLock()
        self._state = CREATED
        self._fencing_token = 0
        self._history: List[Tuple[str, str, float]] = []
        self._reason = ""
        self._updated_at = time.time()

    @property
    def state(self) -> str:
        with self._lock:
            return self._state

    @property
    def fencing_token(self) -> int:
        with self._lock:
            return self._fencing_token

    def snapshot(self) -> StateSnapshot:
        with self._lock:
            return StateSnapshot(
                session_id=self.session_id,
                state=self._state,
                fencing_token=self._fencing_token,
                updated_at=self._updated_at,
                history=list(self._history),
                reason=self._reason,
            )

    def transition(
        self,
        new_state: str,
        *,
        fencing_token: Optional[int] = None,
        reason: str = "",
        force: bool = False,
    ) -> StateSnapshot:
        """Apply an idempotent transition. Same-state is a no-op success."""
        with self._lock:
            if fencing_token is not None and fencing_token != self._fencing_token:
                raise StaleFenceError(
                    f"stale fence {fencing_token} != {self._fencing_token}"
                )
            if new_state == self._state:
                return self.snapshot()
            if self._state in TERMINAL and not force:
                raise InvalidTransition(
                    f"terminal state {self._state} cannot move to {new_state}"
                )
            allowed = ALLOWED_TRANSITIONS.get(self._state, frozenset())
            if new_state not in allowed and not force:
                raise InvalidTransition(
                    f"{self._state} -> {new_state} is not allowed"
                )
            old = self._state
            now = time.time()
            self._history.append((old, new_state, now))
            self._state = new_state
            self._updated_at = now
            self._reason = reason or ""
            self._fencing_token += 1
            return StateSnapshot(
                session_id=self.session_id,
                state=self._state,
                fencing_token=self._fencing_token,
                updated_at=self._updated_at,
                history=list(self._history),
                reason=self._reason,
            )

    def cancel(self, *, fencing_token: Optional[int] = None, reason: str = "") -> StateSnapshot:
        if self.state in TERMINAL and self.state != CANCELLED:
            # Already finished; cancel is ignored unless still running.
            return self.snapshot()
        if self.state == CANCELLED:
            return self.snapshot()
        return self.transition(
            CANCELLED, fencing_token=fencing_token, reason=reason or "cancelled"
        )

    def is_cancelled(self) -> bool:
        return self.state == CANCELLED


_MACHINES: Dict[str, DeepScanStateMachine] = {}
_MACHINES_LOCK = threading.Lock()


def get_state_machine(session_id: str) -> DeepScanStateMachine:
    key = str(session_id or "").strip() or "default"
    with _MACHINES_LOCK:
        machine = _MACHINES.get(key)
        if machine is None:
            machine = DeepScanStateMachine(key)
            _MACHINES[key] = machine
        return machine


def clear_state_machine(session_id: str) -> None:
    key = str(session_id or "").strip() or "default"
    with _MACHINES_LOCK:
        _MACHINES.pop(key, None)


def state_redis_enabled() -> bool:
    return os.getenv("AUDIT_DEEP_STATE_REDIS", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def persist_snapshot_to_redis(snapshot: StateSnapshot) -> bool:
    """Best-effort Redis persistence for restart visibility."""
    if not state_redis_enabled():
        return False
    try:
        from core.jobs.audit_task_config import resolve_optional_redis_url

        url = resolve_optional_redis_url()
        if not url:
            return False
        import redis

        client = redis.from_url(url, decode_responses=True, socket_connect_timeout=2)
        key = f"xdr:deep_state:{snapshot.session_id}"
        client.set(key, json.dumps(snapshot.as_dict()), ex=86400)
        return True
    except Exception as exc:
        logger.warning("Failed to persist Deep Scan state to Redis: %s", exc)
        return False
