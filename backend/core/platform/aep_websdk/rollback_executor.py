"""AEP rollback wrapper — wraps run_aep_heal_rollback (Step 2.5)."""

from __future__ import annotations

import asyncio
from typing import Any


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError(
        "AepRollback.revert() cannot be called from a running event loop; "
        "use await revert_async(...) instead"
    )


class AepRollback:
    """IRollback concrete for AEP Web SDK — delegates to run_aep_heal_rollback."""

    def revert(self, manifest: dict, scope: Any) -> dict:
        if isinstance(scope, dict) and scope.get("_precomputed_result") is not None:
            return dict(scope["_precomputed_result"])
        return _run_coro(self.revert_async(manifest, scope))

    async def revert_async(self, manifest: dict, scope: Any) -> dict:
        from core.heal.aep.setup import run_aep_heal_rollback

        cfg = scope if isinstance(scope, dict) else {}
        tags_client = cfg.get("tags_client")
        if tags_client is None:
            return {
                "success": False,
                "skipped": True,
                "reason": "missing_tags_client_in_scope",
                "manifest": manifest,
            }
        result = await run_aep_heal_rollback(
            tags_client,
            manifest=manifest,
            property_id=str(cfg.get("property_id") or manifest.get("property_id") or ""),
            environment=str(cfg.get("environment") or "staging"),
            environment_id=str(cfg.get("environment_id") or ""),
            scenario_ids=cfg.get("scenario_ids") or [],
            on_step=cfg.get("on_step") or cfg.get("step_callback"),
        )
        return dict(result) if isinstance(result, dict) else {"result": result}
