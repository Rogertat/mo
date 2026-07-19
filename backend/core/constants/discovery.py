"""Interaction discovery mode constants."""
import os

VALID_DISCOVERY_MODES = frozenset({"off", "inventory_only", "prescriptive"})
DEFAULT_DISCOVERY_MODE = "prescriptive"


def interaction_discovery_limit(kind: str, default: int) -> int:
    """Return a per-collector limit; zero collects every visible match."""
    env_name = f"AUDIT_DISCOVERY_MAX_{str(kind or '').strip().upper()}"
    try:
        return max(0, int(os.getenv(env_name, str(default))))
    except (TypeError, ValueError):
        return default
