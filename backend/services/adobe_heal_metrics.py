"""Backward-compatible shim — use ``services.launch_auto_heal.core.metrics_matcher``."""

import sys

from services.launch_auto_heal.core import metrics_matcher as _impl

sys.modules[__name__] = _impl
