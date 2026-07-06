"""Backward-compatible shim — use ``services.launch_auto_heal.core.scenario_registry``."""

import sys

from services.launch_auto_heal.core import scenario_registry as _impl

sys.modules[__name__] = _impl
