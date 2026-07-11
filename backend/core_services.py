"""Compat shim — canonical modules live under ``core.validate``."""
from core.validate.orchestrator import *  # noqa: F401,F403
from core.validate import orchestrator as _orch

globals().update({k: v for k, v in vars(_orch).items() if not k.startswith('__')})
