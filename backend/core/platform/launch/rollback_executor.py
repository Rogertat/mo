"""Launch rollback wrapper — wraps execute_adobe_rollback (Step 2.3).

Does not rewrite rollback function bodies; adapts IRollback.revert(manifest, scope).
Lives beside ``rollback.py`` (implementation) to avoid circular package imports.
"""

from __future__ import annotations

import asyncio
from typing import Any


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError(
        "LaunchRollback.revert() cannot be called from a running event loop; "
        "use await revert_async(...) instead"
    )


class LaunchRollback:
    """IRollback concrete for Adobe Launch — delegates to execute_adobe_rollback."""

    def revert(self, manifest: dict, scope: Any) -> dict:
        if isinstance(scope, dict) and scope.get("_precomputed_result") is not None:
            return dict(scope["_precomputed_result"])
        return _run_coro(self.revert_async(manifest, scope))

    async def revert_async(self, manifest: dict, scope: Any) -> dict:
        from core.platform.launch.rollback import execute_adobe_rollback

        cfg = scope if isinstance(scope, dict) else {}
        db = cfg.get("db")
        if db is None:
            return {
                "success": False,
                "skipped": True,
                "reason": "missing_db_in_scope",
                "manifest": manifest,
            }
        result = await execute_adobe_rollback(
            db,
            implementation_id=str(cfg.get("implementation_id") or ""),
            config_id=int(cfg.get("config_id") or 0),
            project_id=int(cfg.get("project_id") or 0),
            scenario_ids=list(cfg.get("scenario_ids") or []),
            include_base=bool(cfg.get("include_base", False)),
            rolled_back_by_email=cfg.get("rolled_back_by_email"),
            rolled_back_by_user_id=cfg.get("rolled_back_by_user_id"),
            credentials_override=cfg.get("credentials_override"),
        )
        return dict(result) if isinstance(result, dict) else {"result": result}
