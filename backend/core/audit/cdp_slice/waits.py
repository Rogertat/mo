"""Bounded awaits for CDP page execution (Phase 10).

No await in the page path should block longer than its configured budget.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Dict, List, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class PageStepTimeout(TimeoutError):
    """Typed timeout for a single CDP/page step (nav, evaluate, …)."""

    def __init__(self, label: str, timeout_s: float):
        self.label = str(label or "page_step")
        self.timeout_s = float(timeout_s)
        super().__init__(f"{self.label} timed out after {self.timeout_s:.1f}s")


class PageBudgetExceeded(TimeoutError):
    """Whole-page execution exceeded AUDIT_PAGE_TOTAL_BUDGET_S."""

    def __init__(self, url: str, timeout_s: float):
        self.url = str(url or "")
        self.timeout_s = float(timeout_s)
        self.reason = "page_budget_exceeded"
        super().__init__(
            f"page_budget_exceeded for {self.url!r} after {self.timeout_s:.1f}s"
        )


class BrowserPoolExhausted(RuntimeError):
    """No nodriver browser slot acquired within the checkout budget."""

    def __init__(self, timeout_s: float, *, diagnostics: Optional[Dict[str, Any]] = None):
        self.timeout_s = float(timeout_s)
        self.diagnostics = dict(diagnostics or {})
        super().__init__(
            f"Browser pool exhausted: no slot within {self.timeout_s:.1f}s "
            f"({self.diagnostics})"
        )


def env_page_nav_timeout_s() -> float:
    try:
        from env_defaults import env_audit_page_nav_timeout_s

        return float(env_audit_page_nav_timeout_s())
    except Exception:
        return 30.0


def env_cdp_eval_timeout_s() -> float:
    try:
        from env_defaults import env_audit_cdp_eval_timeout_s

        return float(env_audit_cdp_eval_timeout_s())
    except Exception:
        return 10.0


def env_page_total_budget_s() -> float:
    try:
        from env_defaults import env_audit_page_total_budget_s

        return float(env_audit_page_total_budget_s())
    except Exception:
        return 180.0


def env_browser_checkout_timeout_s() -> float:
    try:
        from env_defaults import env_audit_browser_checkout_timeout_s

        return float(env_audit_browser_checkout_timeout_s())
    except Exception:
        return 120.0


def env_browser_teardown_timeout_s() -> float:
    try:
        from env_defaults import env_audit_browser_teardown_timeout_s

        return float(env_audit_browser_teardown_timeout_s())
    except Exception:
        return 10.0


async def bounded(
    awaitable: Awaitable[T],
    timeout_s: float,
    *,
    label: str,
    on_timeout: str = "raise",
) -> Optional[T]:
    """Await ``awaitable`` with a hard timeout.

    ``on_timeout``:
      - ``raise`` (default): raise ``PageStepTimeout``
      - ``none``: return ``None``
    """
    budget = max(0.1, float(timeout_s))
    try:
        return await asyncio.wait_for(awaitable, timeout=budget)
    except asyncio.TimeoutError as exc:
        logger.warning("Bounded await timed out: %s (%.1fs)", label, budget)
        if on_timeout == "none":
            return None
        raise PageStepTimeout(label, budget) from exc


def bind_tab_timeouts(tab: Any) -> Any:
    """Monkey-patch ``tab.get`` / ``tab.evaluate`` with bounded awaits."""
    if tab is None or getattr(tab, "_audit_timeouts_bound", False):
        return tab

    raw_get = tab.get
    raw_evaluate = tab.evaluate

    async def get(*args: Any, **kwargs: Any) -> Any:
        url_hint = args[0] if args else kwargs.get("url", "")
        label = f"tab.get({str(url_hint)[:120]})"
        return await bounded(raw_get(*args, **kwargs), env_page_nav_timeout_s(), label=label)

    async def evaluate(*args: Any, **kwargs: Any) -> Any:
        return await bounded(
            raw_evaluate(*args, **kwargs),
            env_cdp_eval_timeout_s(),
            label="tab.evaluate",
        )

    tab.get = get
    tab.evaluate = evaluate
    tab._audit_timeouts_bound = True
    tab._audit_raw_get = raw_get
    tab._audit_raw_evaluate = raw_evaluate
    return tab


def page_budget_exceeded_scenarios(
    url: str,
    *,
    timeout_s: float,
    platform_id: str = "launch",
) -> List[Dict[str, Any]]:
    """Truth-preserving scenarios when a page hits the hard execution budget."""
    evidence = (
        "timed out before expected beacon/interaction evidence was observed "
        f"(page_budget_exceeded, budget={timeout_s:.0f}s)"
    )
    return [
        {
            "scenario_id": "page_budget_exceeded",
            "scenario_title": "Page execution budget exceeded",
            "status": "WARN",
            "details": evidence,
            "ui_details": (
                "This page did not finish within the audit time budget, so tracking "
                "could not be verified. The rest of the audit continued."
            ),
            "evidence": [evidence],
            "recommendation": (
                "Retry this page, or raise AUDIT_PAGE_TOTAL_BUDGET_S if the page "
                "legitimately needs more time."
            ),
            "source_url": url,
            "interaction_filter_key": "page_load",
            "category": "Page Lifecycle",
            "blocked_reason": "page_budget_exceeded",
            "element_metadata": {
                "platform": platform_id,
                "blocked_reason": "page_budget_exceeded",
            },
        }
    ]


async def run_with_page_budget(
    coro: Awaitable[T],
    *,
    url: str,
    timeout_s: Optional[float] = None,
) -> T:
    """Wrap a full page execution coroutine in the page total budget."""
    budget = float(timeout_s if timeout_s is not None else env_page_total_budget_s())
    budget = max(1.0, budget)
    try:
        return await asyncio.wait_for(coro, timeout=budget)
    except asyncio.TimeoutError as exc:
        raise PageBudgetExceeded(url, budget) from exc
