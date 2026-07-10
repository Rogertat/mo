"""Backward-compatible entry point for running migrations in backend/migrations/."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

_MIGRATION_RUNNER = Path(__file__).resolve().parent / "db" / "migration" / "run_migration.py"

if __name__ == "__main__":
    runpy.run_path(str(_MIGRATION_RUNNER), run_name="__main__")
