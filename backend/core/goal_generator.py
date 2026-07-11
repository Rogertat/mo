"""Compat shim — canonical module is ``core.contract.goal_generator``."""
import importlib as _importlib

_mod = _importlib.import_module("core.contract.goal_generator")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
