"""Proof package — platform-neutral deferred proof orchestration (Release 4)."""

from core.proof.contracts import (
    AttemptPolicy,
    ProofRequest,
    ProofResult,
    normalize_driver_proof,
    should_auto_rollback,
)
from core.proof.orchestrator import run_proof, run_proof_sync
from core.proof.scheduler import schedule_proof

__all__ = [
    "AttemptPolicy",
    "ProofRequest",
    "ProofResult",
    "normalize_driver_proof",
    "should_auto_rollback",
    "run_proof",
    "run_proof_sync",
    "schedule_proof",
]
