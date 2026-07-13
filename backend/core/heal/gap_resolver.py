"""Shared heal gap resolver — re-exports Launch gap resolver (Step 1 seam).

Canonical logic lives in ``core.heal.launch.core.gap_resolver``. Unification
across platforms is Step 3; this module is the shared import path from the
target layout.
"""

from core.heal.launch.core.gap_resolver import *  # noqa: F403
from core.heal.launch.core.gap_resolver import __all__  # noqa: F401
