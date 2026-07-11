"""Step 1 re-export — canonical logic lives in ``core.audit.engines.aep``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.engines.aep")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
