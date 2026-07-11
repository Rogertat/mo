"""Compat shim — canonical migration is ``db.migration.drop_detection_status_from_audit_interaction_filter_keys``."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

_TARGET = Path(__file__).resolve().parent.parent / "db" / "migration" / "drop_detection_status_from_audit_interaction_filter_keys.py"

if __name__ == "__main__":
    runpy.run_path(str(_TARGET), run_name="__main__")
else:
    _mod = runpy.run_path(str(_TARGET), run_name="_migration_shim")
    globals().update({k: v for k, v in _mod.items() if not str(k).startswith("_")})
