"""Compat shim — canonical module is ``core.contract.blueprint.defaults``."""
import importlib as _importlib

_mod = _importlib.import_module("core.contract.blueprint.defaults")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
