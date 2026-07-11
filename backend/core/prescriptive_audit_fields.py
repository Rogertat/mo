"""Compat shim — canonical module is ``core.audit.prescriptive_audit_fields``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.prescriptive_audit_fields")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
