"""Rollback orchestrator — delegates to platform rollback modules (Step 1).

Callers keep using platform-specific entrypoints; this module is the shared
import path from the target layout. Unification of dispatch is Step 2+.
"""

from __future__ import annotations

from core.platform.gtm.rollback import execute_gtm_rollback
from core.platform.launch.rollback import execute_adobe_rollback

__all__ = ["execute_adobe_rollback", "execute_gtm_rollback"]
