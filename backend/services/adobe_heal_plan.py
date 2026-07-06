"""Backward-compatible shim — use ``services.launch_auto_heal.core.deploy_plan``."""

import sys

from services.launch_auto_heal.core import deploy_plan as _impl

sys.modules[__name__] = _impl
