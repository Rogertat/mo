"""CDP browser health helpers."""

from __future__ import annotations

from typing import Any, Dict


def browser_health_snapshot(*, active_leases: int, max_slots: int) -> Dict[str, Any]:
    return {
        "active_leases": int(active_leases),
        "max_slots": int(max_slots),
        "saturated": int(active_leases) >= int(max_slots),
    }
