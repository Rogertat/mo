"""Compat shim — canonical module is ``core.platform.gtm.data_layer``."""
import importlib as _importlib

_mod = _importlib.import_module("core.platform.gtm.data_layer")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
