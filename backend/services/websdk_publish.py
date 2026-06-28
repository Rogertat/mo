"""Build + publish the Web SDK Launch library — payload/parse helpers (WBS 2.3).

Creates a library and starts a build for the Web SDK resources. Pure helpers here
are unit-tested; the HTTP calls live in ``AutotagService.build_and_publish_websdk``
and run through a mocked Reactor transport. ``RealTagsClient.build_and_publish``
delegates to it.

NOTE: the full publish-to-staging *transition* (environment assignment + state
machine) and exact library-resource attachment reuse the existing, working
``create_launch_library`` / ``publish_launch_library_to_staging`` machinery at live
cutover. This focused build is mock-only and NOT yet live-validated.
"""

from __future__ import annotations

from typing import Any, Dict


def build_library_payload(name: str) -> Dict[str, Any]:
    """POST body for ``/properties/{id}/libraries``."""
    return {"data": {"type": "libraries", "attributes": {"name": name}}}


def build_library_build_payload() -> Dict[str, Any]:
    """POST body for ``/libraries/{id}/builds``."""
    return {"data": {"type": "builds"}}


def _extract_id(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    data = body.get("data")
    if isinstance(data, dict) and data.get("id"):
        return str(data["id"])
    if isinstance(data, list) and data and isinstance(data[0], dict) and data[0].get("id"):
        return str(data[0]["id"])
    if body.get("id"):
        return str(body["id"])
    return ""


def extract_library_id(body: Any) -> str:
    return _extract_id(body)


def extract_build_id(body: Any) -> str:
    return _extract_id(body)


def build_status_from_response(body: Any) -> str:
    """Read the build status from a Reactor build response; default 'pending'."""
    if isinstance(body, dict):
        data = body.get("data")
        if isinstance(data, dict):
            status = str((data.get("attributes") or {}).get("status") or "").strip()
            if status:
                return status
    return "pending"
