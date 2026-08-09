"""Canonical proof orchestrator (Release 4).

Platform-neutral: validates context, marks VERIFYING, resolves
``PlatformRegistry.get(platform).proof``, waits for publish readiness,
retries, normalizes, persists, and optionally rolls back on definitive FAIL.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from typing import Any, Awaitable, Callable, Dict, Optional

from core.platform.registry import PlatformRegistry
from core.proof.contracts import (
    PROOF_INCONCLUSIVE,
    ProofRequest,
    ProofResult,
    normalize_driver_proof,
    should_auto_rollback,
)
from core.proof.persistence import (
    ProofStore,
    get_idempotent_result,
    mark_verifying,
    persist_proof_result,
)

logger = logging.getLogger(__name__)

PublishReadyFn = Callable[[ProofRequest], Awaitable[bool] | bool]
RollbackFn = Callable[[ProofRequest, Dict[str, Any]], Awaitable[Any] | Any]
DriverVerifyFn = Callable[[str, Any], Awaitable[Dict[str, Any]] | Dict[str, Any]]


async def _call_maybe_async(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    result = fn(*args, **kwargs)
    if inspect.isawaitable(result):
        return await result
    return result


async def _wait_for_publish_ready(
    request: ProofRequest,
    *,
    ready_fn: Optional[PublishReadyFn],
) -> None:
    policy = request.attempt_policy
    timeout = float(policy.publish_ready_timeout_s or 0)
    if timeout <= 0 or ready_fn is None:
        return
    poll = max(0.05, float(policy.publish_ready_poll_s or 1.0))
    deadline = time.monotonic() + timeout
    while True:
        ready = await _call_maybe_async(ready_fn, request)
        if ready:
            return
        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"Published artifact not ready within {timeout}s "
                f"(implementation_id={request.implementation_id})"
            )
        await asyncio.sleep(poll)


async def _verify_with_retries(
    *,
    verify_fn: DriverVerifyFn,
    request: ProofRequest,
) -> Dict[str, Any]:
    policy = request.attempt_policy
    attempts = max(1, int(policy.max_attempts or 1))
    delay = max(0.0, float(policy.retry_delay_s or 0))
    last: Dict[str, Any] = {"status": "unverifiable", "reason": "no attempts"}
    for index in range(attempts):
        raw = await _call_maybe_async(verify_fn, request.heal_url, request.expected_contract)
        last = raw if isinstance(raw, dict) else {"status": "unverifiable", "result": raw}
        status = normalize_driver_proof(last)
        # Retry only definitive failures; pass / inconclusive stop early.
        if status != "PROOF_FAILED" or index >= attempts - 1:
            return last
        if delay:
            await asyncio.sleep(delay)
    return last


async def run_proof(
    request: ProofRequest,
    *,
    store: Optional[ProofStore] = None,
    registry: Optional[type] = None,
    publish_ready_fn: Optional[PublishReadyFn] = None,
    rollback_fn: Optional[RollbackFn] = None,
    verify_fn: Optional[DriverVerifyFn] = None,
) -> ProofResult:
    """Run one canonical proof for ``request``.

    ``verify_fn`` may be injected for tests. Production resolves
    ``PlatformRegistry.get(platform).proof.verify`` and passes ``heal_url`` +
    ``expected_contract`` through unchanged.
    """
    request.validate()

    if not request.force_refresh:
        cached = get_idempotent_result(request, store=store)
        if cached is not None:
            return cached

    mark_verifying(request, store=store)

    try:
        await _wait_for_publish_ready(request, ready_fn=publish_ready_fn)
    except TimeoutError as exc:
        driver_result = {
            "status": "unverifiable",
            "reason": str(exc),
            "url": request.heal_url,
        }
        result = ProofResult(
            verification_status=PROOF_INCONCLUSIVE,
            driver_result=driver_result,
            platform=request.platform,
            implementation_id=request.implementation_id,
            config_id=request.config_id,
            heal_url=request.heal_url,
            evidence={"publish_ready_timeout": True},
        )
        persist_proof_result(request, result, store=store)
        return result

    if verify_fn is None:
        reg = registry or PlatformRegistry
        plugin = reg.get(request.platform)
        verify_fn = plugin.proof.verify

    # Capture exact URL/contract for passthrough assertions in tests.
    observed_url = request.heal_url
    observed_contract = request.expected_contract

    driver_result = await _verify_with_retries(verify_fn=verify_fn, request=request)
    # Guarantee passthrough identity (drivers may echo url; contract is caller-owned).
    if isinstance(driver_result, dict) and "url" not in driver_result:
        driver_result = {**driver_result, "url": observed_url}

    verification_status = normalize_driver_proof(driver_result)
    result = ProofResult(
        verification_status=verification_status,
        driver_result=driver_result,
        platform=request.platform,
        implementation_id=request.implementation_id,
        config_id=request.config_id,
        heal_url=observed_url,
        evidence={
            "expected_contract": observed_contract,
            "attempt_policy": {
                "max_attempts": request.attempt_policy.max_attempts,
                "retry_delay_s": request.attempt_policy.retry_delay_s,
            },
        },
    )

    if should_auto_rollback(
        verification_status=verification_status,
        rollback_on_fail=bool(request.rollback_on_fail),
    ):
        rb_fn = rollback_fn
        if rb_fn is None:
            from core.rollback.auto import run_auto_rollback_for_proof

            rb_fn = run_auto_rollback_for_proof
        try:
            from core.rollback.scope import rollback_result_indicates_success

            rb = await _call_maybe_async(rb_fn, request, driver_result)
            result.rolled_back = rollback_result_indicates_success(rb)
            result.evidence = {**result.evidence, "rollback": rb}
            if result.rolled_back:
                from core.heal.verification_status import ROLLED_BACK

                result.verification_status = ROLLED_BACK
            elif isinstance(rb, dict) and rb.get("skipped"):
                result.evidence = {
                    **result.evidence,
                    "rollback_error": str(rb.get("reason") or "rollback_skipped"),
                }
        except Exception as exc:
            logger.exception("Proof rollback failed for %s", request.idempotency_key)
            result.rolled_back = False
            result.evidence = {**result.evidence, "rollback_error": str(exc)}
            from core.heal.lifecycle_log import log_heal_lifecycle

            log_heal_lifecycle(
                "rollback_failed",
                platform=request.platform,
                config_id=request.config_id,
                project_id=request.project_id,
                implementation_id=request.implementation_id,
                scenario_ids=list(request.scenario_ids or []),
                verification_status=result.verification_status,
                extra={"error": str(exc)},
            )
        else:
            from core.heal.lifecycle_log import log_heal_lifecycle

            log_heal_lifecycle(
                "rollback_succeeded" if result.rolled_back else "rollback_skipped",
                platform=request.platform,
                config_id=request.config_id,
                project_id=request.project_id,
                implementation_id=request.implementation_id,
                scenario_ids=list(request.scenario_ids or []),
                verification_status=result.verification_status,
            )
    persist_proof_result(request, result, store=store)

    from core.heal.launch.core.status_logging import log_heal_orchestrator_status

    log_heal_orchestrator_status(
        project_id=request.project_id,
        config_id=request.config_id,
        implementation_id=request.implementation_id,
        heal_status=result.verification_status,
        verification_status=result.verification_status,
        proof_ran=True,
        rolled_back=bool(result.rolled_back),
        proof=driver_result if isinstance(driver_result, dict) else None,
    )

    return result


def run_proof_sync(request: ProofRequest, **kwargs: Any) -> ProofResult:
    """Sync entry for job workers (no running loop)."""
    return asyncio.run(run_proof(request, **kwargs))


__all__ = ["run_proof", "run_proof_sync"]
