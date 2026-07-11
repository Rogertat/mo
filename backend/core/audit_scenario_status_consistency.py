"""Compat shim — canonical module is ``core.audit.scenario_status_consistency``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.scenario_status_consistency")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
