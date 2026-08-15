"""AEP heal executor — wraps AepHealOrchestrator (Step 2.5 / 3.3).

Production routes call HealOrchestrator → this executor (no controller
``legacy_execute``). When ``config_id`` + credentials are present, deploy
goes through ``execute_implementation`` (progress UI + DB persistence),
then optional ``AepProofDriver`` when ``run_proof`` / ``auto_verify`` is set.

Unit / closed-loop callers inject ``tags_client`` + ``heal_plan`` and run
``AepHealOrchestrator`` directly.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from core.heal.aep.orchestrator import AepHealJobResult, AepHealOrchestrator

logger = logging.getLogger(__name__)


def _to_dict(obj: Any) -> Any:
    if obj is None:
        return None
    if is_dataclass(obj) and not isinstance(obj, type):
        return {k: _to_dict(v) for k, v in asdict(obj).items()}
    if isinstance(obj, list):
        return [_to_dict(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _to_dict(v) for k, v in obj.items()}
    return obj


def _job_result_to_dict(result: "AepHealJobResult") -> Dict[str, Any]:
    out = result.to_dict()
    out["platform"] = "aep_websdk"
    return out


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError(
        "AepHealExecutor.execute() cannot be called from a running event loop; "
        "use await execute_async(...) instead"
    )


def _wants_production_deploy(cfg: Dict[str, Any]) -> bool:
    """True when the trigger route supplied a live config + credentials."""
    if cfg.get("use_closed_loop"):
        return False
    if cfg.get("tags_client") is not None and not cfg.get("use_production_deploy"):
        return False
    if not cfg.get("config_id"):
        return False
    return (
        cfg.get("credentials") is not None
        or cfg.get("implementation_request") is not None
        or isinstance(cfg.get("xdr_config"), dict)
    )


def _load_completion_details(config_id: int) -> Dict[str, Any]:
    from database import DatabaseSessionManager
    from models import AutotagConfigureDB

    with DatabaseSessionManager() as db:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            return {}
        raw = config.completion_details
        if isinstance(raw, dict):
            return dict(raw)
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
                return dict(parsed) if isinstance(parsed, dict) else {}
            except json.JSONDecodeError:
                return {}
        return {}


def _should_run_inline_proof(cfg: Dict[str, Any]) -> bool:
    if cfg.get("skip_proof") is True:
        return False
    if cfg.get("run_proof") is True or cfg.get("auto_verify") is True:
        return True
    heal_ctx = cfg.get("heal_context") if isinstance(cfg.get("heal_context"), dict) else {}
    return bool(heal_ctx.get("auto_verify") or heal_ctx.get("run_proof"))


class AepHealExecutor:
    """IHealExecutor concrete for AEP Web SDK — production + closed-loop paths."""

    def __init__(
        self,
        orchestrator: Optional["AepHealOrchestrator"] = None,
        *,
        tags_client: Any = None,
        audit_logger: Any = None,
    ) -> None:
        self._orchestrator = orchestrator
        self._tags_client = tags_client
        self._audit_logger = audit_logger

    def _get_orchestrator(self, config: Any) -> "AepHealOrchestrator":
        from core.heal.aep.orchestrator import AepHealOrchestrator

        if self._orchestrator is not None:
            return self._orchestrator
        if isinstance(config, dict) and config.get("orchestrator") is not None:
            return config["orchestrator"]
        tags_client = None
        if isinstance(config, dict):
            tags_client = config.get("tags_client") or self._tags_client
        else:
            tags_client = self._tags_client
        if tags_client is None:
            from core.platform.aep_websdk.tags_client import get_tags_client

            tags_client = get_tags_client()
        return AepHealOrchestrator(
            tags_client,
            audit_logger=(
                config.get("audit_logger") if isinstance(config, dict) else None
            )
            or self._audit_logger,
        )

    def execute(self, heal_rows: list, config: Any) -> dict:
        if isinstance(config, dict) and config.get("_precomputed_result") is not None:
            return dict(config["_precomputed_result"])
        return _run_coro(self.execute_async(heal_rows, config))

    async def execute_async(self, heal_rows: list, config: Any) -> dict:
        cfg = config if isinstance(config, dict) else {}
        if _wants_production_deploy(cfg):
            return await self._execute_production(heal_rows, cfg)
        return await self._execute_closed_loop(heal_rows, cfg)

    async def _execute_production(self, heal_rows: list, cfg: Dict[str, Any]) -> dict:
        """Deploy via execute_implementation (UI progress + DB), optional AepProofDriver."""
        from core.deploy.cancellation import ImplementationCancellationRequested
        from core.deploy.orchestrator import ImplementationRequest, execute_implementation
        from core.heal.manifest import finalize_manifest_for_storage
        from core.governance.activity_log import log_activity_for_actor
        from database import DatabaseSessionManager

        implementation_id = str(cfg.get("implementation_id") or "").strip()
        config_id = int(cfg["config_id"])
        heal_context = dict(cfg.get("heal_context") or {})
        if heal_rows and not heal_context.get("heal_rows"):
            heal_context["heal_rows"] = list(heal_rows)

        impl_req = cfg.get("implementation_request")
        if impl_req is None:
            xdr_config = dict(cfg.get("xdr_config") or {})
            if "aep_websdk_heal" not in xdr_config:
                xdr_config["aep_websdk_heal"] = "aep web sdk heal"
            impl_req = ImplementationRequest(
                credentials=cfg["credentials"],
                xdr_config=xdr_config,
                report_suite_dev="",
                report_suite_staging="",
                report_suite_prod="",
                heal_context=heal_context,
                existing_property_id=str(
                    cfg.get("property_id") or cfg.get("existing_property_id") or ""
                ).strip()
                or None,
                healed_by_email=str(cfg.get("actor_email") or cfg.get("healed_by_email") or "").strip()
                or None,
                healed_by_user_id=cfg.get("actor_user_id") or cfg.get("healed_by_user_id"),
            )

        try:
            await execute_implementation(implementation_id, impl_req, config_id)
        except ImplementationCancellationRequested:
            logger.info("AEP Auto Heal %s cancelled for config %s", implementation_id, config_id)
            return {
                "status": "cancelled",
                "platform": "aep_websdk",
                "flow": "aep_websdk_heal",
                "implementation_id": implementation_id,
                "config_id": config_id,
                "message": "Auto Heal was cancelled before publishing.",
            }
        except Exception:
            original_audit_id = heal_context.get("original_audit_id")
            if original_audit_id:
                try:
                    from core.audit.workflow_timing import complete_auto_heal_stage

                    complete_auto_heal_stage(
                        int(original_audit_id),
                        success=False,
                        implementation_id=implementation_id,
                    )
                except Exception as timing_exc:
                    logger.debug(
                        "AEP heal workflow timing failure update failed: %s", timing_exc
                    )
            raise

        original_audit_id = heal_context.get("original_audit_id")
        if original_audit_id:
            try:
                from core.audit.workflow_timing import complete_auto_heal_stage

                complete_auto_heal_stage(
                    int(original_audit_id),
                    success=True,
                    implementation_id=implementation_id,
                )
            except Exception as exc:
                logger.debug("AEP heal workflow timing update failed: %s", exc)

        completion = _load_completion_details(config_id)
        manifest = completion.get("aep_heal_manifest")
        if not isinstance(manifest, dict):
            manifest = {}

        from core.heal.aep.proof_policy import aep_deferred_proof_enabled

        proof_requested = bool(
            heal_context.get("proof_requested") or heal_context.get("auto_verify")
        )
        deferred_proof = aep_deferred_proof_enabled(proof_requested=proof_requested)
        proof_job_id = None
        if deferred_proof:
            from core.proof.adapters import maybe_schedule_deferred_aep_proof

            project_details = dict(cfg.get("xdr_config") or {})
            proof_job_id = maybe_schedule_deferred_aep_proof(
                implementation_id=implementation_id,
                config_id=config_id,
                project_id=int(cfg.get("project_id") or 0),
                heal_context=heal_context,
                completion=completion,
                project_details=project_details,
            )

        completion_status = str(completion.get("verification_status") or "").upper()
        if completion_status == "VERIFYING" or proof_job_id:
            manifest_status = "verifying"
        elif completion_status == "VERIFIED":
            manifest_status = "verified"
        elif deferred_proof or proof_requested:
            manifest_status = "published_unverified"
        else:
            manifest_status = "published_unverified"

        manifest = finalize_manifest_for_storage(
            manifest,
            platform="aep_websdk",
            heal_id=manifest.get("heal_id") or implementation_id,
            project_id=cfg.get("project_id"),
            actor_user_id=cfg.get("actor_user_id"),
            status=manifest_status,
        )

        out: Dict[str, Any] = {
            "status": "completed",
            "platform": "aep_websdk",
            "flow": "aep_websdk_heal",
            "implementation_id": implementation_id,
            "config_id": config_id,
            "manifest": manifest,
            "completion_details": completion,
            "heal_plan": completion.get("heal_plan") or cfg.get("heal_plan"),
            "correlation_id": completion.get("correlation_id"),
            "url": completion.get("heal_url")
            or cfg.get("url")
            or cfg.get("heal_url")
            or "",
        }
        if proof_job_id:
            out["proof_job_id"] = proof_job_id
            out["verification_status"] = "VERIFYING"
        elif proof_requested:
            out["verification_status"] = "PUBLISHED_UNVERIFIED"
            out["proof_skip_reason"] = "proof_not_scheduled"

        # Inline prove only for explicit opt-in (tests / non-production). Production
        # triggers keep skip_proof=True and use deferred proof jobs.
        if not deferred_proof and _should_run_inline_proof(cfg):
            from core.proof.adapters import build_aep_proof_request
            from core.proof.orchestrator import run_proof
            from core.proof.persistence import InMemoryProofStore

            req = build_aep_proof_request(
                implementation_id=implementation_id,
                config_id=config_id,
                project_id=int(cfg.get("project_id") or 0),
                heal_context=heal_context,
                completion=completion,
                project_details=dict(cfg.get("xdr_config") or {}),
                rollback_on_fail=bool(cfg.get("rollback_on_fail")),
            )
            if cfg.get("page_factory") is not None and isinstance(req.expected_contract, dict):
                req.expected_contract = {
                    **req.expected_contract,
                    "page_factory": cfg["page_factory"],
                }
            proof_result_obj = await run_proof(
                req,
                store=InMemoryProofStore(),
                rollback_fn=None if not cfg.get("rollback_on_fail") else None,
            )
            out["proof"] = (
                proof_result_obj.driver_result
                if isinstance(proof_result_obj.driver_result, dict)
                else {"status": proof_result_obj.verification_status}
            )
            out["verification_status"] = proof_result_obj.verification_status
            out["rolled_back"] = bool(proof_result_obj.rolled_back)
            if proof_result_obj.rolled_back:
                out["status"] = "PROOF_FAILED_ROLLED_BACK"

        if not cfg.get("skip_activity_log"):
            try:
                with DatabaseSessionManager() as db:
                    log_activity_for_actor(
                        db,
                        actor_user_id=cfg.get("actor_user_id"),
                        actor_email=cfg.get("actor_email"),
                        category="deploy",
                        action="AEP_HEAL_COMPLETE",
                        description=(
                            f"Completed AEP Web SDK Auto-Heal for project "
                            f"{cfg.get('project_id') or config_id}"
                        ),
                        details={
                            "project_id": cfg.get("project_id"),
                            "config_id": config_id,
                            "implementation_id": implementation_id,
                            "platform": "aep_websdk",
                            "status": out.get("status"),
                        },
                    )
            except Exception as exc:
                logger.debug("AEP heal activity log failed: %s", exc)

        return out

    async def _execute_closed_loop(self, heal_rows: list, cfg: Dict[str, Any]) -> dict:
        heal_plan = cfg.get("heal_plan")
        if heal_plan is None and heal_rows:
            heal_plan = {"fixes": list(heal_rows), "scenario_ids": []}
        if not isinstance(heal_plan, dict):
            return {
                "status": "NOTHING_TO_HEAL",
                "note": "missing heal_plan",
                "platform": "aep_websdk",
            }

        # Outer HealOrchestrator may stash a generic plan without ``fixes`` — rebuild.
        if not (heal_plan.get("fixes") or []) and (
            cfg.get("heal_context") or cfg.get("xdr_config")
        ):
            from core.heal.aep.plan import build_aep_heal_plan

            heal_plan = build_aep_heal_plan(
                cfg.get("xdr_config"),
                cfg.get("heal_context") or {},
            )
            from core.heal.aep.tier2_policy import apply_aep_tier2_gate

            heal_plan = apply_aep_tier2_gate(heal_plan)

        heal_ctx = cfg.get("heal_context") if isinstance(cfg.get("heal_context"), dict) else {}
        # Only use an explicitly injected proof_driver here. Live Playwright proof must
        # not run inline after deploy (propagation false-FAIL → bad rollback).
        orch = self._get_orchestrator(cfg)
        result = await orch.execute(
            heal_plan=heal_plan,
            url=str(cfg.get("url") or cfg.get("heal_url") or heal_ctx.get("url") or ""),
            property_id=str(
                cfg.get("property_id")
                or cfg.get("existing_property_id")
                or heal_ctx.get("property_id")
                or ""
            ),
            datastream_id=str(
                cfg.get("datastream_id") or heal_ctx.get("datastream_id") or ""
            ),
            dataset_id=str(
                cfg.get("dataset_id") or heal_ctx.get("aep_dataset_id") or ""
            ),
            aep_client=cfg.get("aep_client"),
            environment=str(
                cfg.get("environment")
                or heal_ctx.get("publish_environment")
                or "staging"
            ),
            environment_id=str(
                cfg.get("environment_id")
                or heal_ctx.get("publish_environment_id")
                or ""
            ),
            tenant=str(cfg.get("tenant") or heal_ctx.get("aep_tenant") or ""),
            schema_id=str(cfg.get("schema_id") or heal_ctx.get("aep_schema_id") or ""),
            schema_version=str(
                cfg.get("schema_version") or heal_ctx.get("aep_schema_version") or "1.0"
            ),
            sandbox_name=str(
                cfg.get("sandbox_name") or heal_ctx.get("aep_sandbox_name") or ""
            ),
            proof_driver=cfg.get("proof_driver"),
            correlation_id=cfg.get("correlation_id"),
            rollback_on_fail=bool(cfg.get("rollback_on_fail", True)),
            max_attempts=cfg.get("max_attempts"),
            retry_delay_s=cfg.get("retry_delay_s"),
            manifest=cfg.get("manifest"),
        )
        out = _job_result_to_dict(result)
        from core.heal.manifest import finalize_manifest_for_storage

        raw_manifest = out.get("manifest") or cfg.get("manifest") or {}
        out["manifest"] = finalize_manifest_for_storage(
            raw_manifest if isinstance(raw_manifest, dict) else {},
            platform="aep_websdk",
            heal_id=cfg.get("heal_id") or out.get("job_id") or cfg.get("correlation_id"),
            project_id=cfg.get("project_id"),
            audit_session_id=cfg.get("audit_session_id"),
            actor_user_id=cfg.get("actor_user_id"),
            status=str(out.get("status") or "verified"),
        )
        return out
