"""Backward-compatible shim — use ``services.launch_auto_heal.core.validation_logging``."""

import sys

from services.launch_auto_heal.core import validation_logging as _impl

sys.modules[__name__] = _impl
