"""Canonical AEP execution mode — live vs simulated (Release 8).

Single source of truth for whether Adobe writes run against real Platform/Reactor
APIs or deterministic mocks. User-facing label is *simulated*; backend clients may
still expose ``is_mock`` / ``mode == "mock"``.
"""

from __future__ import annotations

from typing import Any, Optional

LIVE = "live"
SIMULATED = "simulated"

STRICT_LIVE_BINDING_ERROR = (
    "This configuration uses a real Adobe datastream, but AEP Platform access is "
    "simulated in this environment. Connect live AEP (check preflight / AEP_MODE) "
    "and save configuration again before applying heals that bind the datastream."
)


def _client_is_simulated(client: Any) -> bool:
    if client is None:
        return False
    if bool(getattr(client, "is_mock", False)):
        return True
    # Prefer the wrapped live/mock client (e.g. ReadOnlyTagsClient._inner) so we never
    # need to getattr write-guarded attributes on the wrapper after a live inner check.
    inner = getattr(client, "_inner", None)
    if inner is not None and inner is not client:
        return _client_is_simulated(inner)
    mode = str(getattr(client, "mode", "") or "").strip().lower()
    return mode == "mock"


def resolve_execution_mode(*, aep_client: Any = None, tags_client: Any = None) -> str:
    """Return ``live`` or ``simulated`` for combined AEP heal execution."""
    if _client_is_simulated(tags_client) or _client_is_simulated(aep_client):
        return SIMULATED
    return LIVE


def heal_requires_live_platform_binding(*, datastream_id: str, dataset_id: str) -> bool:
    """True when heal will attempt a real datastream ↔ dataset bind."""
    from core.platform.aep_websdk.config import is_placeholder_datastream_id

    return (
        not is_placeholder_datastream_id(datastream_id)
        and bool(str(dataset_id or "").strip())
    )


def assert_live_binding_allowed(
    *,
    aep_client: Any,
    datastream_id: str,
    dataset_id: str,
) -> None:
    """Raise when a customer datastream bind would run through a mock AEP client."""
    if not heal_requires_live_platform_binding(datastream_id=datastream_id, dataset_id=dataset_id):
        return
    if _client_is_simulated(aep_client):
        raise ValueError(STRICT_LIVE_BINDING_ERROR)


def live_binding_blocked_reason(
    *,
    aep_client: Any,
    datastream_id: str,
    dataset_id: str,
) -> Optional[str]:
    try:
        assert_live_binding_allowed(
            aep_client=aep_client,
            datastream_id=datastream_id,
            dataset_id=dataset_id,
        )
    except ValueError as exc:
        return str(exc)
    return None


__all__ = [
    "LIVE",
    "SIMULATED",
    "STRICT_LIVE_BINDING_ERROR",
    "resolve_execution_mode",
    "heal_requires_live_platform_binding",
    "assert_live_binding_allowed",
    "live_binding_blocked_reason",
]
