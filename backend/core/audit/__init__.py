"""audit package — orchestrator + presence exports (Step 2.8 names).

Keep this module lazy. Importing ``core.audit.diagnosis_capabilities`` (or any
other submodule) must not pull ``orchestrator`` at package import time, or
``models`` ↔ ``core.audit`` ↔ ``core.contract`` form a circular import.
"""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from core.audit.orchestrator import (
        AuditOrchestrator,
        ComprehensiveAuditService,
    )
    from core.audit.presence import AnalyticsPresenceService, AuditPresence

__all__ = [
    "AuditOrchestrator",
    "AuditPresence",
    "AnalyticsPresenceService",
    "ComprehensiveAuditService",
]

_EXPORTS = {
    "AuditOrchestrator": (
        "core.audit.orchestrator",
        "AuditOrchestrator",
    ),
    "ComprehensiveAuditService": (
        "core.audit.orchestrator",
        "ComprehensiveAuditService",
    ),
    "AnalyticsPresenceService": (
        "core.audit.presence",
        "AnalyticsPresenceService",
    ),
    "AuditPresence": ("core.audit.presence", "AuditPresence"),
}


def __getattr__(name: str) -> Any:
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr = target
    value = getattr(import_module(module_name), attr)
    globals()[name] = value
    return value
