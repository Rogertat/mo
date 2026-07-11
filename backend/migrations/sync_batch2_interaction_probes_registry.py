"""Compat shim — canonical migration is ``db.migration.sync_batch2_interaction_probes_registry``."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

_TARGET = Path(__file__).resolve().parent.parent / "db" / "migration" / "sync_batch2_interaction_probes_registry.py"

if __name__ == "__main__":
    runpy.run_path(str(_TARGET), run_name="__main__")
else:
    _mod = runpy.run_path(str(_TARGET), run_name="_migration_shim")
    globals().update({k: v for k, v in _mod.items() if not str(k).startswith("_")})
