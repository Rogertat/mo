"""Unified HealOrchestrator — single heal entry for all platforms (Step 2.6).

Sequence matches architecture §13.1.5. Each step delegates to existing code
paths / platform plugins; function bodies inside executors are not rewritten.

Plan fidelity (Phase 2.6.1 — intentional):
- Prerequisites check ``config_id`` / ``project_id`` (plus optional
  ``prerequisites_error`` from the caller). Interaction/platform Goals checks
  remain on the heal trigger routes before ``start_heal``.
- ``_build_heal_plan`` assembles a context dict; gap resolution stays inside
  platform executors (``gap_resolver`` is not invoked from this facade).
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional, Union

from core.platform.ids import normalize_platform_id, require_platform_id
from core.platform.registry import PlatformPlugin, PlatformRegistry
from middleware.decorators import instrument

logger = logging.getLogger(__name__)

MaybeAsync = Union[Callable[..., Any], Callable[..., Awaitable[Any]]]


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError(
        "HealOrchestrator.start_heal() cannot be called from a running event loop; "
        "use await start_heal_async(...) instead"
    )


async def _call_maybe_async(fn: MaybeAsync, *args, **kwargs) -> Any:
    if fn is None:
        return None
    if inspect.iscoroutinefunction(fn):
        return await fn(*args, **kwargs)
    result = fn(*args, **kwargs)
    if inspect.isawaitable(result):
        return await result
    return result


class HealOrchestrator:
    """Facade: prerequisites → registry → heal → (optional) publish/proof → manifest/score/log."""

    def __init__(self, db: Any = None, actor: Optional[Dict[str, Any]] = None) -> None:
        self.db = db
        self.actor = actor or {}

    def start_heal(
        self,
        *,
        platform: str,
        heal_rows: Optional[list] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> dict:
        return _run_coro(
            self.start_heal_async(platform=platform, heal_rows=heal_rows, config=config)
        )

    @instrument("heal.start")
    async def start_heal_async(
        self,
        *,
        platform: str,
        heal_rows: Optional[list] = None,
        config: Optional[Dict[str, Any]] = None,
    ) -> dict:
        cfg = dict(config or {})
        rows = list(heal_rows if heal_rows is not None else cfg.get("heal_rows") or [])

        # 1. Prerequisites
        prereq = self._check_prerequisites(cfg)
        if not prereq.get("ok", False):
            return {
                "status": "failed",
                "step": "prerequisites",
                "reason": prereq.get("reason") or "prerequisites_failed",
                "platform": normalize_platform_id(platform),
            }

        # 2. Resolve platform
        plugin = self._resolve_platform(platform)
        cfg.setdefault("platform", plugin.id)

        # Governance (optional) — architecture §13.1.8
        if cfg.get("require_deploy_approval"):
            gate = self._check_deploy_approval(cfg)
            if not gate.get("ok", False):
                return {
                    "status": "failed",
                    "step": "governance",
                    "reason": gate.get("reason") or "deploy_approval_required",
                    "platform": plugin.id,
                }

        # 3. Build heal plan
        plan = self._build_heal_plan(rows, cfg)
        cfg["heal_plan"] = plan

        # 4. IHealExecutor (or legacy production path for Launch/AEP deploy)
        legacy = cfg.get("legacy_execute")
        if legacy is not None:
            raw = await _call_maybe_async(legacy)
            heal_result = raw if isinstance(raw, dict) else {"status": "completed", "legacy_result": raw}
        else:
            execute = plugin.heal.execute
            if hasattr(plugin.heal, "execute_async") and inspect.iscoroutinefunction(
                getattr(plugin.heal, "execute_async")
            ):
                heal_result = await plugin.heal.execute_async(rows, cfg)
            else:
                heal_result = await _call_maybe_async(execute, rows, cfg)
            if not isinstance(heal_result, dict):
                heal_result = {"status": "completed", "result": heal_result}

        # 5. Publish — production heals publish inside executors; registry
        # IPublishService is wired (P3) but skip_publish defaults True to avoid
        # double-publish. Opt-in with skip_publish=False + publish_context.
        publish_result = None
        skip_publish = cfg.get("skip_publish")
        if skip_publish is None:
            skip_publish = cfg.get("skip_publish_proof", True)
        if not skip_publish:
            publish_result = await self._publish(plugin, heal_result, cfg)

        # 6. Proof via registry (Step 2.7.2). Opt-in via auto_verify / run_proof so
        # existing background deploys stay unchanged unless the flag is set.
        # Production Launch heals set skip_proof=True and enqueue deferred proof
        # from the executor — auto_verify must not re-enable inline proof here.
        proof_result = None
        run_proof = cfg.get("run_proof")
        if run_proof is None:
            if cfg.get("skip_proof") is True:
                run_proof = False
            else:
                heal_ctx = (
                    cfg.get("heal_context") if isinstance(cfg.get("heal_context"), dict) else {}
                )
                run_proof = bool(cfg.get("auto_verify") or heal_ctx.get("auto_verify"))
                if cfg.get("skip_proof") is False:
                    run_proof = True
                elif (
                    cfg.get("skip_publish_proof") is False
                    and cfg.get("skip_proof") is not True
                ):
                    run_proof = True
        elif cfg.get("skip_proof") is True and run_proof is not False:
            # Explicit run_proof must not bypass an executor-level skip_proof guard.
            run_proof = False
        if run_proof:
            proof_result = await self._prove(plugin, heal_result, cfg)
            if isinstance(proof_result, dict):
                heal_result = {**heal_result, "proof": proof_result}
            proof_failed = self._proof_failed(proof_result)
            rollback_on_fail = cfg.get("rollback_on_fail")
            if rollback_on_fail is None:
                rollback_on_fail = bool(
                    (cfg.get("heal_context") or {}).get("rollback_on_fail")
                ) if isinstance(cfg.get("heal_context"), dict) else False
            if proof_failed and rollback_on_fail:
                from core.platform.ids import PLATFORM_LAUNCH
                from core.proof.contracts import ProofRequest
                from core.rollback.auto import run_auto_rollback_for_proof
                from core.rollback.scope import rollback_result_indicates_success

                req = ProofRequest(
                    implementation_id=str(
                        cfg.get("implementation_id")
                        or heal_result.get("implementation_id")
                        or ""
                    ),
                    config_id=int(cfg.get("config_id") or 0),
                    project_id=int(cfg.get("project_id") or 0),
                    platform=str(plugin.id or PLATFORM_LAUNCH),
                    heal_url=str(
                        cfg.get("heal_url")
                        or cfg.get("url")
                        or heal_result.get("url")
                        or "https://invalid.local"
                    ),
                    expected_contract=proof_result if isinstance(proof_result, dict) else {},
                    scenario_ids=list(
                        (cfg.get("heal_context") or {}).get("scenario_ids")
                        or cfg.get("scenario_ids")
                        or []
                    ),
                    row_keys=list(
                        (cfg.get("heal_context") or {}).get("row_keys")
                        or cfg.get("row_keys")
                        or []
                    ),
                    rollback_on_fail=True,
                    persist=False,
                )
                rb = await run_auto_rollback_for_proof(
                    req, proof_result if isinstance(proof_result, dict) else {}
                )
                rolled = rollback_result_indicates_success(rb)
                heal_result = {
                    **heal_result,
                    "rolled_back": rolled,
                    "rollback": rb,
                }
                if rolled and str(heal_result.get("status") or "").upper() not in {
                    "PROOF_FAILED_ROLLED_BACK",
                    "FAILED",
                }:
                    heal_result["status"] = "PROOF_FAILED_ROLLED_BACK"

        # 7. Record manifest
        manifest_record = self._record_manifest(heal_result, cfg, plugin.id)

        # 8. Score delta
        score = self._score_delta(heal_result, cfg)

        # 9. Activity log
        self._activity_log(plugin.id, heal_result, cfg)

        from core.heal.verification_status import (
            VERIFYING,
            resolve_orchestrator_verification_status,
        )

        proof_ran = bool(run_proof) and proof_result is not None
        deferred_verifying = bool(
            heal_result.get("proof_job_id")
            or str(heal_result.get("verification_status") or "").strip().upper() == VERIFYING
        )
        heal_mode = str(
            heal_result.get("execution_mode")
            or heal_result.get("mode")
            or (heal_result.get("manifest") or {}).get("execution_mode")
            or ""
        ).strip().lower()
        verification_status = resolve_orchestrator_verification_status(
            heal_status=heal_result.get("status") or "completed",
            proof=proof_result,
            proof_ran=proof_ran,
            rolled_back=bool(heal_result.get("rolled_back")),
            verifying=deferred_verifying and not proof_ran,
            simulated_execution=heal_mode == "simulated",
        )

        heal_context = cfg.get("heal_context") if isinstance(cfg.get("heal_context"), dict) else {}
        from core.heal.launch.core.status_logging import log_heal_orchestrator_status

        log_heal_orchestrator_status(
            project_id=cfg.get("project_id") or heal_context.get("project_id"),
            config_id=cfg.get("config_id") or heal_context.get("config_id"),
            implementation_id=(
                heal_result.get("implementation_id")
                or (heal_result.get("manifest") or {}).get("implementation_id")
                or cfg.get("implementation_id")
            ),
            original_audit_id=heal_context.get("original_audit_id"),
            heal_status=heal_result.get("status"),
            verification_status=verification_status,
            proof_ran=proof_ran,
            rolled_back=bool(heal_result.get("rolled_back")),
            proof=proof_result,
        )

        # Persist additive field on manifest without rewriting legacy heal status.
        if isinstance(manifest_record, dict):
            manifest_record = {
                **manifest_record,
                "verification_status": verification_status,
            }
            if heal_mode:
                manifest_record["execution_mode"] = heal_mode
            # Prefer truthful lifecycle status for storage when proof did not verify.
            if verification_status and not manifest_record.get("status"):
                manifest_record["status"] = verification_status
            elif verification_status == "PUBLISHED_UNVERIFIED":
                # Do not leave storage looking "verified" when proof never ran.
                stored = str(manifest_record.get("status") or "").strip().lower()
                if stored in {"", "verified", "completed", "healed"}:
                    manifest_record["status"] = verification_status

        return {
            "status": str(heal_result.get("status") or "completed"),
            "platform": plugin.id,
            "heal": heal_result,
            "heal_plan": plan,
            "publish": publish_result,
            "proof": proof_result,
            "manifest": manifest_record,
            "score_delta": score,
            "verification_status": verification_status,
        }

    def rollback(
        self,
        *,
        platform: str,
        manifest: dict,
        scope: Optional[Dict[str, Any]] = None,
    ) -> dict:
        from core.rollback.orchestrator import RollbackOrchestrator

        return RollbackOrchestrator().rollback(
            platform=platform, manifest=manifest, scope=scope
        )

    async def rollback_async(
        self,
        *,
        platform: str,
        manifest: dict,
        scope: Optional[Dict[str, Any]] = None,
    ) -> dict:
        from core.rollback.orchestrator import RollbackOrchestrator

        return await RollbackOrchestrator().rollback_async(
            platform=platform, manifest=manifest, scope=scope
        )

    # ------------------------------------------------------------------ steps

    @staticmethod
    def _proof_failed(proof_result: Any) -> bool:
        if not isinstance(proof_result, dict):
            return False
        status = str(proof_result.get("status") or "").strip().lower()
        if status in {"failed", "fail", "proof_failed"}:
            return True
        if status in {"not_implemented", "skipped", "unverifiable", "ok", "passed", "pass"}:
            return False
        summary = proof_result.get("summary")
        if isinstance(summary, dict) and int(summary.get("FAIL") or 0) > 0:
            return True
        return False

    def _check_prerequisites(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Config + interaction/platform goals checks (not KPI/XDR payload)."""
        if config.get("skip_prerequisites"):
            return {"ok": True}
        config_id = config.get("config_id")
        project_id = config.get("project_id")
        if not config_id:
            return {"ok": False, "reason": "missing_config_id"}
        if not project_id:
            return {"ok": False, "reason": "missing_project_id"}
        # Optional: caller already validated Launch property / GTM workspace.
        if config.get("prerequisites_error"):
            return {"ok": False, "reason": str(config["prerequisites_error"])}
        return {"ok": True}

    def _resolve_platform(self, platform: str) -> PlatformPlugin:
        pid = require_platform_id(platform)
        return PlatformRegistry.get(pid)

    def _build_heal_plan(self, heal_rows: list, config: Dict[str, Any]) -> Dict[str, Any]:
        """Assemble plan from request context; detailed gap resolution stays in platform executors."""
        existing = config.get("heal_plan")
        if isinstance(existing, dict) and existing:
            return existing
        heal_context = dict(config.get("heal_context") or {})
        return {
            "heal_rows": list(heal_rows),
            "scenario_ids": list(heal_context.get("scenario_ids") or config.get("scenario_ids") or []),
            "issue_types": list(heal_context.get("issue_types") or config.get("issue_types") or []),
            "categories": list(heal_context.get("categories") or []),
            "row_keys": list(heal_context.get("row_keys") or config.get("row_keys") or []),
            "deploy_all_goals": bool(heal_context.get("deploy_all_goals")),
        }

    def _check_deploy_approval(self, config: Dict[str, Any]) -> Dict[str, Any]:
        status = str(config.get("deploy_request_status") or "").strip().lower()
        if status in {"", "approved"}:
            return {"ok": True}
        if status == "pending":
            return {"ok": False, "reason": "deploy_request_pending"}
        return {"ok": False, "reason": f"deploy_request_{status or 'missing'}"}

    async def _publish(
        self, plugin: PlatformPlugin, heal_result: dict, config: Dict[str, Any]
    ) -> Optional[dict]:
        # Double-publish guard: executors may already have published (Option B path).
        existing = heal_result.get("publish")
        if isinstance(existing, dict):
            status = str(existing.get("status") or "").strip().lower()
            if status in {
                "published",
                "completed",
                "succeeded",
                "already_published",
                "skipped",
            } and status != "not_implemented":
                return existing

        # Phase 3.1 — allow callers / plugins to supply a pre_snapshot before publish.
        manifest = heal_result.get("manifest") or config.get("manifest") or heal_result
        if not isinstance(manifest, dict):
            manifest = {}
        else:
            manifest = dict(manifest)

        prior_publish = manifest.get("publish") if isinstance(manifest.get("publish"), dict) else {}
        if str(prior_publish.get("status") or "").strip().lower() in {
            "published",
            "completed",
            "succeeded",
            "already_published",
        } or (
            prior_publish.get("library_id")
            and (prior_publish.get("build_id") or prior_publish.get("version_id"))
        ):
            return {
                "status": "already_published",
                "platform": plugin.id,
                "publish": prior_publish,
            }

        pre = config.get("pre_snapshot")
        if isinstance(pre, dict) and pre:
            from core.heal.manifest import set_publish_pre_snapshot

            set_publish_pre_snapshot(manifest, extra=pre)
            if isinstance(heal_result.get("manifest"), dict):
                heal_result["manifest"] = manifest

        # Merge publish_context from config so IPublishService can delegate.
        ctx = dict(manifest.get("publish_context") or {})
        if isinstance(config.get("publish_context"), dict):
            ctx = {**config["publish_context"], **ctx}
        for key in (
            "access_token",
            "credentials",
            "property_id",
            "existing_property_id",
            "environments_result",
            "service",
            "autotag_service",
            "tags_client",
            "environment_id",
            "client",
            "http_client",
            "headers",
            "account_id",
            "container_id",
            "workspace_id",
            "version_id",
            "deploy_resource_ids",
            "deploy_manifest",
            "rule_ids",
            "data_element_ids",
            "resource_ids",
            "library_name",
        ):
            if key in config and key not in ctx and config[key] is not None:
                ctx[key] = config[key]
        if ctx:
            manifest["publish_context"] = ctx

        environment = str(
            config.get("environment") or config.get("publish_environment") or "staging"
        )
        result = await _call_maybe_async(plugin.publish.publish, manifest, environment)
        return result if isinstance(result, dict) else {"result": result}

    async def _prove(
        self, plugin: PlatformPlugin, heal_result: dict, config: Dict[str, Any]
    ) -> Optional[dict]:
        url = str(
            config.get("url")
            or config.get("heal_url")
            or (config.get("heal_context") or {}).get("heal_url")
            or heal_result.get("url")
            or ""
        )
        expected = config.get("expected_contract") or config.get("heal_plan") or heal_result
        if isinstance(expected, dict):
            merged = dict(expected)
            for key in (
                "page_data",
                "web_data",
                "expected_events",
                "event_names",
                "collector",
                "rows",
                "heal_rows",
                "heal_context",
                "manifest",
                "deploy_manifest",
                "completion_details",
                "heal_plan",
                "correlation_id",
                "heal_url",
                "flow",
                "page_factory",
            ):
                if key in config and key not in merged:
                    merged[key] = config[key]
            # AEP production heal returns completion_details — preferred proof contract.
            completion = heal_result.get("completion_details")
            if isinstance(completion, dict) and completion:
                for key, value in completion.items():
                    merged.setdefault(key, value)
            expected = merged
        result = await _call_maybe_async(plugin.proof.verify, url, expected)
        return result if isinstance(result, dict) else {"result": result}

    def _record_manifest(
        self, heal_result: dict, config: Dict[str, Any], platform_id: str
    ) -> Dict[str, Any]:
        """Build §13.5 manifest from heal result (existing columns only)."""
        from core.heal.manifest import finalize_manifest_for_storage

        manifest = heal_result.get("manifest") or heal_result.get("deploy_manifest")
        if not isinstance(manifest, dict):
            manifest = {
                "implementation_id": config.get("implementation_id"),
                "config_id": config.get("config_id"),
            }
        publish = heal_result.get("publish") if isinstance(heal_result.get("publish"), dict) else None
        proof = heal_result.get("proof") if isinstance(heal_result.get("proof"), dict) else None
        if proof is None and isinstance(heal_result.get("proof_report"), dict):
            proof = heal_result.get("proof_report")
        return finalize_manifest_for_storage(
            manifest,
            platform=platform_id,
            heal_id=config.get("heal_id") or heal_result.get("heal_id") or heal_result.get("job_id"),
            project_id=config.get("project_id"),
            audit_session_id=config.get("audit_session_id"),
            actor_user_id=config.get("actor_user_id") or self.actor.get("user_id"),
            publish=publish,
            proof=proof,
            # Release 1: do not default storage status to "verified" without proof.
            status=str(heal_result.get("status") or manifest.get("status") or "completed"),
        )

    def _score_delta(self, heal_result: dict, config: Dict[str, Any]) -> Optional[dict]:
        existing = heal_result.get("score_delta")
        if isinstance(existing, dict):
            return existing
        if hasattr(existing, "to_dict"):
            try:
                return existing.to_dict()
            except Exception:  # noqa: BLE001
                return None
        # Optional compute when healed/failed row lists are supplied
        healed = config.get("healed_rows") or heal_result.get("healed_rows")
        failed = config.get("failed_rows") or heal_result.get("failed_rows")
        if healed is None and failed is None:
            return None
        try:
            from core.heal.score_delta import compute_score_delta

            delta = compute_score_delta(healed or [], failed or [])
            return delta.to_dict() if hasattr(delta, "to_dict") else {"delta": delta}
        except Exception:  # noqa: BLE001
            logger.debug("score_delta skipped", exc_info=True)
            return None

    def _activity_log(self, platform_id: str, heal_result: dict, config: Dict[str, Any]) -> None:
        if config.get("skip_activity_log"):
            return
        actor_user_id = config.get("actor_user_id") or self.actor.get("user_id")
        actor_email = config.get("actor_email") or self.actor.get("email")
        if actor_user_id is None and not actor_email:
            return
        try:
            from core.governance.activity_log import log_activity_fresh_session

            log_activity_fresh_session(
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                category="deploy",
                action="HEAL_ORCHESTRATOR",
                description=f"HealOrchestrator finished for {platform_id}",
                details={
                    "platform": platform_id,
                    "config_id": config.get("config_id"),
                    "project_id": config.get("project_id"),
                    "implementation_id": config.get("implementation_id"),
                    "status": heal_result.get("status"),
                },
            )
        except Exception:  # noqa: BLE001
            logger.debug("activity_log skipped", exc_info=True)
