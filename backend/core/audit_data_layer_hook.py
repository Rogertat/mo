"""Compat shim — canonical module is ``core.audit.data_layer_hook``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.data_layer_hook")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
