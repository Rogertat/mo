"""Deploy preflight surface (Step 2.8 F.3).

``PreflightService`` lives in ``core.platform.launch.preflight`` (read-only Adobe
probe). Architecture §5 renames it to ``IPreflightChecker``; this module is the
canonical import path for the alias.
"""

from __future__ import annotations

from core.platform.launch.preflight import (
    PreflightCheck,
    PreflightResult,
    PreflightService,
    run_preflight,
)

# Architecture §5 / F.3 — Protocol rename (alias only; no behavior change).
IPreflightChecker = PreflightService

__all__ = [
    "IPreflightChecker",
    "PreflightCheck",
    "PreflightResult",
    "PreflightService",
    "run_preflight",
]
