"""Opt-in faster Page/Deep Scan probes: max 1 family per key.

Default OFF (``AUDIT_DEEP_FAST_PROBES``). Isolated so the feature can be
removed by deleting this file and the ``effective_*`` call sites. Does not
change process-wide wait/miss defaults (0.7 / 0.35 stay as they are).
"""

from __future__ import annotations

FAST_PROBE_CAP = 1
FAST_MISS_WHEN_DISABLED_S = 0.6


def fast_probes_enabled() -> bool:
    try:
        from env_defaults import env_audit_deep_fast_probes

        return bool(env_audit_deep_fast_probes())
    except Exception:
        return False


def click_every_cta_enabled() -> bool:
    """When on, every visible in-scope CTA is clicked (not one per family)."""
    try:
        from env_defaults import env_audit_click_every_cta

        return bool(env_audit_click_every_cta())
    except Exception:
        return False


def skip_sibling_rows() -> bool:
    """Never skip sibling CTA inventory.

    Fast probes still cap *exercise* to one family representative. Each visible
    CTA still gets its own report row (inherited PASS/INFO or unprobed INFO).
    """
    return False


def skip_inherited_sibling_rows() -> bool:
    """When every CTA is clicked, do not also emit inherited sibling rows."""
    return click_every_cta_enabled()


def effective_probe_cap(current: int) -> int:
    """Unlimited (0) becomes 1 when the flag is on. Explicit caps still shrink to 1."""
    try:
        current_n = max(0, int(current or 0))
    except (TypeError, ValueError):
        current_n = 0
    if click_every_cta_enabled():
        return current_n
    if not fast_probes_enabled():
        return current_n
    return FAST_PROBE_CAP


def effective_discover_cap(current: int) -> int:
    """Inventory every visible match. Fast probes must not shrink discovery to 1."""
    try:
        return max(0, int(current or 0))
    except (TypeError, ValueError):
        return 0


def effective_miss_s(current: float) -> float:
    """If miss is disabled (0), apply 0.6s early-exit when the flag is on.

    Existing miss values (e.g. durable 0.35) are left unchanged.
    """
    try:
        current_n = float(current or 0.0)
    except (TypeError, ValueError):
        current_n = 0.0
    if current_n < 0:
        current_n = 0.0
    if not fast_probes_enabled():
        return current_n
    if current_n <= 0:
        return FAST_MISS_WHEN_DISABLED_S
    return current_n
