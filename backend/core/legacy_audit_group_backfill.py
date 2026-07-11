"""Compat shim — canonical module is ``core.audit.legacy_group_backfill``."""
import importlib as _importlib

_mod = _importlib.import_module("core.audit.legacy_group_backfill")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
