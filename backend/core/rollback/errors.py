"""Rollback errors for the heal → prove → rollback closed loop."""

from __future__ import annotations


class RollbackUnavailableError(RuntimeError):
    """Raised when auto-rollback cannot run (missing DB, manifest, or scope)."""

    def __init__(self, reason: str, *, details: dict | None = None) -> None:
        self.reason = str(reason or "rollback_unavailable")
        self.details = dict(details or {})
        super().__init__(self.reason)


__all__ = ["RollbackUnavailableError"]
