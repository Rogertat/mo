"""Backward-compatible shim — use ``services.launch_auto_heal.core.history``."""

import sys

from services.launch_auto_heal.core import history as _impl

sys.modules[__name__] = _impl
