"""Backward-compatible shim — use ``services.launch_auto_heal.orchestrator.interaction_heal_orchestrator``."""

import sys

from services.launch_auto_heal.orchestrator import interaction_heal_orchestrator as _impl

sys.modules[__name__] = _impl
