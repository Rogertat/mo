"""Shared auto-rollback helper for deferred proof + HealOrchestrator (Phase 4).

Production closed loop: deferred proof jobs own prove → auto-rollback.
HealOrchestrator inline prove (tests / opt-in) must call this same helper.
"""

from __future__ import annotations

from typing import Any, Dict

from core.rollback.errors import RollbackUnavailableError
from core.rollback.orchestrator import RollbackOrchestrator
from core.rollback.scope import RollbackScope


async def run_auto_rollback_for_proof(request: Any, proof: Dict[str, Any] | None = None) -> Any:
    """Load manifest + surgical scope and invoke ``RollbackOrchestrator``.

    Raises ``RollbackUnavailableError`` when DB/manifest/scope cannot support a
    safe surgical revert. Callers must set ``rolled_back`` only via
    ``rollback_result_indicates_success``.
    """
    del proof  # reserved for future evidence wiring
    from database import DatabaseSessionManager
    from core.heal.lifecycle_log import log_heal_lifecycle
    from core.heal.manifest_store import load_heal_manifest_for_implementation

    platform = str(getattr(request, "platform", "") or "")
    implementation_id = str(getattr(request, "implementation_id", "") or "")
    scenario_ids = list(getattr(request, "scenario_ids", None) or [])
    log_heal_lifecycle(
        "rollback_started",
        platform=platform,
        config_id=getattr(request, "config_id", None),
        project_id=getattr(request, "project_id", None),
        implementation_id=implementation_id,
        scenario_ids=scenario_ids,
    )

    with DatabaseSessionManager() as db:
        manifest = load_heal_manifest_for_implementation(
            db,
            platform=getattr(request, "platform", ""),
            config_id=int(getattr(request, "config_id", 0) or 0),
            implementation_id=str(getattr(request, "implementation_id", "") or ""),
            project_id=int(getattr(request, "project_id", 0) or 0),
        )
        if not manifest:
            log_heal_lifecycle(
                "rollback_skipped",
                platform=platform,
                config_id=getattr(request, "config_id", None),
                project_id=getattr(request, "project_id", None),
                implementation_id=implementation_id,
                scenario_ids=scenario_ids,
                extra={"reason": "manifest_not_found"},
            )
            raise RollbackUnavailableError(
                "manifest_not_found",
                details={
                    "platform": getattr(request, "platform", None),
                    "config_id": getattr(request, "config_id", None),
                    "implementation_id": getattr(request, "implementation_id", None),
                },
            )
        scope = RollbackScope.from_proof_request(
            request,
            db=db,
            full_rollback=False,
        )
        if not scope.has_target_identifiers:
            heal_context = (
                manifest.get("heal_context")
                if isinstance(manifest.get("heal_context"), dict)
                else {}
            )
            scope.scenario_ids = [
                str(s).strip()
                for s in (heal_context.get("scenario_ids") or [])
                if str(s).strip()
            ]
            scope.row_keys = [
                str(k).strip()
                for k in (heal_context.get("row_keys") or [])
                if str(k).strip()
            ]
            scope.event_names = [
                str(e).strip()
                for e in (heal_context.get("event_names") or [])
                if str(e).strip()
            ]
        # GTM surgical scope prefers event_names; map from scenarios/rows when needed.
        if not scope.event_names and (
            scope.scenario_ids or scope.row_keys
        ):
            try:
                from core.platform.gtm.scope import resolve_gtm_rollback_event_names
                from core.platform.ids import normalize_platform_id

                if normalize_platform_id(platform) == "gtm":
                    scope.event_names = resolve_gtm_rollback_event_names(
                        scenario_ids=scope.scenario_ids,
                        row_keys=scope.row_keys,
                        manifest=manifest,
                    )
            except Exception:
                pass
        skip_reason = scope.validate_for_auto_rollback()
        if skip_reason:
            log_heal_lifecycle(
                "rollback_skipped",
                platform=platform,
                config_id=getattr(request, "config_id", None),
                project_id=getattr(request, "project_id", None),
                implementation_id=implementation_id,
                scenario_ids=scenario_ids or list(scope.scenario_ids or []),
                extra={"reason": skip_reason},
            )
            raise RollbackUnavailableError(
                skip_reason,
                details={
                    "platform": getattr(request, "platform", None),
                    "implementation_id": getattr(request, "implementation_id", None),
                },
            )
        try:
            result = await RollbackOrchestrator().rollback_async(
                platform=getattr(request, "platform", ""),
                manifest=manifest,
                scope=scope.to_dict(),
            )
        except Exception as exc:
            log_heal_lifecycle(
                "rollback_failed",
                platform=platform,
                config_id=getattr(request, "config_id", None),
                project_id=getattr(request, "project_id", None),
                implementation_id=implementation_id,
                scenario_ids=scenario_ids or list(scope.scenario_ids or []),
                extra={"error": str(exc)},
            )
            raise
        from core.rollback.scope import rollback_result_indicates_success

        if rollback_result_indicates_success(result):
            log_heal_lifecycle(
                "rollback_succeeded",
                platform=platform,
                config_id=getattr(request, "config_id", None),
                project_id=getattr(request, "project_id", None),
                implementation_id=implementation_id,
                scenario_ids=scenario_ids or list(scope.scenario_ids or []),
                verification_status="rolled_back",
            )
        else:
            log_heal_lifecycle(
                "rollback_failed",
                platform=platform,
                config_id=getattr(request, "config_id", None),
                project_id=getattr(request, "project_id", None),
                implementation_id=implementation_id,
                scenario_ids=scenario_ids or list(scope.scenario_ids or []),
                extra={"result": result if isinstance(result, dict) else str(result)},
            )
        return result


__all__ = ["run_auto_rollback_for_proof"]
