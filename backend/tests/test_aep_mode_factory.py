"""Tests for AEP mode switch + factory (WBS 0.3).

Covers env_aep_mode() resolution, get_aep_client() per-mode selection, and the
async resolve_aep_client() that runs the preflight in 'auto' mode.
"""

import asyncio

import pytest
from fastapi import HTTPException

from env_defaults import env_aep_mode
from core.platform.aep_websdk.aep_client import (
    MockAEPClient,
    RealAEPClient,
    get_aep_client,
    resolve_aep_client,
)


class _Pre:
    """Minimal preflight stub exposing only aep_ready."""

    def __init__(self, ready):
        self.aep_ready = ready


class CountingService:
    """Fake probe service that counts authenticate() calls (to detect preflight runs)."""

    def __init__(self, *, token="tok", companies=None, tenant="_acme"):
        self._token = token
        self._companies = [{"id": "CO"}] if companies is None else companies
        self._tenant = tenant
        self.auth_calls = 0

    @staticmethod
    def _resolve(value):
        if isinstance(value, Exception):
            raise value
        return value

    async def authenticate(self, credentials):
        self.auth_calls += 1
        return self._resolve(self._token)

    async def list_reactor_companies(self, access_token, credentials):
        return self._resolve(self._companies)

    async def get_aep_tenant_id(self, access_token, credentials, sandbox_name):
        return self._resolve(self._tenant)


# --------------------------------------------------------------------------- #
# env_aep_mode
# --------------------------------------------------------------------------- #
def test_env_mode_defaults_to_auto(monkeypatch):
    monkeypatch.delenv("AEP_MODE", raising=False)
    assert env_aep_mode() == "auto"


@pytest.mark.parametrize("raw,expected", [
    ("mock", "mock"),
    ("live", "live"),
    ("auto", "auto"),
    ("Mock", "mock"),
    ("  live ", "live"),
    ("banana", "auto"),   # unknown -> auto (never silently live)
    ("", "auto"),         # blank -> default
])
def test_env_mode_normalisation(monkeypatch, raw, expected):
    monkeypatch.setenv("AEP_MODE", raw)
    assert env_aep_mode() == expected


# --------------------------------------------------------------------------- #
# get_aep_client (sync, decision given inputs)
# --------------------------------------------------------------------------- #
def test_factory_mock_mode():
    assert isinstance(get_aep_client(mode="mock"), MockAEPClient)


def test_factory_live_mode_builds_real_with_context():
    service = object()
    client = get_aep_client(
        mode="live", service=service, access_token="tok", credentials="creds", sandbox_name="sb"
    )
    assert isinstance(client, RealAEPClient)
    assert client._service is service
    assert client._token == "tok"
    assert client._sandbox == "sb"


def test_factory_auto_uses_preflight_ready():
    assert isinstance(get_aep_client(mode="auto", preflight=_Pre(True), access_token="t"), RealAEPClient)
    assert isinstance(get_aep_client(mode="auto", preflight=_Pre(False)), MockAEPClient)


def test_factory_auto_without_preflight_defaults_to_mock():
    assert isinstance(get_aep_client(mode="auto", preflight=None), MockAEPClient)


def test_factory_unknown_mode_treated_as_auto():
    # Unknown mode -> auto -> no preflight -> mock (safe default).
    assert isinstance(get_aep_client(mode="banana", preflight=None), MockAEPClient)


def test_factory_reads_env_when_mode_none(monkeypatch):
    monkeypatch.setenv("AEP_MODE", "mock")
    assert isinstance(get_aep_client(mode=None), MockAEPClient)
    monkeypatch.setenv("AEP_MODE", "live")
    assert isinstance(get_aep_client(mode=None, access_token="t"), RealAEPClient)


def test_factory_passes_mock_datastream_id():
    client = get_aep_client(mode="mock", mock_datastream_id="ds-xyz")
    assert isinstance(client, MockAEPClient)
    res = asyncio.run(client.create_datastream("n", "ds", "sc"))
    assert res["id"] == "ds-xyz"


# --------------------------------------------------------------------------- #
# resolve_aep_client (async, preflight-driven)
# --------------------------------------------------------------------------- #
def test_resolve_mock_mode_skips_preflight():
    service = CountingService()
    client = asyncio.run(resolve_aep_client("creds", "sb", mode="mock", service=service))
    assert isinstance(client, MockAEPClient)
    assert service.auth_calls == 0  # preflight not run in mock mode


def test_resolve_live_mode_skips_preflight_and_wraps_token():
    service = CountingService()
    client = asyncio.run(
        resolve_aep_client("creds", "sb", mode="live", service=service, access_token="tok")
    )
    assert isinstance(client, RealAEPClient)
    assert service.auth_calls == 0
    assert client._token == "tok"
    assert client._service is service


def test_resolve_auto_goes_live_when_preflight_ready():
    service = CountingService(tenant="_acme")  # all green -> aep_ready True
    client = asyncio.run(
        resolve_aep_client("creds", "xerago3", mode="auto", service=service, access_token="tok")
    )
    assert isinstance(client, RealAEPClient)
    assert service.auth_calls == 1  # preflight ran once
    assert client._service is service


def test_resolve_auto_falls_back_to_mock_when_platform_403():
    # Reproduces today's state: token + reactor OK, AEP Platform 403 -> mock.
    service = CountingService(
        tenant=HTTPException(status_code=403, detail="Api Key is invalid")
    )
    client = asyncio.run(resolve_aep_client("creds", "xerago3", mode="auto", service=service))
    assert isinstance(client, MockAEPClient)
    assert service.auth_calls == 1


def test_resolve_default_mode_is_auto(monkeypatch):
    monkeypatch.delenv("AEP_MODE", raising=False)
    service = CountingService(tenant=HTTPException(status_code=403, detail="nope"))
    client = asyncio.run(resolve_aep_client("creds", "xerago3", service=service))
    assert isinstance(client, MockAEPClient)
