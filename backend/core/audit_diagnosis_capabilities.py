"""Compat shim — canonical module is ``core.audit.diagnosis_capabilities``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.diagnosis_capabilities")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
