"""Compat shim — canonical module is ``core.audit.workflow_timing``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.workflow_timing")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
