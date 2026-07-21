"""Canonical proof request/result models and status normalization (Release 4).

Vendor-specific evidence stays in platform plugins. This module only defines the
shared request shape and maps driver payloads onto ``verification_status``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from core.heal.verification_status import (
    PROOF_FAILED,
    PROOF_INCONCLUSIVE,
    PUBLISHED_UNVERIFIED,
    VERIFYING,
    VERIFIED,
    normalize_proof_result_status,
)
from core.platform.ids import normalize_platform_id


@dataclass
class AttemptPolicy:
    """Retry / readiness policy for a deferred proof run."""

    max_attempts: int = 3
    retry_delay_s: float = 2.0
    publish_ready_timeout_s: float = 0.0
    publish_ready_poll_s: float = 1.0


@dataclass
class ProofRequest:
    """Platform-neutral proof context."""

    implementation_id: str
    config_id: int
    project_id: int
    platform: str
    heal_url: str
    expected_contract: Any
    row_keys: List[str] = field(default_factory=list)
    scenario_ids: List[str] = field(default_factory=list)
    correlation_id: Optional[str] = None
    publish_environment: Optional[str] = None
    published_artifact_id: Optional[str] = None
    attempt_policy: AttemptPolicy = field(default_factory=AttemptPolicy)
    consent_profile_ref: Optional[str] = None
    rollback_on_fail: bool = False
    # When False, orchestrator runs read-only (no completion_details writes).
    persist: bool = True
    # Re-check runs bypass idempotent replay of prior terminal proof.
    force_refresh: bool = False
    recheck_source: Optional[str] = None

    def __post_init__(self) -> None:
        self.platform = normalize_platform_id(self.platform)
        self.implementation_id = str(self.implementation_id or "").strip()
        self.heal_url = str(self.heal_url or "").strip()
        self.config_id = int(self.config_id)
        self.project_id = int(self.project_id)
        if isinstance(self.attempt_policy, dict):
            allowed = {
                "max_attempts",
                "retry_delay_s",
                "publish_ready_timeout_s",
                "publish_ready_poll_s",
            }
            self.attempt_policy = AttemptPolicy(
                **{k: self.attempt_policy[k] for k in allowed if k in self.attempt_policy}
            )
        elif not isinstance(self.attempt_policy, AttemptPolicy):
            self.attempt_policy = AttemptPolicy()

    def validate(self) -> None:
        missing = []
        if not self.implementation_id:
            missing.append("implementation_id")
        if not self.config_id:
            missing.append("config_id")
        if not self.project_id:
            missing.append("project_id")
        if not self.heal_url:
            missing.append("heal_url")
        if self.expected_contract is None:
            missing.append("expected_contract")
        if missing:
            raise ValueError(f"ProofRequest missing required fields: {', '.join(missing)}")

    @property
    def idempotency_key(self) -> str:
        return f"{self.platform}:{self.config_id}:{self.implementation_id}"


@dataclass
class ProofResult:
    """Normalized orchestrator outcome."""

    verification_status: str
    driver_result: Dict[str, Any]
    platform: str
    implementation_id: str
    config_id: int
    heal_url: str
    rolled_back: bool = False
    idempotent_replay: bool = False
    evidence: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "verification_status": self.verification_status,
            "platform": self.platform,
            "implementation_id": self.implementation_id,
            "config_id": self.config_id,
            "heal_url": self.heal_url,
            "rolled_back": self.rolled_back,
            "idempotent_replay": self.idempotent_replay,
            "evidence": self.evidence,
            "proof": self.driver_result,
            # Preserve driver fields at top level for existing AEP callers.
            **{
                key: value
                for key, value in self.driver_result.items()
                if key not in {"verification_status"}
            },
        }


def is_definitive_proof_failure(verification_status: str) -> bool:
    return str(verification_status or "").strip().upper() == PROOF_FAILED


def should_auto_rollback(*, verification_status: str, rollback_on_fail: bool) -> bool:
    """Inconclusive never auto-rolls back; definitive FAIL only when policy enabled."""
    if not rollback_on_fail:
        return False
    return is_definitive_proof_failure(verification_status)


def normalize_driver_proof(driver_result: Any) -> str:
    """Map a platform driver payload to VERIFIED / PROOF_FAILED / PROOF_INCONCLUSIVE."""
    if not isinstance(driver_result, Mapping):
        return PROOF_INCONCLUSIVE
    mapped = normalize_proof_result_status(driver_result)
    return mapped or PROOF_INCONCLUSIVE


def proof_record_from_result(result: ProofResult) -> Dict[str, Any]:
    """Shape stored under completion_details['proof'] / manifest.proof."""
    return {
        "verification_status": result.verification_status,
        "platform": result.platform,
        "implementation_id": result.implementation_id,
        "heal_url": result.heal_url,
        "rolled_back": result.rolled_back,
        "evidence": result.evidence,
        "driver_result": result.driver_result,
    }


__all__ = [
    "AttemptPolicy",
    "ProofRequest",
    "ProofResult",
    "PUBLISHED_UNVERIFIED",
    "VERIFYING",
    "VERIFIED",
    "PROOF_FAILED",
    "PROOF_INCONCLUSIVE",
    "is_definitive_proof_failure",
    "should_auto_rollback",
    "normalize_driver_proof",
    "proof_record_from_result",
]
