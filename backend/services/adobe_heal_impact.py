"""Backward-compatible shim — use ``services.launch_auto_heal.core.impact``."""

import sys

from services.launch_auto_heal.core import impact as _impl

sys.modules[__name__] = _impl
