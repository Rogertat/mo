"""GTM rollback wrapper (Step 2.4)."""

from __future__ import annotations

from typing import Any


class GtmRollback:
    """IRollback concrete for GTM — delegates to execute_gtm_rollback."""

    def revert(self, manifest: dict, scope: Any) -> dict:
        if (
            isinstance(scope, dict)
            and scope.get("_precomputed_result") is not None
        ):
            return dict(scope["_precomputed_result"])

        cfg = scope if isinstance(scope, dict) else {}
        db = cfg.get("db")
        if db is None:
            if cfg.get("raise_on_missing_db") or cfg.get("full_rollback") is False:
                from core.rollback.errors import RollbackUnavailableError

                raise RollbackUnavailableError("missing_db_in_scope")
            return {
                "success": False,
                "skipped": True,
                "reason": "missing_db_in_scope",
                "manifest": manifest,
            }

        from core.platform.gtm.rollback import execute_gtm_rollback

        result = execute_gtm_rollback(
            db,
            implementation_id=str(cfg.get("implementation_id") or ""),
            config_id=int(cfg.get("config_id") or 0),
            project_id=int(cfg.get("project_id") or 0),
            event_names=cfg.get("event_names") or manifest.get("event_names"),
            scenario_ids=list(cfg.get("scenario_ids") or []),
            row_keys=list(cfg.get("row_keys") or []),
            include_base=bool(cfg.get("include_base", False)),
            full_rollback=cfg.get("full_rollback"),
            rolled_back_by_email=cfg.get("rolled_back_by_email"),
            rolled_back_by_user_id=cfg.get("rolled_back_by_user_id"),
        )
        return dict(result) if isinstance(result, dict) else {"result": result}
