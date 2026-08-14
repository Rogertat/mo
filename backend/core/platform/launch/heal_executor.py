"""Launch heal executor — wraps InteractionHealOrchestrator (Step 2.3 / 2.6).

Production routes call HealOrchestrator → this executor (no controller
``legacy_execute``). When ``config_id`` + ``implementation_request`` (or
credentials) are present, deploy goes through ``execute_implementation``
with Launch post-heal DB/manifest/activity updates.

Unit / closed-loop callers inject an orchestrator (or supply HealRowRequest
rows) and run ``InteractionHealOrchestrator`` directly.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, Optional, TYPE_CHECKING

from core.deploy.cancellation import ImplementationCancellationRequested

if TYPE_CHECKING:
    from core.heal.launch.orchestrator.interaction_heal_orchestrator import (
        HealJobResult,
        InteractionHealOrchestrator,
    )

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
    if hasattr(obj, "value") and not isinstance(obj, (str, bytes, int, float, bool)):
        try:
            return obj.value
        except Exception:  # noqa: BLE001
            return str(obj)
    return obj


def _heal_job_result_to_dict(result: "HealJobResult") -> Dict[str, Any]:
    return {
        "job_id": result.job_id,
        "correlation_id": result.correlation_id,
        "url": result.url,
        "platform": getattr(result.platform, "value", str(result.platform)),
        "rows": _to_dict(result.rows),
        "proof_report": _to_dict(result.proof_report),
        "negative_control": _to_dict(result.negative_control),
        "score_delta": _to_dict(result.score_delta),
        "status": "verified" if result.all_pass else "failed",
        "all_pass": result.all_pass,
    }


def _coerce_rows(heal_rows: list) -> list:
    from core.heal.launch.orchestrator.interaction_heal_orchestrator import HealRowRequest

    out = []
    for row in heal_rows or []:
        if isinstance(row, HealRowRequest):
            out.append(row)
            continue
        if not isinstance(row, dict):
            raise TypeError(f"heal_rows items must be HealRowRequest or dict, got {type(row)}")
        out.append(
            HealRowRequest(
                row_key=str(row.get("row_key") or ""),
                scenario_id=str(row.get("scenario_id") or ""),
                interaction_filter_key=row.get("interaction_filter_key"),
                gap_code=str(row.get("gap_code") or ""),
                source_url=str(row.get("source_url") or row.get("url") or ""),
                expected_contract=row["expected_contract"],
                element_context=dict(row.get("element_context") or {}),
            )
        )
    return out


def _resolve_platform(config: Any):
    from core.heal.launch.core.gap_resolver import Platform

    raw = "launch"
    if isinstance(config, dict):
        raw = str(config.get("platform") or config.get("audit_type") or "launch")
    elif hasattr(config, "platform"):
        raw = str(getattr(config, "platform") or "launch")
    text = raw.strip().lower()
    if text in {"gtm", "ga4"}:
        return Platform.GTM
    if text in {"aep", "aep_websdk", "websdk"}:
        return Platform.AEP
    return Platform.LAUNCH


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError(
        "LaunchHealExecutor.execute() cannot be called from a running event loop; "
        "use await execute_async(...) instead"
    )


def _wants_production_deploy(cfg: Dict[str, Any]) -> bool:
    """True when the trigger route supplied a live config + implementation request."""
    if cfg.get("use_closed_loop"):
        return False
    if cfg.get("orchestrator") is not None and not cfg.get("use_production_deploy"):
        return False
    if not cfg.get("config_id"):
        return False
    return (
        cfg.get("implementation_request") is not None
        or cfg.get("credentials") is not None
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


class LaunchHealExecutor:
    """IHealExecutor concrete for Adobe Launch — production + closed-loop paths."""

    def __init__(
        self,
        orchestrator: Optional["InteractionHealOrchestrator"] = None,
        **orchestrator_kwargs: Any,
    ) -> None:
        self._orchestrator = orchestrator
        self._orchestrator_kwargs = orchestrator_kwargs

    def _get_orchestrator(self, config: Any) -> "InteractionHealOrchestrator":
        from core.heal.launch.orchestrator.interaction_heal_orchestrator import (
            InteractionHealOrchestrator,
        )

        if self._orchestrator is not None:
            return self._orchestrator
        if isinstance(config, dict) and config.get("orchestrator") is not None:
            return config["orchestrator"]
        return InteractionHealOrchestrator(**self._orchestrator_kwargs)

    def execute(self, heal_rows: list, config: Any) -> dict:
        if isinstance(config, dict) and config.get("_precomputed_result") is not None:
            raw = config["_precomputed_result"]
            if hasattr(raw, "job_id"):
                return _heal_job_result_to_dict(raw)
            return dict(raw) if isinstance(raw, dict) else {"status": "completed", "result": raw}
        return _run_coro(self.execute_async(heal_rows, config))

    async def execute_async(self, heal_rows: list, config: Any) -> dict:
        cfg = config if isinstance(config, dict) else {}
        if _wants_production_deploy(cfg):
            return await self._execute_production(heal_rows, cfg)
        return await self._execute_closed_loop(heal_rows, cfg)

    async def _execute_production(self, heal_rows: list, cfg: Dict[str, Any]) -> dict:
        """Deploy via execute_implementation + Launch post-heal DB updates."""
        from core.deploy.orchestrator import ImplementationRequest, execute_implementation
        from core.governance.activity_log import log_activity_for_actor
        from core.heal.launch.core.history import (
            append_adobe_heal_history,
            build_heal_manifest_from_completion,
            load_adobe_manifest_from_config,
            materialize_adobe_heal_manifest_from_completion,
        )
        from core.heal.manifest import finalize_manifest_for_storage
        from database import DatabaseSessionManager
        from models import AutotagConfigureDB

        implementation_id = str(cfg.get("implementation_id") or "").strip()
        config_id = int(cfg["config_id"])
        actor_user_id = cfg.get("actor_user_id")
        actor_email = cfg.get("actor_email")
        project_id = cfg.get("project_id")
        heal_context = dict(cfg.get("heal_context") or {})
        if heal_rows and not heal_context.get("heal_rows"):
            heal_context["heal_rows"] = list(heal_rows)

        impl_req = cfg.get("implementation_request")
        if impl_req is None:
            impl_req = ImplementationRequest(
                credentials=cfg["credentials"],
                xdr_config=dict(cfg.get("xdr_config") or {}),
                report_suite_dev=str(cfg.get("report_suite_dev") or ""),
                report_suite_staging=str(cfg.get("report_suite_staging") or ""),
                report_suite_prod=str(cfg.get("report_suite_prod") or ""),
                heal_context=heal_context,
                existing_property_id=str(
                    cfg.get("property_id") or cfg.get("existing_property_id") or ""
                ).strip()
                or None,
                healed_by_email=str(cfg.get("actor_email") or cfg.get("healed_by_email") or "").strip()
                or None,
                healed_by_user_id=cfg.get("actor_user_id") or cfg.get("healed_by_user_id"),
            )

        # Prefer heal_context on the request when the controller already built it.
        req_heal_context = getattr(impl_req, "heal_context", None) or {}
        if isinstance(req_heal_context, dict) and req_heal_context:
            heal_context = {**heal_context, **req_heal_context}
        original_audit_id = heal_context.get("original_audit_id")
        launch_property_id = str(
            getattr(impl_req, "existing_property_id", None)
            or cfg.get("property_id")
            or cfg.get("existing_property_id")
            or ""
        ).strip()

        out: Dict[str, Any] = {
            "status": "completed",
            "platform": "launch",
            "flow": "adobe_launch_heal",
            "implementation_id": implementation_id,
            "config_id": config_id,
        }

        try:
            await execute_implementation(implementation_id, impl_req, config_id)

            if heal_context:
                with DatabaseSessionManager() as db:
                    config = db.get(AutotagConfigureDB, config_id)
                    if config and not load_adobe_manifest_from_config(config, implementation_id):
                        materialized = materialize_adobe_heal_manifest_from_completion(
                            config, implementation_id
                        )
                        if materialized:
                            append_adobe_heal_history(
                                config,
                                implementation_id,
                                materialized,
                                actor_email=actor_email,
                                actor_user_id=actor_user_id,
                            )
                            db.add(config)
                        else:
                            raw_completion = config.completion_details
                            if isinstance(raw_completion, dict):
                                completion = raw_completion
                            elif isinstance(raw_completion, str):
                                try:
                                    completion = json.loads(raw_completion)
                                except json.JSONDecodeError:
                                    completion = {}
                            else:
                                completion = {}
                            if completion:
                                heal_manifest = build_heal_manifest_from_completion(
                                    heal_context=heal_context,
                                    completion_details=completion,
                                    property_id=str(completion.get("property_id") or "").strip()
                                    or None,
                                    healed_by_email=actor_email,
                                    healed_by_user_id=actor_user_id,
                                )
                                append_adobe_heal_history(
                                    config,
                                    implementation_id,
                                    heal_manifest,
                                    actor_email=actor_email,
                                    actor_user_id=actor_user_id,
                                )
                                db.add(config)

            logger.info(
                "Implementation %s completed successfully for config %s",
                implementation_id,
                config_id,
            )

            # Always log platform completion (matches prior controller helper).
            # HealOrchestrator skip_activity_log only suppresses HEAL_ORCHESTRATOR.
            with DatabaseSessionManager() as db:
                log_activity_for_actor(
                    db,
                    actor_user_id=actor_user_id,
                    actor_email=actor_email,
                    category="deploy",
                    action="ADOBE_HEAL_COMPLETE" if heal_context else "ADOBE_DEPLOY_COMPLETE",
                    description=(
                        f"Completed Adobe Launch Auto-Heal for project {project_id or config_id}"
                        if heal_context
                        else f"Completed Adobe deploy for project {project_id or config_id}"
                    ),
                    details={
                        "project_id": project_id,
                        "config_id": config_id,
                        "implementation_id": implementation_id,
                        "platform": "adobe_launch" if heal_context else "adobe",
                    },
                )

            if original_audit_id:
                from core.audit.workflow_timing import complete_auto_heal_stage

                complete_auto_heal_stage(
                    int(original_audit_id),
                    success=True,
                    implementation_id=implementation_id,
                )

            if original_audit_id:
                from core.audit.workflow_timing import complete_auto_heal_stage

                complete_auto_heal_stage(
                    int(original_audit_id),
                    success=True,
                    implementation_id=implementation_id,
                )

            library_build_skipped = False
            with DatabaseSessionManager() as db:
                config = db.get(AutotagConfigureDB, config_id)
                completion_details = (
                    getattr(config, "completion_details", None) if config else None
                )
                if isinstance(completion_details, str):
                    try:
                        completion_details = json.loads(completion_details)
                    except json.JSONDecodeError:
                        completion_details = {}
                if isinstance(completion_details, dict):
                    library_build = completion_details.get("library_build") or {}
                    if isinstance(library_build, dict):
                        library_build_skipped = bool(library_build.get("skipped"))

            from core.heal.launch.proof_policy import launch_deferred_proof_enabled

            proof_requested = bool(
                heal_context.get("proof_requested") or heal_context.get("auto_verify")
            )
            deferred_proof = launch_deferred_proof_enabled(proof_requested=proof_requested)
            proof_job_id = None
            if deferred_proof:
                from core.proof.adapters import maybe_schedule_deferred_launch_proof
                from core.heal.lifecycle_log import log_heal_lifecycle

                completion_for_proof = _load_completion_details(config_id)
                proof_job_id = maybe_schedule_deferred_launch_proof(
                    implementation_id=implementation_id,
                    config_id=config_id,
                    project_id=int(project_id or 0),
                    heal_context=heal_context,
                    heal_rows=list(heal_rows or heal_context.get("heal_rows") or []),
                    completion=completion_for_proof,
                    library_build_skipped=library_build_skipped,
                )
                if proof_job_id:
                    out["proof_job_id"] = proof_job_id
                    out["verification_status"] = "VERIFYING"
                    log_heal_lifecycle(
                        "proof_scheduled",
                        platform="launch",
                        config_id=config_id,
                        project_id=project_id,
                        implementation_id=implementation_id,
                        scenario_ids=list(heal_context.get("scenario_ids") or []),
                        verification_status="VERIFYING",
                        extra={"proof_job_id": proof_job_id},
                    )
                elif proof_requested:
                    out["verification_status"] = "PUBLISHED_UNVERIFIED"
                    out["proof_skip_reason"] = "proof_not_scheduled"
                    log_heal_lifecycle(
                        "proof_not_scheduled",
                        platform="launch",
                        config_id=config_id,
                        project_id=project_id,
                        implementation_id=implementation_id,
                        verification_status="PUBLISHED_UNVERIFIED",
                        extra={"reason": "proof_not_scheduled"},
                    )

            elif proof_requested:
                # Production contract: deferred proof owns prove. Do not imply verifying
                # via the legacy inline auto-verify path when env flags block scheduling.
                out["verification_status"] = "PUBLISHED_UNVERIFIED"
                out["proof_skip_reason"] = "proof_not_scheduled"
                from core.heal.lifecycle_log import log_heal_lifecycle

                log_heal_lifecycle(
                    "proof_not_scheduled",
                    platform="launch",
                    config_id=config_id,
                    project_id=project_id,
                    implementation_id=implementation_id,
                    verification_status="PUBLISHED_UNVERIFIED",
                    extra={"reason": "deferred_proof_disabled"},
                )
            elif heal_context.get("run_inline_proof"):
                try:
                    from core.heal.launch.core.runtime_proof import run_post_heal_auto_verify

                    scoped_project_data = heal_context.get("scoped_project_data")
                    if not isinstance(scoped_project_data, dict):
                        xdr = getattr(impl_req, "xdr_config", None)
                        scoped_project_data = xdr if isinstance(xdr, dict) else {}
                    verify_context = {
                        **heal_context,
                        "project_id": project_id,
                    }
                    proof_result = await run_post_heal_auto_verify(
                        scoped_project_data,
                        verify_context,
                        library_build_skipped=library_build_skipped,
                    )
                    out["proof"] = proof_result
                    logger.info(
                        "Inline proof after heal %s: skipped=%s rows=%s",
                        implementation_id,
                        proof_result.get("skipped"),
                        len(proof_result.get("row_results") or {}),
                    )
                except Exception as verify_error:
                    logger.warning(
                        "Inline proof after heal %s failed: %s",
                        implementation_id,
                        verify_error,
                        exc_info=True,
                    )

            completion = _load_completion_details(config_id)
            manifest = None
            with DatabaseSessionManager() as db:
                config = db.get(AutotagConfigureDB, config_id)
                if config:
                    manifest = load_adobe_manifest_from_config(config, implementation_id)
            if not isinstance(manifest, dict):
                manifest = completion.get("heal_manifest") if isinstance(completion, dict) else {}
            if not isinstance(manifest, dict):
                manifest = {}

            completion_status = str(completion.get("verification_status") or "").upper()
            if completion_status == "VERIFYING" or proof_job_id:
                manifest_status = "verifying"
            elif completion_status == "VERIFIED":
                manifest_status = "verified"
            elif completion_status == "PROOF_FAILED":
                manifest_status = "failed"
            elif completion_status == "PROOF_INCONCLUSIVE":
                manifest_status = "inconclusive"
            elif deferred_proof or proof_requested:
                manifest_status = "published_unverified"
            else:
                manifest_status = "published_unverified"

            out["manifest"] = finalize_manifest_for_storage(
                manifest,
                platform="launch",
                heal_id=manifest.get("heal_id") or implementation_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                status=manifest_status,
            )
            out["completion_details"] = completion
            out["heal_plan"] = cfg.get("heal_plan") or completion.get("heal_plan")

        except ImplementationCancellationRequested:
            out["status"] = "cancelled"
            out["message"] = "Auto Heal was cancelled before publishing."
            logger.info(
                "Adobe Auto Heal %s cancelled for config %s",
                implementation_id,
                config_id,
            )
        except Exception as e:
            # str(HTTPException) is empty; surface the structured detail so the
            # blocked-deploy reason (e.g. trigger_mode blockers) reaches logs/UI.
            error_text = str(e) or repr(e)
            detail = getattr(e, "detail", None)
            if detail is not None:
                error_text = f"{type(e).__name__}: {detail}"
            out["status"] = "failed"
            out["error"] = error_text
            if original_audit_id:
                try:
                    from core.audit.workflow_timing import complete_auto_heal_stage

                    complete_auto_heal_stage(
                        int(original_audit_id),
                        success=False,
                        implementation_id=implementation_id,
                    )
                except Exception as timing_error:
                    logger.warning(
                        "Failed to record Auto-Heal timing failure for audit_id=%s: %s",
                        original_audit_id,
                        timing_error,
                    )
            with DatabaseSessionManager() as db:
                log_activity_for_actor(
                    db,
                    actor_user_id=actor_user_id,
                    actor_email=actor_email,
                    category="deploy",
                    action="ADOBE_DEPLOY_FAILED",
                    description=f"Adobe deploy failed for project {project_id or config_id}",
                    details={
                        "project_id": project_id,
                        "config_id": config_id,
                        "implementation_id": implementation_id,
                        "platform": "adobe",
                        "error": error_text,
                    },
                )
            logger.error(
                "Adobe deploy failed for config %s: %s",
                config_id,
                error_text,
                exc_info=True,
            )
        finally:
            if launch_property_id:
                from core.platform.launch.deploy_lock import release_launch_property_deploy_lock

                release_launch_property_deploy_lock(launch_property_id, implementation_id)

        return out

    async def _execute_closed_loop(self, heal_rows: list, cfg: Dict[str, Any]) -> dict:
        orch = self._get_orchestrator(cfg)
        rows = _coerce_rows(heal_rows)
        result = await orch.execute(
            rows=rows,
            platform=_resolve_platform(cfg),
            job_id=cfg.get("job_id"),
            correlation_id=cfg.get("correlation_id"),
            proof_driver=cfg.get("proof_driver"),
        )
        out = _heal_job_result_to_dict(result)
        from core.heal.manifest import finalize_manifest_for_storage

        raw_manifest = out.get("manifest") or cfg.get("manifest") or {
            "created": [],
            "updated": [],
        }
        out["manifest"] = finalize_manifest_for_storage(
            raw_manifest if isinstance(raw_manifest, dict) else {},
            platform="launch",
            heal_id=cfg.get("heal_id") or out.get("job_id"),
            project_id=cfg.get("project_id"),
            audit_session_id=cfg.get("audit_session_id"),
            actor_user_id=cfg.get("actor_user_id"),
            status=str(out.get("status") or "verified"),
        )
        return out
