"""Compat shim — canonical module is ``controllers.diagnosis_controller``."""
from controllers.diagnosis_controller import *  # noqa: F401,F403
from controllers import diagnosis_controller as _controller

# Re-export private helpers (tests/callers may patch routers.*._*)
globals().update(
    {k: v for k, v in vars(_controller).items() if not k.startswith("__")}
)

__all__ = [k for k in globals() if not k.startswith("_") or k == "router"]
