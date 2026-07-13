"""Step 3.5 re-export — canonical GTM audit lives in ``core.audit.engines.gtm``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.engines.gtm")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
