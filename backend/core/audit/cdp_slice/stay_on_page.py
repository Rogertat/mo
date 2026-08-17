"""Opt-in Diagnose stay-on-page: prevent click navigation + bounded pick/restore.

Default OFF (``AUDIT_RUN_AUDIT_STAY_ON_PAGE``). Isolated so the feature can
be removed by deleting this file and the call sites. Does not change
``AUDIT_RUN_AUDIT_BEACON_WAIT_S`` / miss defaults (0.7 / 0.35).
"""

from __future__ import annotations

from typing import Any

# Hard caps when the flag is on. Click-nav restores were 3–5 min with no timeout.
PICK_TIMEOUT_S = 8.0
RESTORE_TIMEOUT_S = 8.0


def stay_on_page_enabled() -> bool:
    try:
        from env_defaults import env_audit_run_audit_stay_on_page

        return bool(env_audit_run_audit_stay_on_page())
    except Exception:
        return False


def pick_timeout_s() -> float:
    return PICK_TIMEOUT_S


def restore_timeout_s() -> float:
    return RESTORE_TIMEOUT_S


def bind_diagnose_tab(tab: Any) -> Any:
    """Wrap ``tab.get`` / ``tab.evaluate`` when the flag is on."""
    if tab is None or not stay_on_page_enabled():
        return tab
    from core.audit.cdp_slice.waits import bind_tab_timeouts

    return bind_tab_timeouts(tab)


async def click_staying_on_page(tab: Any, selector: str) -> bool:
    """Click without following ``<a href>`` (durable ``prevent_navigation``)."""
    from core.audit.cdp_slice.runtime import click_selector

    return bool(
        await click_selector(tab, str(selector or ""), prevent_navigation=True)
    )
