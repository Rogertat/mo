"""AEP Web SDK audit adapter — IAuditAdapter wrapping AepWebSdkAuditEngine.

Re-exports ``core.audit.engines.aep`` for callers that import engines via this
path. Production AuditOrchestrator uses ``create_engine`` + await
``run_comprehensive_audit``; ``run`` satisfies the IAuditAdapter Protocol.
"""

from __future__ import annotations

import asyncio
from typing import Any, Optional, Type

import importlib as _importlib

_mod = _importlib.import_module("core.audit.engines.aep")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})


class AepAuditAdapter:
    """Thin IAuditAdapter — delegates to AepWebSdkAuditEngine (no engine rewrite)."""

    engine_label = "AEP Web SDK audit engine"

    def __init__(self, engine_class: Optional[Type] = None) -> None:
        if engine_class is None:
            from core.audit.engines.aep import AepWebSdkAuditEngine

            engine_class = AepWebSdkAuditEngine
        self.engine_class = engine_class

    def create_engine(self, db=None, shared_browser=None, shared_context=None):
        return self.engine_class(db, shared_browser, shared_context)

    def run(self, url: str, contract: Any, scope: Any) -> list:
        """IAuditAdapter surface. Prefer create_engine + await in async callers."""
        scope = scope if isinstance(scope, dict) else {}
        if "scenario_results" in scope:
            return list(scope.get("scenario_results") or [])
        engine = self.create_engine(
            scope.get("db"),
            scope.get("shared_browser"),
            scope.get("shared_context"),
        )
        runner = scope.get("interaction_scope_runner")
        if runner is not None:
            engine.interaction_scope_runner = runner
        discovery = scope.get("discovery_mode")
        if discovery is not None:
            engine.discovery_mode = discovery
        coro = engine.run_comprehensive_audit(
            url,
            scope.get("audit_logger"),
            audit_session_id=scope.get("audit_session_id"),
            base_url=scope.get("base_url"),
        )
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            audit_data = asyncio.run(coro)
        else:
            raise RuntimeError(
                "AepAuditAdapter.run() cannot be called from a running event loop; "
                "use create_engine() + await run_comprehensive_audit instead"
            )
        if isinstance(audit_data, dict):
            return list(audit_data.get("scenario_results") or [])
        return []
