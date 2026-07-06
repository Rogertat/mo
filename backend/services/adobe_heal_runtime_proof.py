"""Backward-compatible shim — use ``services.launch_auto_heal.core.runtime_proof``."""

import sys

from services.launch_auto_heal.core import runtime_proof as _impl

sys.modules[__name__] = _impl
