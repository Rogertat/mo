"""Interaction heal orchestrator — Dynamic Fix Guide §3.1 / Plan §2.

End-to-end dynamic heal: validate row → resolve actions → build deploy
plan → execute proof → compute score delta → log audit steps.

Design constraints (Dynamic Fix Guide §3.1, §AEP-SCOPE, §VERIFY-SPEC):

  * All inputs are validated up-front; ``null`` interaction_filter_key
    raises ``HealResolutionBlocked``.
  * AEP platform raises ``AEPNotSupported`` immediately. Diagnosis is
    unaffected (capabilities matrix is the gate).
  * Resolution is one call per row; orchestrator reuses ``resolve_heal_actions``
    so adding a subtype requires no orchestrator change.
  * Verify-loop is delegated to ``RuntimeProofRunner``; orchestrator
    collects pass/fail and feeds ``compute_score_delta``.
  * Step logging wraps every phase via ``audit_step_tracker``.

This module does not deploy directly. ``deploy_actions`` is an injected
callable so the orchestrator can be unit-tested with a mock autotag.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional

from core.audit.step_tracker import (
    STATUS_FAILURE,
    STATUS_SUCCESS,
    log_auto_heal_step,
)
from core.heal.launch.core.gap_resolver import (
    AEPNotSupported,
    GapCode,
    HealFixAction,
    HealResolutionBlocked,
    Platform,
    ResolveContext,
    has_registered_rollback_handlers,
    is_heal_blocked,
    new_correlation_id,
    resolve_heal_actions,
    rollback as rollback_action,
)
from core.heal.launch.core.proof_runner_bridge import (
    create_profile_proof_driver,
)
from core.heal.launch.interactions.registry import get_profile_for_row, heal_row_dict
from core.heal.score_delta import ScoreDelta, compute_score_delta
from core.proof.runner import (
    NegativeControlReport,
    ProofDriver,
    ProofReport,
    RuntimeProofRunner,
)
from core.contract.comparator import (
    GAP_MISSING_TRACKING,
    GAP_NO_BLUEPRINT,
    GAP_UNCLASSIFIED_ELEMENT,
)
from core.contract.generator import TrackingContract


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public types.
# ---------------------------------------------------------------------------


@dataclass
class HealRowRequest:
    """One row from the heal request — mirror of Dynamic Fix Guide §3.1 payload."""

    row_key: str
    scenario_id: str
    interaction_filter_key: Optional[str]
    gap_code: str
    source_url: str
    expected_contract: TrackingContract
    element_context: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RowOutcome:
    row_key: str
    scenario_id: str
    interaction_filter_key: str
    gap_code: str
    status: str  # HEALED | BLOCKED | UNSUPPORTED_PLATFORM | DEPLOY_FAILED | PROOF_INCONCLUSIVE
    coarse_bucket: str = ""
    proof_driver_key: str = ""
    datalayer_event_name: str = ""
    proof_wait_ms: int = 500
    element_context: Dict[str, Any] = field(default_factory=dict)
    actions: List[HealFixAction] = field(default_factory=list)
    deploy_id: Optional[str] = None
    proof_status: Optional[str] = None
    score_weight: int = 0
    note: str = ""


@dataclass
class HealJobResult:
    job_id: str
    correlation_id: str
    url: str
    platform: Platform
    rows: List[RowOutcome] = field(default_factory=list)
    proof_report: Optional[ProofReport] = None
    negative_control: Optional[NegativeControlReport] = None
    score_delta: Optional[ScoreDelta] = None

    @property
    def all_pass(self) -> bool:
        return bool(self.proof_report) and self.proof_report.all_pass


# Type aliases for injected dependencies (so tests can swap).
DeployFn = Callable[[str, List[HealFixAction]], Awaitable[Dict[str, Any]]]
ProofDriverFn = Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]


# ---------------------------------------------------------------------------
# Orchestrator.
# ---------------------------------------------------------------------------


class InteractionHealOrchestrator:
    """End-to-end dynamic heal pipeline."""

    def __init__(
        self,
        *,
        audit_logger: Any = None,
        deploy_fn: Optional[DeployFn] = None,
        proof_runner: Optional[RuntimeProofRunner] = None,
        proof_driver: Optional[ProofDriverFn] = None,
        proof_page: Any = None,
    ) -> None:
        self._audit_logger = audit_logger
        self._deploy_fn = deploy_fn
        self._proof_runner = proof_runner or RuntimeProofRunner(audit_logger=audit_logger)
        self._default_proof_driver = proof_driver or create_profile_proof_driver(page=proof_page)

    # ---------------------------------------------------------------- entry

    async def execute(
        self,
        *,
        rows: List[HealRowRequest],
        platform: Platform,
        job_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
        proof_driver: Optional[ProofDriverFn] = None,
    ) -> HealJobResult:
        job_id = job_id or str(uuid.uuid4())
        correlation_id = correlation_id or new_correlation_id()
        url = rows[0].source_url if rows else ""

        result = HealJobResult(
            job_id=job_id,
            correlation_id=correlation_id,
            url=url,
            platform=platform,
        )

        healed_rows_meta: List[dict] = []
        regressed_rows_meta: List[dict] = []

        for row_request in rows:
            outcome = await self._process_row(row_request, platform, correlation_id)
            result.rows.append(outcome)

            if outcome.status == "HEALED":
                healed_rows_meta.append(
                    {
                        "row_key": outcome.row_key,
                        "interaction_filter_key": outcome.interaction_filter_key,
                        "gap_code": outcome.gap_code,
                    }
                )
            if outcome.proof_status in {"LOW_CONFIDENCE", "FAIL"} and outcome.deploy_id:
                regressed_rows_meta.append(
                    {
                        "row_key": outcome.row_key,
                        "interaction_filter_key": outcome.interaction_filter_key,
                        "gap_code": outcome.gap_code,
                    }
                )

        # Proof + negative control only when at least one row actually deployed.
        if any(r.deploy_id for r in result.rows):
            effective_driver = proof_driver if proof_driver is not None else self._default_proof_driver
            proof_row_dicts = [
                {
                    "row_key": o.row_key,
                    "scenario_id": o.scenario_id,
                    "interaction_filter_key": o.interaction_filter_key,
                    "source_url": url,
                    "element_context": o.element_context,
                    "datalayer_event_name": o.datalayer_event_name,
                    "proof_driver_key": o.proof_driver_key,
                    "proof_wait_ms": o.proof_wait_ms,
                    "coarse_bucket": o.coarse_bucket,
                    "_correlation_id": correlation_id,
                }
                for o in result.rows
                if o.deploy_id
            ]
            result.proof_report = await self._proof_runner.run(
                proof_row_dicts,
                url=url,
                correlation_id=correlation_id,
                driver=effective_driver,
            )
            result.negative_control = await self._proof_runner.run_negative_control(
                proof_row_dicts,
                url=url,
                correlation_id=correlation_id,
                driver=effective_driver,
            )
            self._annotate_regressions(result, regressed_rows_meta)
            result.score_delta = compute_score_delta(
                healed_rows=_passing_rows(result),
                regressed_rows=regressed_rows_meta,
            )
        else:
            result.score_delta = compute_score_delta(
                healed_rows=healed_rows_meta,
                regressed_rows=[],
            )

        self._log_job_step(result)
        return result

    # ------------------------------------------------------------- per-row

    async def _process_row(
        self,
        row_request: HealRowRequest,
        platform: Platform,
        correlation_id: str,
    ) -> RowOutcome:
        profile = get_profile_for_row(
            heal_row_dict(
                scenario_id=row_request.scenario_id,
                row_key=row_request.row_key,
                interaction_filter_key=row_request.interaction_filter_key,
            )
        )
        logger.info(
            "Resolved heal profile coarse_bucket=%s proof_driver=%s scenario_id=%s row_key=%s",
            profile.coarse_bucket,
            profile.proof_driver_key,
            row_request.scenario_id,
            row_request.row_key,
        )

        outcome = RowOutcome(
            row_key=row_request.row_key,
            scenario_id=row_request.scenario_id,
            interaction_filter_key=row_request.interaction_filter_key or "",
            gap_code=row_request.gap_code,
            status="BLOCKED",
            coarse_bucket=profile.coarse_bucket,
            proof_driver_key=profile.proof_driver_key,
            datalayer_event_name=str(row_request.expected_contract.datalayer_event_name or ""),
            proof_wait_ms=profile.proof_wait_ms,
            element_context=dict(row_request.element_context or {}),
        )

        # 1) Block guards (Dynamic Fix Guide §3.1 #1, §3.2.1).
        try:
            gap_code_enum = GapCode(row_request.gap_code)
        except ValueError:
            outcome.note = f"Unknown gap_code: {row_request.gap_code}"
            return outcome
        if row_request.interaction_filter_key is None:
            reason = is_heal_blocked(gap_code_enum, None)
            outcome.note = reason or "null interaction_filter_key"
            return outcome

        # 2) Resolve actions (Dynamic Fix Guide §3.1 #3, §3.2.1).
        ctx = ResolveContext(
            interaction_filter_key=row_request.interaction_filter_key,
            gap_code=gap_code_enum,
            expected_contract=row_request.expected_contract,
            platform=platform,
            element_context=row_request.element_context,
            correlation_id=correlation_id,
        )
        try:
            actions = resolve_heal_actions(ctx)
        except AEPNotSupported:
            outcome.status = "UNSUPPORTED_PLATFORM"
            outcome.note = "AEP heal is out of MVP scope."
            return outcome
        except HealResolutionBlocked as exc:
            outcome.note = str(exc)
            return outcome

        outcome.actions = actions

        # 3) Deploy (Dynamic Fix Guide §3.1 #5). Mocked in tests.
        if self._deploy_fn is None:
            outcome.status = "HEALED"
            outcome.note = "No deploy_fn supplied; treated as dry-run."
            return outcome

        try:
            deploy_resp = await self._deploy_fn(correlation_id, actions)
        except Exception as exc:  # noqa: BLE001
            outcome.status = "DEPLOY_FAILED"
            outcome.note = f"Deploy failed: {exc}"
            # Mid-deploy undo is test-only (register_rollback_handler). Production
            # closed-loop revert is deferred proof → core.rollback.auto.
            if has_registered_rollback_handlers():
                self._attempt_rollback(actions)
            return outcome

        outcome.deploy_id = str(deploy_resp.get("implementation_id") or deploy_resp.get("deploy_id") or "")
        outcome.status = "HEALED"
        outcome.note = deploy_resp.get("note") or ""
        return outcome

    # ------------------------------------------------------------- verify

    @staticmethod
    def _annotate_regressions(
        result: HealJobResult,
        regressed_meta: List[dict],
    ) -> None:
        if result.proof_report is None:
            return
        for proof_row in result.proof_report.rows:
            if proof_row.status != "PASS":
                for outcome in result.rows:
                    if outcome.row_key == proof_row.row_key:
                        outcome.proof_status = proof_row.status
                        outcome.note = (outcome.note + " | " if outcome.note else "") + (
                            proof_row.note or proof_row.status
                        )
                        break

    # ------------------------------------------------------------- rollback

    def _attempt_rollback(self, actions: List[HealFixAction]) -> None:
        """Best-effort mid-deploy rollback of partially applied Reactor actions.

        This is **not** the production heal→prove→rollback closed loop. Production
        auto-rollback after proof FAIL is owned by deferred proof jobs
        (``core.proof.orchestrator`` + ``core.rollback.auto``). Handlers here are
        only invoked when registered via ``register_rollback_handler`` (tests).
        """
        for action in actions:
            try:
                rollback_action(action)
            except Exception:  # noqa: BLE001
                # swallow — best-effort by design.
                logger.debug(
                    "rollback handler raised for action_type=%s",
                    action.action_type,
                )

    # ------------------------------------------------------------- logging

    def _log_job_step(self, result: HealJobResult) -> None:
        if self._audit_logger is None:
            return
        success = result.all_pass and not any(
            r.status == "DEPLOY_FAILED" for r in result.rows
        )
        reason = None
        if not success:
            failing = [r.row_key for r in result.rows if r.status in {"DEPLOY_FAILED", "BLOCKED"}]
            if failing:
                reason = f"Failing rows: {', '.join(failing)}"
        summary = {
            "job_id": result.job_id,
            "platform": result.platform.value,
            "url": result.url,
            "row_count": len(result.rows),
            "row_profiles": [
                {
                    "row_key": row.row_key,
                    "scenario_id": row.scenario_id,
                    "coarse_bucket": row.coarse_bucket,
                    "proof_driver_key": row.proof_driver_key,
                }
                for row in result.rows
            ],
            "proof_summary": result.proof_report.summary() if result.proof_report else None,
            "score_delta": result.score_delta.total if result.score_delta else 0,
            "negative_control_bleeds": result.negative_control.bleed_filters if result.negative_control else [],
        }
        log_auto_heal_step(
            self._audit_logger,
            url=result.url,
            success=success,
            reason=reason,
            payload_samples=summary,
        )


# ---------------------------------------------------------------------------
# Helpers.
# ---------------------------------------------------------------------------


def _passing_rows(result: HealJobResult) -> List[Dict[str, Any]]:
    """Subset of rows counted as heal-gain for score delta."""
    passing: List[Dict[str, Any]] = []
    if result.proof_report is None:
        return []
    for proof_row in result.proof_report.rows:
        if proof_row.status == "PASS":
            outcome = next((o for o in result.rows if o.row_key == proof_row.row_key), None)
            if outcome is not None:
                passing.append(
                    {
                        "row_key": outcome.row_key,
                        "interaction_filter_key": outcome.interaction_filter_key,
                        "gap_code": outcome.gap_code,
                    }
                )
    return passing


# Step 2.8 — optional architecture §5 alias
LaunchHealOrchestrator = InteractionHealOrchestrator

__all__ = [
    "HealRowRequest",
    "RowOutcome",
    "HealJobResult",
    "InteractionHealOrchestrator",
    "LaunchHealOrchestrator",
    "GAP_MISSING_TRACKING",
    "GAP_NO_BLUEPRINT",
    "GAP_UNCLASSIFIED_ELEMENT",
    "STATUS_SUCCESS",
    "STATUS_FAILURE",
]
