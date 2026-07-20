"""AEP Tier-2 ``correct_firing`` rollout controls (Release 7A gate + 7B live correction).

Until ``AEP_LIVE_CORRECTION_ENABLED=true``, Tier-2 fixes are shown in preview as
manual-fix-required and are excluded from live deployable plan fixes. When enabled,
live correction runs through ``core.heal.aep.tier2_correction``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from env_defaults import env_aep_live_correction_enabled


def is_tier2_correct_firing_fix(fix: Any) -> bool:
    if not isinstance(fix, dict):
        return False
    return (
        str(fix.get("fix_type") or "").strip() == "correct_firing"
        or str(fix.get("fix_tier") or "").strip() == "correct_firing"
    )


def _unwrap_tags_client(tags_client: Any) -> Any:
    inner = getattr(tags_client, "_inner", None)
    return inner if inner is not None else tags_client


def tags_client_is_simulated(tags_client: Any) -> bool:
    """True for mock/test Tags clients (simulated Tier-2 is allowed)."""
    if tags_client is None:
        return False
    for client in (tags_client, _unwrap_tags_client(tags_client)):
        if bool(getattr(client, "is_mock", False)):
            return True
        # Read-only preview wrappers block unknown attrs; read mode from the inner client.
        inner = getattr(client, "_inner", client)
        if str(getattr(inner, "mode", "") or "").strip().lower() == "mock":
            return True
    return False


def aep_tier2_correction_available(*, tags_client: Any = None) -> bool:
    """True when Tier-2 firing correction may run (simulated or live flag on)."""
    if tags_client_is_simulated(tags_client):
        return True
    return env_aep_live_correction_enabled()


def partition_tier2_fixes(
    fixes: List[Dict[str, Any]],
    *,
    tags_client: Any = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Split deployable fixes from Tier-2 fixes blocked for live clients."""
    if aep_tier2_correction_available(tags_client=tags_client):
        return list(fixes or []), []
    deployable: List[Dict[str, Any]] = []
    manual: List[Dict[str, Any]] = []
    for fix in fixes or []:
        if not isinstance(fix, dict):
            continue
        if is_tier2_correct_firing_fix(fix):
            manual.append({**fix, "manual_fix_required": True})
        else:
            deployable.append(fix)
    return deployable, manual


def apply_aep_tier2_gate(
    heal_plan: Optional[Dict[str, Any]],
    *,
    tags_client: Any = None,
) -> Dict[str, Any]:
    """Return a copy of ``heal_plan`` with Tier-2 fixes gated for live clients."""
    plan = dict(heal_plan or {})
    deployable, manual = partition_tier2_fixes(list(plan.get("fixes") or []), tags_client=tags_client)
    plan["fixes"] = deployable
    plan["manual_fixes"] = manual
    plan["tier2_gate"] = {
        "live_correction_enabled": env_aep_live_correction_enabled(),
        "simulated": tags_client_is_simulated(tags_client),
        "tier2_available": aep_tier2_correction_available(tags_client=tags_client),
        "manual_fix_count": len(manual),
    }
    return plan


__all__ = [
    "aep_tier2_correction_available",
    "apply_aep_tier2_gate",
    "is_tier2_correct_firing_fix",
    "partition_tier2_fixes",
    "tags_client_is_simulated",
]
