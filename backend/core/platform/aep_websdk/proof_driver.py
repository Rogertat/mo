"""Step 1 re-export — canonical logic lives in ``core.heal.aep.proof_driver``."""
import importlib as _importlib

_mod = _importlib.import_module("core.heal.aep.proof_driver")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
