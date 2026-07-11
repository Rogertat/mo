"""Compat shim — canonical migration is ``db.migration.add_library_build_fields_to_configure_table``."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

_TARGET = Path(__file__).resolve().parent.parent / "db" / "migration" / "add_library_build_fields_to_configure_table.py"

if __name__ == "__main__":
    runpy.run_path(str(_TARGET), run_name="__main__")
else:
    _mod = runpy.run_path(str(_TARGET), run_name="_migration_shim")
    globals().update({k: v for k, v in _mod.items() if not str(k).startswith("_")})
