"""Compat shim — canonical module is ``core.contract.blueprint.models``."""
import importlib as _importlib

_mod = _importlib.import_module("core.contract.blueprint.models")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
