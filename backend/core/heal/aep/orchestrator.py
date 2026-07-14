"""AEP Web SDK heal coordinator — the closed loop.

Sequences the shared heal building blocks for an AEP heal:

    deploy -> runtime-proof -> score-delta -> rollback-on-fail -> log

This is a DEDICATED coordinator rather than the generic ``InteractionHealOrchestrator``
on purpose: the generic orchestrator's proof-row builder is Launch/eVar-shaped (it
hard-codes ``scenario_id=""`` and never sets ``expected_event_type``), so feeding it AEP
rows would mark every AEP row FAIL; and its rollback path has no manifest concept, while
AEP rollback is manifest-driven. So the coordinator owns only the *sequencing* and reuses
every shared piece:

  * planning  — ``aep_heal_plan.build_aep_heal_plan`` / ``aep_fix_action_payload``
  * deploy    — ``aep_heal_setup.run_aep_heal_fix`` (Reactor via a ``TagsClient``)
  * verify    — ``aep_heal_runtime_proof.AepHealRuntimeProof`` + ``proof_rows_from_heal_plan``
  * score     — ``heal_score_delta.compute_score_delta``
  * rollback  — ``aep_heal_setup.run_aep_heal_rollback``

Transport stays mockable end to end: inject a ``MockTagsClient`` (``TAGS_MODE`` defaults to
``mock``) and a fake async ``proof_driver``, so the whole loop is unit-tested with no
browser and no network. A real Playwright ``proof_driver`` (Phase 4) reuses the Edge-beacon
capture pattern from ``cta_tracking_engine`` / ``aep_websdk_audit_engine``.

Status values (``AepHealJobResult.status``):
  * ``NOTHING_TO_HEAL``     — no healable fixes / nothing actually deployed.
  * ``DEPLOY_FAILED``       — the deploy raised (nothing to roll back).
  * ``DEPLOYED_UNVERIFIED`` — deployed, but no event-presence proof applies (Tier-2
                              firing-corrections need a count-based proof — see Phase 1).
  * ``HEALED``              — deployed + every proved row PASS + negative control clean.
  * ``PROOF_FAILED_ROLLED_BACK`` — proof/negative-control failed and the deploy was rolled back.
  * ``PROOF_FAILED``        — proof failed but ``rollback_on_fail=False``.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from core.platform.launch.manifest import new_adobe_deploy_manifest
from core.heal.aep.runtime_proof import (
    FAIL,
    LOW_CONFIDENCE,
    PASS,
    AepHealRuntimeProof,
    AepNegativeControlReport,
    AepProofReport,
    proof_rows_from_heal_plan,
)
from core.heal.aep.setup import run_aep_heal_fix, run_aep_heal_rollback
from core.heal.gap_resolver import GapCode, new_correlation_id
from core.heal.score_delta import ScoreDelta, compute_score_delta

logger = logging.getLogger(__name__)

_VALID_GAP_CODES = {g.value for g in GapCode}

# Default XDM tenant namespace for the heal correlation field when none is resolved (mock/dev).
# Matches the namespace the runtime-proof tests use; a live run resolves the real tenant.
def _default_aep_tenant() -> str:
    """Env-driven tenant namespace (AEP_TENANT, default the demo org's ``_aeppsemea``)."""
    from env_defaults import env_aep_tenant

    return env_aep_tenant()


def _manifest_has_created(manifest: Optional[Dict[str, Any]]) -> bool:
    """True when the deploy manifest recorded any created rule / data element to clean up."""
    created = (manifest or {}).get("created") if isinstance(manifest, dict) else None
    if isinstance(created, list):
        return any(
            isinstance(item, dict)
            and str(item.get("type") or "").strip().lower()
            in {"rule", "rules", "data_element", "data_elements"}
            and str(item.get("id") or "").strip()
            for item in created
        )
    if not isinstance(created, dict):
        return False
    return any(created.get(kind) for kind in ("rules", "data_elements"))


def _gap_code_for_fix(fix: Dict[str, Any]) -> str:
    """The gap code to score a fix by. Prefer the explicit ``gap_code`` carried by a
    resolver-bridge payload; otherwise default by tier (Tier-2 firing corrections map to
    ``duplicate_tracking``, Tier-1 add-rule to ``missing_tracking``)."""
    gap = str(fix.get("gap_code") or "").strip().lower()
    if gap in _VALID_GAP_CODES:
        return gap
    if fix.get("fix_type") == "correct_firing":
        return "duplicate_tracking"
    return "missing_tracking"


def _filter_key_for_fix(fix: Dict[str, Any]) -> Optional[str]:
    return fix.get("interaction_filter_key") or fix.get("recipe_id") or fix.get("scenario_id")


def _fix_index(heal_plan: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Map each fix's proof row_key (scenario_id or recipe_id) -> the fix, so proof results
    can be mapped back to a gap_code / interaction_filter_key for scoring."""
    index: Dict[str, Dict[str, Any]] = {}
    for fix in (heal_plan or {}).get("fixes", []) or []:
        if not isinstance(fix, dict):
            continue
        key = str(fix.get("scenario_id") or fix.get("recipe_id") or "")
        if key:
            index[key] = fix
    return index


@dataclass
class AepHealJobResult:
    job_id: str
    correlation_id: str
    url: str
    property_id: str
    datastream_id: str = ""
    status: str = "PENDING"
    deploy_result: Dict[str, Any] = field(default_factory=dict)
    proof_report: Optional[AepProofReport] = None
    negative_control: Optional[AepNegativeControlReport] = None
    score_delta: Optional[ScoreDelta] = None
    rolled_back: bool = False
    note: str = ""

    @property
    def healed(self) -> bool:
        return self.status == "HEALED"

    def to_dict(self) -> Dict[str, Any]:
        deploy = self.deploy_result or {}
        return {
            "job_id": self.job_id,
            "correlation_id": self.correlation_id,
            "url": self.url,
            "property_id": self.property_id,
            "datastream_id": self.datastream_id,
            "status": self.status,
            "rolled_back": self.rolled_back,
            "note": self.note,
            "deploy": {
                "applied": deploy.get("applied", []),
                "publish_status": deploy.get("publish_status"),
                "mock": deploy.get("mock"),
            },
            "manifest": deploy.get("manifest"),
            "proof": self.proof_report.to_dict() if self.proof_report else None,
            "negative_control": self.negative_control.to_dict() if self.negative_control else None,
            "score_delta": self.score_delta.to_dict() if self.score_delta else None,
        }


class AepHealOrchestrator:
    """Run an AEP Web SDK heal as a closed loop. Inject a ``TagsClient`` (mock by default)
    and, at ``execute`` time, an async ``proof_driver`` (fake in tests / Playwright in prod)."""

    def __init__(
        self,
        tags_client: Any,
        *,
        audit_logger: Any = None,
        proof_runner: Optional[AepHealRuntimeProof] = None,
    ) -> None:
        self.tags_client = tags_client
        self.audit_logger = audit_logger
        self.proof_runner = proof_runner or AepHealRuntimeProof(audit_logger=audit_logger)

    async def execute(
        self,
        *,
        heal_plan: Dict[str, Any],
        url: str,
        property_id: str,
        datastream_id: str = "",
        dataset_id: str = "",
        aep_client: Any = None,
        environment: str = "staging",
        environment_id: str = "",
        tenant: str = "",
        schema_id: str = "",
        schema_version: str = "1.0",
        sandbox_name: str = "",
        proof_driver: Any = None,
        correlation_id: Optional[str] = None,
        rollback_on_fail: bool = True,
        max_attempts: Optional[int] = None,
        retry_delay_s: Optional[float] = None,
        manifest: Optional[Dict[str, Any]] = None,
    ) -> AepHealJobResult:
        correlation_id = correlation_id or new_correlation_id()
        job_id = f"aepheal-{correlation_id}"
        result = AepHealJobResult(
            job_id=job_id,
            correlation_id=correlation_id,
            url=url,
            property_id=property_id,
            datastream_id=datastream_id,
        )

        fixes = (heal_plan or {}).get("fixes") or []
        if not fixes:
            result.status = "NOTHING_TO_HEAL"
            result.note = "Heal plan contained no healable fixes."
            self._log(result)
            return result

        # 1) Deploy -------------------------------------------------------------
        if manifest is None:
            manifest = new_adobe_deploy_manifest(
                scenario_ids=list((heal_plan or {}).get("scenario_ids") or []),
                property_id=property_id,
            )
        try:
            deploy_result = await run_aep_heal_fix(
                self.tags_client,
                heal_plan=heal_plan,
                manifest=manifest,
                property_id=property_id,
                datastream_id=datastream_id,
                dataset_id=dataset_id,
                aep_client=aep_client,
                environment=environment,
                environment_id=environment_id,
                correlation_id=correlation_id,
                tenant=tenant or _default_aep_tenant(),
                schema_id=schema_id,
                schema_version=schema_version,
                sandbox_name=sandbox_name,
            )
        except Exception as exc:
            # A mid-deploy failure (e.g. the rule was created but publish 4xx'd) leaves the
            # manifest carrying already-created resources — run_aep_heal_fix mutates it in place.
            # Clean those up so a failed attempt never leaves orphans on the property (this bit
            # the live campaign: runs where create succeeded but publish failed needed manual
            # cleanup by name). Rollback is best-effort and never masks the original error.
            result.status = "DEPLOY_FAILED"
            result.note = f"AEP heal deploy failed: {exc}"
            logger.warning("AEP heal deploy failed: %s", exc)
            if _manifest_has_created(manifest):
                logger.warning(
                    "AEP heal deploy failed after creating resources; cleaning up partial deploy."
                )
                await self._rollback(
                    manifest,
                    property_id=property_id,
                    environment=environment,
                    environment_id=environment_id,
                )
                result.rolled_back = True
                result.note += " (partial deploy cleaned up)"
            self._log(result)
            return result

        result.deploy_result = deploy_result
        if not deploy_result.get("applied"):
            result.status = "NOTHING_TO_HEAL"
            result.note = "Deploy applied no fixes (all scenarios skipped)."
            self._log(result)
            return result

        # 2) Runtime proof -------------------------------------------------------
        proof_rows = proof_rows_from_heal_plan(heal_plan)
        if not proof_rows:
            # Only Tier-2 firing-corrections were deployed; event-presence proof doesn't apply.
            result.status = "DEPLOYED_UNVERIFIED"
            result.note = (
                "Deployed firing-correction(s) only; runtime event-presence proof not "
                "applicable (needs a count-based proof)."
            )
            self._log(result)
            return result

        # Production may deploy without an inline proof driver (opt-in via HealOrchestrator
        # run_proof / AepProofDriver, or pass proof_driver for the closed loop).
        if proof_driver is None or not str(url or "").strip():
            result.status = "DEPLOYED_UNVERIFIED"
            result.note = (
                "Deployed successfully; runtime proof skipped (no proof_driver or url)."
            )
            self._log(result)
            return result

        result.proof_report = await self.proof_runner.run(
            proof_rows,
            url=url,
            correlation_id=correlation_id,
            driver=proof_driver,
            max_attempts=max_attempts,
            retry_delay_s=retry_delay_s,
        )
        result.negative_control = await self.proof_runner.run_negative_control(
            proof_rows,
            url=url,
            correlation_id=correlation_id,
            driver=proof_driver,
        )

        # 3) Score delta ---------------------------------------------------------
        result.score_delta = self._score(heal_plan, result.proof_report)

        # 4) Rollback on failure / finalize -------------------------------------
        proof_ok = result.proof_report.all_pass and result.negative_control.ok
        if proof_ok:
            result.status = "HEALED"
        elif rollback_on_fail:
            await self._rollback(
                deploy_result.get("manifest", manifest),
                property_id=property_id,
                environment=environment,
                environment_id=environment_id,
            )
            result.rolled_back = True
            result.status = "PROOF_FAILED_ROLLED_BACK"
            result.note = self._failure_note(result)
        else:
            result.status = "PROOF_FAILED"
            result.note = self._failure_note(result)

        self._log(result)
        return result

    # ------------------------------------------------------------------ #
    def _score(self, heal_plan: Dict[str, Any], proof_report: AepProofReport) -> ScoreDelta:
        index = _fix_index(heal_plan)
        healed_rows: List[Dict[str, Any]] = []
        regressed_rows: List[Dict[str, Any]] = []
        for row in proof_report.rows:
            fix = index.get(str(row.row_key)) or {}
            score_row = {
                "row_key": row.row_key,
                "gap_code": _gap_code_for_fix(fix),
                "interaction_filter_key": _filter_key_for_fix(fix) or row.interaction_filter_key,
            }
            if row.status == PASS:
                healed_rows.append(score_row)
            elif row.status in (FAIL, LOW_CONFIDENCE):
                regressed_rows.append(score_row)
        return compute_score_delta(healed_rows=healed_rows, regressed_rows=regressed_rows)

    async def _rollback(
        self, manifest: Dict[str, Any], *, property_id: str, environment: str,
        environment_id: str = "",
    ) -> None:
        try:
            await run_aep_heal_rollback(
                self.tags_client,
                manifest=manifest,
                property_id=property_id,
                environment=environment,
                environment_id=environment_id,
            )
        except Exception as exc:  # rollback is best-effort; never mask the original failure
            logger.warning("AEP heal rollback failed: %s", exc)

    @staticmethod
    def _failure_note(result: AepHealJobResult) -> str:
        parts = []
        if result.proof_report and not result.proof_report.all_pass:
            parts.append(f"proof {result.proof_report.summary()}")
        if result.negative_control and not result.negative_control.ok:
            parts.append(f"bleed into {result.negative_control.bleed_filters}")
        return "AEP heal verification failed: " + "; ".join(parts) if parts else "AEP heal verification failed."

    def _log(self, result: AepHealJobResult) -> None:
        logger_obj = self.audit_logger
        if logger_obj is None:
            return
        try:
            payload = result.to_dict()
            if hasattr(logger_obj, "log_auto_heal_step"):
                logger_obj.log_auto_heal_step("aep_heal_job", payload)
            elif callable(logger_obj):
                logger_obj("aep_heal_job", payload)
        except Exception as exc:  # logging must never break a heal
            logger.debug("AEP heal job logging failed: %s", exc)
