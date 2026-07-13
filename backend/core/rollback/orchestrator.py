"""RollbackOrchestrator — unified rollback entry via PlatformRegistry (Step 2.7).

Delegates to ``IRollback.revert(manifest, scope)``. Legacy helpers
``execute_adobe_rollback`` / ``execute_gtm_rollback`` remain re-exported for
callers that have not switched yet.
"""

from __future__ import annotations

import asyncio
import inspect
from typing import Any, Awaitable, Callable, Dict, Optional, Union

from core.platform.gtm.rollback import execute_gtm_rollback
from core.platform.ids import require_platform_id
from core.platform.launch.rollback import execute_adobe_rollback
from core.platform.registry import PlatformRegistry
from middleware.decorators import instrument

MaybeAsync = Union[Callable[..., Any], Callable[..., Awaitable[Any]]]


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError(
        "RollbackOrchestrator.rollback() cannot be called from a running event loop; "
        "use await rollback_async(...) instead"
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


class RollbackOrchestrator:
    """Facade: resolve platform plugin → ``IRollback.revert``."""

    def rollback(
        self,
        *,
        platform: str,
        manifest: Optional[dict] = None,
        scope: Optional[Dict[str, Any]] = None,
    ) -> dict:
        return _run_coro(
            self.rollback_async(platform=platform, manifest=manifest, scope=scope)
        )

    @instrument("rollback.start")
    async def rollback_async(
        self,
        *,
        platform: str,
        manifest: Optional[dict] = None,
        scope: Optional[Dict[str, Any]] = None,
    ) -> dict:
        pid = require_platform_id(platform)
        plugin = PlatformRegistry.get(pid)
        scope_dict = dict(scope or {})
        manifest_dict = dict(manifest or scope_dict.get("manifest") or {})
        rb = plugin.rollback
        if hasattr(rb, "revert_async") and inspect.iscoroutinefunction(rb.revert_async):
            result = await rb.revert_async(manifest_dict, scope_dict)
        else:
            result = await _call_maybe_async(rb.revert, manifest_dict, scope_dict)
        out = result if isinstance(result, dict) else {"result": result}
        out.setdefault("platform", pid)
        return out


__all__ = [
    "RollbackOrchestrator",
    "execute_adobe_rollback",
    "execute_gtm_rollback",
]
