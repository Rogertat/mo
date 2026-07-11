"""Backward-compatible entry point — canonical runner is ``db/migration/run_migration.py``."""

from __future__ import annotations

import runpy
from pathlib import Path

_MIGRATION_RUNNER = Path(__file__).resolve().parent / "db" / "migration" / "run_migration.py"

if __name__ == "__main__":
    runpy.run_path(str(_MIGRATION_RUNNER), run_name="__main__")
