"""Launch heal executor — wraps InteractionHealOrchestrator (Step 2.3).

Does not rewrite orchestrator function bodies; only adapts the IHealExecutor
surface (heal_rows + config → dict). Imports are deferred to avoid circular
imports through ``core.platform.launch``.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, is_dataclass
from typing import Any, Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from core.heal.launch.orchestrator.interaction_heal_orchestrator import (
        HealJobResult,
        InteractionHealOrchestrator,
    )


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


class LaunchHealExecutor:
    """IHealExecutor concrete for Adobe Launch — delegates to InteractionHealOrchestrator."""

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
            return _heal_job_result_to_dict(config["_precomputed_result"])
        return _run_coro(self.execute_async(heal_rows, config))

    async def execute_async(self, heal_rows: list, config: Any) -> dict:
        cfg = config if isinstance(config, dict) else {}
        orch = self._get_orchestrator(config)
        rows = _coerce_rows(heal_rows)
        result = await orch.execute(
            rows=rows,
            platform=_resolve_platform(config),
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
