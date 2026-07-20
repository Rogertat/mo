"""Defer proof work onto the existing in-memory job queue (Release 4)."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from fastapi import BackgroundTasks

from core.jobs.types import JOB_PROOF
from core.jobs.worker import enqueue_and_dispatch
from core.proof.contracts import AttemptPolicy, ProofRequest

logger = logging.getLogger(__name__)


def proof_request_to_payload(request: ProofRequest) -> Dict[str, Any]:
    return {
        "implementation_id": request.implementation_id,
        "config_id": request.config_id,
        "project_id": request.project_id,
        "platform": request.platform,
        "heal_url": request.heal_url,
        "expected_contract": request.expected_contract,
        "row_keys": list(request.row_keys or []),
        "scenario_ids": list(request.scenario_ids or []),
        "correlation_id": request.correlation_id,
        "publish_environment": request.publish_environment,
        "published_artifact_id": request.published_artifact_id,
        "consent_profile_ref": request.consent_profile_ref,
        "rollback_on_fail": bool(request.rollback_on_fail),
        "persist": bool(request.persist),
        "attempt_policy": {
            "max_attempts": request.attempt_policy.max_attempts,
            "retry_delay_s": request.attempt_policy.retry_delay_s,
            "publish_ready_timeout_s": request.attempt_policy.publish_ready_timeout_s,
            "publish_ready_poll_s": request.attempt_policy.publish_ready_poll_s,
        },
    }


def proof_request_from_payload(payload: Dict[str, Any]) -> ProofRequest:
    policy_raw = dict(payload.get("attempt_policy") or {})
    allowed = {
        "max_attempts",
        "retry_delay_s",
        "publish_ready_timeout_s",
        "publish_ready_poll_s",
    }
    policy = AttemptPolicy(**{k: policy_raw[k] for k in allowed if k in policy_raw})
    return ProofRequest(
        implementation_id=str(payload.get("implementation_id") or ""),
        config_id=int(payload.get("config_id") or 0),
        project_id=int(payload.get("project_id") or 0),
        platform=str(payload.get("platform") or "launch"),
        heal_url=str(payload.get("heal_url") or ""),
        expected_contract=payload.get("expected_contract"),
        row_keys=list(payload.get("row_keys") or []),
        scenario_ids=list(payload.get("scenario_ids") or []),
        correlation_id=payload.get("correlation_id"),
        publish_environment=payload.get("publish_environment"),
        published_artifact_id=payload.get("published_artifact_id"),
        consent_profile_ref=payload.get("consent_profile_ref"),
        rollback_on_fail=bool(payload.get("rollback_on_fail")),
        persist=payload.get("persist", True) is not False,
        attempt_policy=policy,
    )


def schedule_proof(
    request: ProofRequest,
    *,
    background_tasks: Optional[BackgroundTasks] = None,
) -> str:
    """Enqueue a deferred proof job; returns ``job_id``."""
    request.validate()
    job_id = enqueue_and_dispatch(
        JOB_PROOF,
        proof_request_to_payload(request),
        background_tasks=background_tasks,
    )
    logger.info(
        "Scheduled proof job %s for %s",
        job_id,
        request.idempotency_key,
    )
    return job_id


__all__ = [
    "schedule_proof",
    "proof_request_to_payload",
    "proof_request_from_payload",
]
