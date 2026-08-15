"""Tests for environments + host pre-publish validation (WBS 2.4)."""

import asyncio

import pytest
from fastapi import HTTPException

from core.platform.aep_websdk.environments import (
    environment_host_id,
    find_environment_by_stage,
    validate_publish_readiness,
)


def _env(stage, host_id=None):
    env = {"id": f"EN_{stage}", "attributes": {"stage": stage, "name": stage.title()}}
    if host_id:
        env["relationships"] = {"host": {"data": {"id": host_id, "type": "hosts"}}}
    return env


# --------------------------------------------------------------------------- #
# Pure validators
# --------------------------------------------------------------------------- #
def test_find_environment_by_stage():
    envs = [_env("development"), _env("staging", "HT1")]
    assert find_environment_by_stage(envs, "staging")["id"] == "EN_staging"
    assert find_environment_by_stage(envs, "production") is None
    assert find_environment_by_stage(None, "staging") is None


def test_environment_host_id():
    assert environment_host_id(_env("staging", "HT9")) == "HT9"
    assert environment_host_id(_env("staging")) == ""
    assert environment_host_id({"attributes": {"host_id": "HTx"}}) == "HTx"
    assert environment_host_id(None) == ""


def test_readiness_ready():
    res = validate_publish_readiness([_env("staging", "HT1")], "staging")
    assert res["ready"] is True
    assert res["environment_id"] == "EN_staging"
    assert res["host_id"] == "HT1"
    assert res["issues"] == []


def test_readiness_missing_environment():
    res = validate_publish_readiness([_env("development", "HT1")], "staging")
    assert res["ready"] is False
    assert "No 'staging' environment" in res["issues"][0]


def test_readiness_missing_host():
    res = validate_publish_readiness([_env("staging")], "staging")
    assert res["ready"] is False
    assert "no host assigned" in res["issues"][0]


# --------------------------------------------------------------------------- #
# Mock-integration
# --------------------------------------------------------------------------- #
def _service():
    from core.deploy.orchestrator import AutotagService

    return AutotagService()


def test_check_environments_ready(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"/environments": (200, {"data": [
        _env("development", "HT0"), _env("staging", "HT1"),
    ]})})
    res = asyncio.run(_service().check_websdk_environments("tok", aep_credentials, "PR1", "staging"))
    assert res["ready"] is True
    assert res["host_id"] == "HT1"


def test_check_environments_not_ready(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"/environments": (200, {"data": [_env("staging")]})})
    res = asyncio.run(_service().check_websdk_environments("tok", aep_credentials, "PR1", "staging"))
    assert res["ready"] is False
    assert res["issues"]


def test_check_environments_list_error_raises(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={"/environments": (500, {"error": "boom"})})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_service().check_websdk_environments("tok", aep_credentials, "PR1"))
    assert exc.value.status_code == 500
