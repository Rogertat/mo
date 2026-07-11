"""Compat shim — canonical module is ``db.query.analytics_presence_queries``."""
import importlib as _importlib

_mod = _importlib.import_module("db.query.analytics_presence_queries")
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
