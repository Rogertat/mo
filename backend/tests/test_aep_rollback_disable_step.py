"""The rollback disable step must return the revision the PATCH minted.

Live 2026-07-12: ``meta.action=revise`` commits the disable into a NEW
revision and leaves the head clean — routing the result through the generic
``revise_launch_resource`` then raised 400 "no unpublished changes to include
in a library" on every AEP rollback. The step now reads the revision straight
from the PATCH response (with a list-revisions fallback).
"""

import asyncio

import httpx


def test_disable_returns_the_patch_minted_revision(adobe_http_mock, aep_credentials):
    from core.deploy.orchestrator import AutotagService

    calls = {"patched": 0, "revise_listed": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url, method = str(request.url), request.method
        if method == "GET" and url.endswith("/rules/RLhead"):
            return httpx.Response(200, json={
                "data": {
                    "id": "RLhead",
                    "type": "rules",
                    "attributes": {"name": "AEP Heal - Click: Open search [8291d1]", "dirty": False, "revision_number": 0, "enabled": True},
                    "relationships": {"origin": {"data": {"id": "RLhead", "type": "rules"}}},
                }
            })
        if method == "PATCH" and url.endswith("/rules/RLhead"):
            calls["patched"] += 1
            # meta.action=revise: Reactor answers with the NEW revision.
            return httpx.Response(200, json={
                "data": {
                    "id": "RLrev2",
                    "type": "rules",
                    "attributes": {"name": "AEP Heal - Click: Open search [8291d1]", "dirty": False, "revision_number": 2, "enabled": False},
                }
            })
        if "revisions" in url:
            calls["revise_listed"] += 1
            return httpx.Response(200, json={"data": []})
        return httpx.Response(404, json={"unmatched": url})

    adobe_http_mock(handler)
    revised = asyncio.run(
        AutotagService().disable_launch_resource_for_rollback(
            "tok", aep_credentials, "rules", "RLhead"
        )
    )
    assert revised == "RLrev2"
    assert calls["patched"] == 1
    # No fallback needed when the PATCH response carries the revision.
    assert calls["revise_listed"] == 0
