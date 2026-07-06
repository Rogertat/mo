"""Backward-compatible shim — use ``services.launch_auto_heal.core.gap_resolver``."""

import sys

from services.launch_auto_heal.core import gap_resolver as _impl

sys.modules[__name__] = _impl
