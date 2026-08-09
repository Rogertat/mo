"""Canonical heal verification status normalization (Release 1).

Pure utility — no I/O. Callers keep legacy ``status`` values and add
``verification_status`` alongside them.

Lifecycle (who writes what)
---------------------------
DEPLOYING
    Heal executor while vendor deploy is in flight.
PUBLISHED_UNVERIFIED
    Executor / history after successful publish when deferred proof has not
    completed (or was not scheduled). Never means "tracking proven."
VERIFYING
    Proof orchestrator / job at start of a deferred proof run.
VERIFIED
    Proof job only after a definitive PASS (restamp heal history).
PROOF_FAILED
    Proof job after a definitive FAIL (before or without successful rollback).
PROOF_INCONCLUSIVE
    Proof job when timeout / bot block / low confidence / unverifiable —
    does **not** trigger auto-rollback.
ROLLBACK_PENDING
    Optional transitional state while auto-rollback is running.
ROLLED_BACK
    Rollback executor / proof job after a successful vendor revert.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

# Canonical lifecycle states (string constants, not enums).
DEPLOYING = "DEPLOYING"
PUBLISHED_UNVERIFIED = "PUBLISHED_UNVERIFIED"
VERIFYING = "VERIFYING"
VERIFIED = "VERIFIED"
PROOF_FAILED = "PROOF_FAILED"
PROOF_INCONCLUSIVE = "PROOF_INCONCLUSIVE"
ROLLBACK_PENDING = "ROLLBACK_PENDING"
ROLLED_BACK = "ROLLED_BACK"

_CANONICAL_BY_LOWER = {
    DEPLOYING.lower(): DEPLOYING,
    PUBLISHED_UNVERIFIED.lower(): PUBLISHED_UNVERIFIED,
    VERIFYING.lower(): VERIFYING,
    VERIFIED.lower(): VERIFIED,
    PROOF_FAILED.lower(): PROOF_FAILED,
    PROOF_INCONCLUSIVE.lower(): PROOF_INCONCLUSIVE,
    ROLLBACK_PENDING.lower(): ROLLBACK_PENDING,
    ROLLED_BACK.lower(): ROLLED_BACK,
}

_VERIFIED_ALIASES = frozenset({"verified", "passed", "pass", "ok", "success", "successful"})
_FAILED_ALIASES = frozenset({"failed", "fail", "proof_failed", "error"})
_INCONCLUSIVE_ALIASES = frozenset(
    {
        "skipped",
        "unverifiable",
        "low_confidence",
        "inconclusive",
        "timeout",
        "timed_out",
        "bot_block",
        "bot_blocked",
        "missing_session",
        "no_session",
        "blocked",
    }
)
_ROLLED_BACK_ALIASES = frozenset({"rolled_back", "rollback", "proof_failed_rolled_back"})
_COMPLETED_ALIASES = frozenset(
    {"completed", "complete", "healed", "published", "success", "successful", "ok", ""}
)


def _norm_lower(value: Any) -> str:
    return str(value or "").strip().lower().replace("-", "_").replace(" ", "_")


def normalize_proof_result_status(proof: Any) -> Optional[str]:
    """Map a platform proof payload to VERIFIED / PROOF_FAILED / PROOF_INCONCLUSIVE.

    Returns ``None`` when ``proof`` is absent (proof not run).
    """
    if proof is None:
        return None
    if not isinstance(proof, Mapping):
        return PROOF_INCONCLUSIVE

    raw = _norm_lower(
        proof.get("status")
        or proof.get("verification_status")
        or proof.get("result")
    )
    if not raw:
        if proof.get("all_pass") is True:
            return VERIFIED
        if proof.get("all_pass") is False:
            summary = proof.get("summary")
            if isinstance(summary, Mapping) and int(summary.get("FAIL") or 0) > 0:
                return PROOF_FAILED
            return PROOF_INCONCLUSIVE
        return PROOF_INCONCLUSIVE

    canonical = _CANONICAL_BY_LOWER.get(raw)
    if canonical in {VERIFIED, PROOF_FAILED, PROOF_INCONCLUSIVE, VERIFYING}:
        return canonical

    if raw in _VERIFIED_ALIASES:
        return VERIFIED
    if raw in _FAILED_ALIASES:
        return PROOF_FAILED
    if raw in _INCONCLUSIVE_ALIASES:
        return PROOF_INCONCLUSIVE
    if "low_confidence" in raw:
        return PROOF_INCONCLUSIVE
    if "unverif" in raw or "inconclusive" in raw or "skip" in raw:
        return PROOF_INCONCLUSIVE
    if "fail" in raw:
        return PROOF_FAILED
    if "pass" in raw or raw.startswith("verif"):
        return VERIFIED
    return PROOF_INCONCLUSIVE


def normalize_verification_status(
    value: Any,
    *,
    proof: Any = None,
    proof_ran: Optional[bool] = None,
    rolled_back: bool = False,
    verifying: bool = False,
    simulated_execution: bool = False,
) -> str:
    """Resolve a display/API ``verification_status`` without rewriting legacy ``status``.

    Rules (Release 1):
    - Rollback wins.
    - Explicit verifying flag → VERIFYING.
    - When proof ran, map proof result (skipped/unverifiable → PROOF_INCONCLUSIVE).
    - Successful heal/publish without proof → PUBLISHED_UNVERIFIED (never VERIFIED).
    - Unknown values never become VERIFIED.
    """
    if rolled_back:
        return ROLLED_BACK
    if verifying:
        return VERIFYING

    ran = bool(proof_ran) if proof_ran is not None else proof is not None
    raw_lower = _norm_lower(value)

    if ran:
        mapped = normalize_proof_result_status(proof if proof is not None else {"status": value})
        if simulated_execution and mapped == VERIFIED:
            return PUBLISHED_UNVERIFIED
        return mapped or PROOF_INCONCLUSIVE

    # Proof did not run.
    if raw_lower in _ROLLED_BACK_ALIASES or "rolled_back" in raw_lower:
        return ROLLED_BACK
    if raw_lower in _FAILED_ALIASES or raw_lower in {"deploy_failed", "publish_failed"}:
        return PROOF_FAILED
    if raw_lower in {"deploying", "running", "in_progress", "pending_deploy"}:
        return DEPLOYING
    if raw_lower in _INCONCLUSIVE_ALIASES:
        return PROOF_INCONCLUSIVE

    canonical = _CANONICAL_BY_LOWER.get(raw_lower)
    if canonical == VERIFYING:
        return VERIFYING
    if canonical == PUBLISHED_UNVERIFIED:
        return PUBLISHED_UNVERIFIED
    if canonical in {PROOF_FAILED, PROOF_INCONCLUSIVE, DEPLOYING, ROLLBACK_PENDING, ROLLED_BACK}:
        return canonical
    # Bare VERIFIED / passed / completed without proof evidence → unverified.
    if (
        canonical == VERIFIED
        or raw_lower in _VERIFIED_ALIASES
        or raw_lower in _COMPLETED_ALIASES
    ):
        return PUBLISHED_UNVERIFIED

    return PUBLISHED_UNVERIFIED


def resolve_orchestrator_verification_status(
    *,
    heal_status: Any,
    proof: Any = None,
    proof_ran: bool = False,
    rolled_back: bool = False,
    verifying: bool = False,
    simulated_execution: bool = False,
) -> str:
    """Convenience for HealOrchestrator responses."""
    return normalize_verification_status(
        heal_status,
        proof=proof,
        proof_ran=proof_ran,
        rolled_back=rolled_back,
        verifying=verifying,
        simulated_execution=simulated_execution,
    )


__all__ = [
    "DEPLOYING",
    "PUBLISHED_UNVERIFIED",
    "VERIFYING",
    "VERIFIED",
    "PROOF_FAILED",
    "PROOF_INCONCLUSIVE",
    "ROLLBACK_PENDING",
    "ROLLED_BACK",
    "normalize_proof_result_status",
    "normalize_verification_status",
    "resolve_orchestrator_verification_status",
]
