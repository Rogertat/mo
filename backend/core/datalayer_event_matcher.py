"""Compat shim — canonical module is ``core.contract.datalayer_event_matcher``."""
import importlib as _importlib

_mod = _importlib.import_module("core.contract.datalayer_event_matcher")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
