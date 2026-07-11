"""Compat shim — canonical module is ``core.proof.runner``."""
from core.proof.runner import *  # noqa: F401,F403
from core.proof import runner as _mod

globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
