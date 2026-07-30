"""Read-only AEP Web SDK heal runtime-proof — the shared entry for the on-demand endpoint and
the scheduled re-check.

Given the ``completion_details`` of a finished AEP heal (which carries ``heal_plan``,
``correlation_id`` and ``heal_url``, persisted by the deploy), this proves the already-deployed
heal fired — **read-only: it drives a headless browser and reads Edge beacons; it writes nothing
to Adobe and never rolls back**. Both browser-touching seams are injected:

  * ``page_factory`` — an async context manager yielding a Playwright ``page``.
  * ``verify`` — defaults to ``aep_heal_proof_driver.verify_aep_heal``.

so the dispatch logic is unit-tested with a fake page + fake verify (no Chromium, no DB).

Degenerate inputs are handled gracefully (no exception): a heal with no fixes, no persisted
correlation id (predates correlation tracking), or no stored URL returns a ``{"status": ...}``
explaining why it can't be proven — instead of letting ``AepHealRuntimeProof.run`` raise on an
empty correlation id.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, Callable, Dict, Optional

from core.heal.aep.proof_driver import verify_aep_heal

logger = logging.getLogger(__name__)


async def run_aep_heal_proof_for_config(
    completion_details: Optional[Dict[str, Any]],
    *,
    page_factory: Callable[[], Any],
    verify: Callable[..., Any] = verify_aep_heal,
    settle_seconds: float = 2.5,
    max_attempts: Optional[int] = None,
    retry_delay_s: Optional[float] = None,
) -> Dict[str, Any]:
    """Prove an already-deployed AEP heal from its stored ``completion_details``.

    Returns ``{"status": "ok", "proof": {...}, "negative_control": {...}}`` on success, or
    ``{"status": "skipped"|"unverifiable", "reason": ...}`` for the degenerate cases.
    """
    cd = completion_details or {}
    heal_plan = cd.get("heal_plan") or {}
    fixes = heal_plan.get("fixes") or []
    url = str(cd.get("heal_url") or "").strip()
    correlation_id = str(cd.get("correlation_id") or "").strip()

    if not fixes:
        return {"status": "skipped", "reason": "no AEP Web SDK heal fixes to verify"}
    if not correlation_id:
        return {
            "status": "unverifiable",
            "reason": "this heal predates correlation tracking; re-deploy to enable a runtime PASS",
        }
    if not url:
        return {"status": "unverifiable", "reason": "no target URL stored for this heal"}

    async with page_factory() as page:
        result = await verify(
            page,
            heal_plan,
            url=url,
            correlation_id=correlation_id,
            settle_seconds=settle_seconds,
            max_attempts=max_attempts,
            retry_delay_s=retry_delay_s,
        )
    return {"status": "ok", **result}


@asynccontextmanager
async def real_audit_page_factory():
    """Production ``page_factory``: lease a browser, open a page, yield, and clean up.

    Uses nodriver/CDP when ``AUDIT_BROWSER_ENGINE`` enables it; otherwise the Playwright
    audit pool (data-layer + sendBeacon capture hooks via ``new_audit_browser_context``).
    """
    from core.browser.nodriver_pool import nodriver_enabled

    if nodriver_enabled():
        from core.browser.cdp_page_adapter import open_cdp_page

        async with open_cdp_page() as page:
            yield page
        return

    from core.browser.pool import audit_browser_pool
    from core.browser.audit_browser import new_audit_browser_context

    lease = await audit_browser_pool.checkout()
    context = await new_audit_browser_context(lease.browser)
    page = await context.new_page()
    try:
        yield page
    finally:
        try:
            await page.close()
        except Exception:
            pass
        try:
            await context.close()
        except Exception:
            pass
        try:
            await audit_browser_pool.checkin(lease)
        except Exception:
            pass
