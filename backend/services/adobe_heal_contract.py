"""Backward-compatible shim — use ``services.launch_auto_heal.core.contract_bridge``."""

import sys

from services.launch_auto_heal.core import contract_bridge as _impl

sys.modules[__name__] = _impl
