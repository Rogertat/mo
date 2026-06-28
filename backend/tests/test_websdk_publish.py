"""Tests for Web SDK library build + publish (WBS 2.3).

Unit: pure payload/parse builders. Mock-integration: AutotagService.build_and_publish_websdk
(create library -> build) via a mocked Reactor transport. NO live Reactor write is fired.
"""

import asyncio

import pytest
from fastapi import HTTPException

from services.websdk_publish import (
    build_library_payload,
    build_status_from_response,
    extract_build_id,
    extract_library_id,
)


# --------------------------------------------------------------------------- #
# Pure builders
# --------------------------------------------------------------------------- #
def test_library_payload():
    payload = build_library_payload("Web SDK Library (staging)")
    assert payload["data"]["type"] == "libraries"
    assert payload["data"]["attributes"]["name"] == "Web SDK Library (staging)"


@pytest.mark.parametrize("extractor", [extract_library_id, extract_build_id])
def test_id_extractors(extractor):
    assert extractor({"data": {"id": "X1"}}) == "X1"
    assert extractor({"data": [{"id": "X2"}]}) == "X2"
    assert extractor({"id": "X3"}) == "X3"
    assert extractor({}) == ""


def test_build_status():
    assert build_status_from_response({"data": {"attributes": {"status": "succeeded"}}}) == "succeeded"
    assert build_status_from_response({"data": {"attributes": {}}}) == "pending"
    assert build_status_from_response({}) == "pending"
    assert build_status_from_response("x") == "pending"


# --------------------------------------------------------------------------- #
# Mock-integration
# --------------------------------------------------------------------------- #
def _service():
    from autotag_main import AutotagService

    return AutotagService()


def test_build_and_publish_success(adobe_http_mock, aep_credentials):
    # Route order: "/builds" (more specific) before "/libraries" (the build URL contains both).
    adobe_http_mock(routes={
        "/builds": (201, {"data": {"id": "BLD9", "attributes": {"status": "succeeded"}}}),
        "/libraries": (201, {"data": {"id": "LB9"}}),
    })
    res = asyncio.run(_service().build_and_publish_websdk("tok", aep_credentials, "PR1", "staging"))
    assert res["library_id"] == "LB9"
    assert res["build_id"] == "BLD9"
    assert res["status"] == "succeeded"
    assert res["environment"] == "staging"


def test_build_and_publish_library_error_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"/libraries": (500, {"error": "boom"})})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().build_and_publish_websdk("tok", aep_credentials, "PR1"))
    assert exc.value.status_code == 500


def test_build_and_publish_build_error_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={
        "/builds": (500, {"error": "boom"}),
        "/libraries": (201, {"data": {"id": "LB9"}}),
    })
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().build_and_publish_websdk("tok", aep_credentials, "PR1"))
    assert exc.value.status_code == 500
