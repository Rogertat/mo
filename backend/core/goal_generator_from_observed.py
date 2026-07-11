"""Compat shim — canonical module is ``core.contract.goal_generator_from_observed``."""
import importlib as _importlib

_mod = _importlib.import_module("core.contract.goal_generator_from_observed")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
