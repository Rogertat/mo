"""Compat shim — canonical module is ``core.contract.payload_path_resolver``."""
import importlib as _importlib

_mod = _importlib.import_module("core.contract.payload_path_resolver")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
