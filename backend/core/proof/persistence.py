"""Persist proof lifecycle onto existing completion/manifest JSON (Release 4).

Does not invent a new store — updates ``AutotagConfigureDB.completion_details``
(and optional in-memory store for unit tests).
"""

from __future__ import annotations

import logging
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Protocol

from core.heal.verification_status import (
    PROOF_FAILED,
    PROOF_INCONCLUSIVE,
    VERIFIED,
    VERIFYING,
)
from core.proof.contracts import ProofRequest, ProofResult, proof_record_from_result

logger = logging.getLogger(__name__)

_TERMINAL = frozenset({VERIFIED, PROOF_FAILED, PROOF_INCONCLUSIVE})

CompletionDict = Dict[str, Any]


class ProofStore(Protocol):
    def load_completion(self, config_id: int) -> CompletionDict: ...

    def save_completion(self, config_id: int, completion: CompletionDict) -> None: ...


class InMemoryProofStore:
    """Test double — no DB."""

    def __init__(self) -> None:
        self._by_config: Dict[int, Dict[str, Any]] = {}

    def load_completion(self, config_id: int) -> Dict[str, Any]:
        return deepcopy(self._by_config.get(int(config_id), {}))

    def save_completion(self, config_id: int, completion: Dict[str, Any]) -> None:
        self._by_config[int(config_id)] = deepcopy(completion)


class AutotagCompletionProofStore:
    """Production store backed by ``AutotagConfigureDB.completion_details``."""

    def load_completion(self, config_id: int) -> Dict[str, Any]:
        from database import DatabaseSessionManager
        from models import AutotagConfigureDB

        with DatabaseSessionManager() as db:
            config = db.get(AutotagConfigureDB, int(config_id))
            if not config:
                return {}
            raw = config.completion_details
            return dict(raw) if isinstance(raw, dict) else {}

    def save_completion(self, config_id: int, completion: Dict[str, Any]) -> None:
        from database import DatabaseSessionManager
        from models import AutotagConfigureDB

        with DatabaseSessionManager() as db:
            config = db.get(AutotagConfigureDB, int(config_id))
            if not config:
                logger.warning("proof persist skipped — config %s not found", config_id)
                return
            config.completion_details = dict(completion)
            config.updated_at = datetime.now(timezone.utc)
            db.add(config)


def _find_cached_result(
    completion: CompletionDict, request: ProofRequest
) -> Optional[Dict[str, Any]]:
    proof = completion.get("proof") if isinstance(completion.get("proof"), dict) else None
    if not proof:
        return None
    if str(proof.get("implementation_id") or "").strip() != request.implementation_id:
        return None
    status = str(proof.get("verification_status") or "").strip().upper()
    if status not in _TERMINAL:
        return None
    return dict(proof)


def get_idempotent_result(
    request: ProofRequest, *, store: Optional[ProofStore] = None
) -> Optional[ProofResult]:
    """Return a prior terminal proof for the same implementation, if any."""
    if not request.persist:
        return None
    active = store or AutotagCompletionProofStore()
    completion = active.load_completion(request.config_id)
    cached = _find_cached_result(completion, request)
    if not cached:
        return None
    driver_result = cached.get("driver_result")
    if not isinstance(driver_result, dict):
        driver_result = dict(cached)
    return ProofResult(
        verification_status=str(cached.get("verification_status") or PROOF_INCONCLUSIVE),
        driver_result=driver_result,
        platform=request.platform,
        implementation_id=request.implementation_id,
        config_id=request.config_id,
        heal_url=request.heal_url,
        rolled_back=bool(cached.get("rolled_back")),
        idempotent_replay=True,
        evidence=dict(cached.get("evidence") or {}),
    )


def mark_verifying(request: ProofRequest, *, store: Optional[ProofStore] = None) -> Dict[str, Any]:
    if not request.persist:
        return {}
    active = store or AutotagCompletionProofStore()
    completion = active.load_completion(request.config_id)
    completion["verification_status"] = VERIFYING
    completion["proof"] = {
        "verification_status": VERIFYING,
        "implementation_id": request.implementation_id,
        "platform": request.platform,
        "heal_url": request.heal_url,
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    active.save_completion(request.config_id, completion)
    return completion


def persist_proof_result(
    request: ProofRequest,
    result: ProofResult,
    *,
    store: Optional[ProofStore] = None,
) -> Dict[str, Any]:
    if not request.persist:
        return {}
    active = store or AutotagCompletionProofStore()
    completion = active.load_completion(request.config_id)
    prior_proof = completion.get("proof") if isinstance(completion.get("proof"), dict) else {}
    prior_status = str(prior_proof.get("verification_status") or completion.get("verification_status") or "")

    record = proof_record_from_result(result)
    record["completed_at"] = datetime.now(timezone.utc).isoformat()
    if request.recheck_source:
        record["source"] = request.recheck_source
    regression = (
        str(prior_status).strip().upper() == VERIFIED
        and str(result.verification_status).strip().upper() == PROOF_FAILED
    )
    record["regression_detected"] = regression

    history = completion.get("proof_history")
    if not isinstance(history, list):
        history = []
    history.append(dict(record))
    completion["proof_history"] = history[-50:]
    if result.verification_status == VERIFIED:
        completion["last_verified_at"] = record["completed_at"]
    if regression:
        completion["regression_detected"] = True

    completion["verification_status"] = result.verification_status
    completion["proof"] = record
    # Keep AEP recheck field in sync when present (additive).
    if request.platform == "aep_websdk" or str(completion.get("flow") or "") == "aep_websdk_heal":
        completion["recheck_proof"] = result.driver_result
    active.save_completion(request.config_id, completion)
    return completion


__all__ = [
    "ProofStore",
    "InMemoryProofStore",
    "AutotagCompletionProofStore",
    "get_idempotent_result",
    "mark_verifying",
    "persist_proof_result",
]
