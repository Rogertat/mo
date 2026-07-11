"""AEP heal executor — wraps AepHealOrchestrator (Step 2.5).

Does not rewrite orchestrator bodies; adapts IHealExecutor. The production
trigger route still uses the deploy orchestrator path until Step 3.3; this
wrapper is the registry-facing entry for the closed-loop coordinator.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from core.heal.aep.orchestrator import AepHealJobResult, AepHealOrchestrator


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


class AepHealExecutor:
    """IHealExecutor concrete for AEP Web SDK — delegates to AepHealOrchestrator."""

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
        heal_plan = cfg.get("heal_plan")
        if heal_plan is None and heal_rows:
            heal_plan = {"fixes": list(heal_rows), "scenario_ids": []}
        if not isinstance(heal_plan, dict):
            return {"status": "NOTHING_TO_HEAL", "note": "missing heal_plan", "platform": "aep_websdk"}

        orch = self._get_orchestrator(config)
        result = await orch.execute(
            heal_plan=heal_plan,
            url=str(cfg.get("url") or cfg.get("heal_url") or ""),
            property_id=str(cfg.get("property_id") or ""),
            datastream_id=str(cfg.get("datastream_id") or ""),
            dataset_id=str(cfg.get("dataset_id") or ""),
            aep_client=cfg.get("aep_client"),
            environment=str(cfg.get("environment") or "staging"),
            environment_id=str(cfg.get("environment_id") or ""),
            tenant=str(cfg.get("tenant") or ""),
            schema_id=str(cfg.get("schema_id") or ""),
            schema_version=str(cfg.get("schema_version") or "1.0"),
            sandbox_name=str(cfg.get("sandbox_name") or ""),
            proof_driver=cfg.get("proof_driver"),
            correlation_id=cfg.get("correlation_id"),
            rollback_on_fail=bool(cfg.get("rollback_on_fail", True)),
            max_attempts=cfg.get("max_attempts"),
            retry_delay_s=cfg.get("retry_delay_s"),
            manifest=cfg.get("manifest"),
        )
        return _job_result_to_dict(result)
