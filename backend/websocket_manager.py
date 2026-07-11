"""Compat shim — canonical module is ``core.realtime.websocket_manager``."""
from core.realtime.websocket_manager import *  # noqa: F401,F403
from core.realtime import websocket_manager as _mod

globals().update({k: v for k, v in vars(_mod).items() if not k.startswith("__")})
