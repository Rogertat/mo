"""Tests for the read-only Adobe preflight probe (WBS 0.1).

Covers:
  * Unit: probe logic against an injectable fake service (parse 200/403/network).
  * Mock-integration: the real ``AutotagService`` + ``httpx.MockTransport`` reproducing
    the verified live state (token + Reactor OK, AEP Platform 403) and the switched-on state.
"""

import asyncio

import httpx
import pytest
from fastapi import HTTPException

from core.platform.launch.preflight import (
    PreflightCheck,
    PreflightResult,
    preflight_banner_payload,
    run_preflight,
)


# --------------------------------------------------------------------------- #
# Fake service for unit tests
# --------------------------------------------------------------------------- #
_SENTINEL = object()


class FakeService:
    """Injectable stand-in for AutotagService. Any field set to an Exception is raised."""

    def __init__(self, *, token="tok", companies=None, tenant="_tenantns"):
        self._token = token
        self._companies = [] if companies is None else companies
        self._tenant = tenant

    @staticmethod
    def _resolve(value):
        if isinstance(value, Exception):
            raise value
        return value

    async def authenticate(self, credentials):
        return self._resolve(self._token)

    async def list_reactor_companies(self, access_token, credentials):
        return self._resolve(self._companies)

    async def get_aep_tenant_id(self, access_token, credentials, sandbox_name):
        return self._resolve(self._tenant)


def _run(service, sandbox="xerago3"):
    return asyncio.run(run_preflight(credentials=object(), sandbox_name=sandbox, service=service))


# --------------------------------------------------------------------------- #
# Unit tests
# --------------------------------------------------------------------------- #
def test_all_green_marks_every_flag_ready():
    service = FakeService(companies=[{"id": "CO1"}, {"id": "CO2"}], tenant="_acme")
    result = _run(service)

    assert result.ims is True
    assert result.reactor is True
    assert result.platform is True
    assert result.sandbox is True
    assert result.tenant_id == "_acme"
    assert result.company_count == 2
    assert result.aep_ready is True
    assert result.reactor_ready is True
    assert result.sandbox_name == "xerago3"


def test_ims_failure_short_circuits_remaining_probes():
    service = FakeService(token=HTTPException(status_code=400, detail="Authentication failed: bad secret"))
    result = _run(service)

    assert result.ims is False
    assert result.reactor is False
    assert result.platform is False
    assert result.aep_ready is False
    assert result.reactor_ready is False
    # Only the IMS step ran.
    assert set(result.checks) == {"ims"}
    assert result.checks["ims"].status_code == 400
    assert "Authentication failed" in result.checks["ims"].detail


def test_platform_403_not_entitled_keeps_reactor_ready():
    """Reproduces the verified live state: keys work for Tags but not AEP Platform."""
    service = FakeService(
        companies=[{"id": "CO1"}],
        tenant=HTTPException(
            status_code=403,
            detail='Failed to retrieve tenant ID: {"error_code":"403003","message":"Api Key is invalid"}',
        ),
    )
    result = _run(service)

    assert result.ims is True
    assert result.reactor is True
    assert result.platform is False
    assert result.sandbox is False
    assert result.aep_ready is False
    assert result.reactor_ready is True
    assert result.checks["platform"].status_code == 403
    assert "Api Key is invalid" in result.checks["platform"].detail


def test_reactor_failure_does_not_block_platform():
    service = FakeService(
        companies=HTTPException(status_code=403, detail="Adobe Launch access is not authorized"),
        tenant="_acme",
    )
    result = _run(service)

    assert result.ims is True
    assert result.reactor is False
    assert result.company_count == 0
    assert result.platform is True
    assert result.sandbox is True
    assert result.aep_ready is True
    assert result.reactor_ready is False


def test_sandbox_specific_error_marks_platform_true_sandbox_false():
    service = FakeService(
        companies=[{"id": "CO1"}],
        tenant=HTTPException(status_code=404, detail="The sandbox 'xerago3' could not be found"),
    )
    result = _run(service)

    assert result.platform is True
    assert result.sandbox is False
    assert result.aep_ready is False


def test_network_error_is_captured_without_status():
    service = FakeService(tenant=httpx.ConnectError("connection refused"))
    result = _run(service)

    assert result.platform is False
    assert result.checks["platform"].status_code is None
    assert "connection refused" in result.checks["platform"].detail
    assert result.aep_ready is False


def test_to_dict_is_serialisable_and_complete():
    service = FakeService(companies=[{"id": "CO1"}], tenant="_acme")
    data = _run(service).to_dict()

    assert data["ims"] is True and data["aep_ready"] is True
    assert data["tenant_id"] == "_acme"
    assert data["company_count"] == 1
    assert data["checks"]["platform"] == {"ok": True, "status_code": 200, "detail": ""}


def test_probe_never_raises_even_when_everything_fails():
    boom = RuntimeError("kaboom")
    service = FakeService(token=boom)
    # Should not raise — failures are captured into the result.
    result = _run(service)
    assert isinstance(result, PreflightResult)
    assert result.ims is False


# --------------------------------------------------------------------------- #
# Mock-integration: real AutotagService + httpx.MockTransport (fake 200/403)
# --------------------------------------------------------------------------- #
def _install_mock_transport(monkeypatch, stats_status, stats_json):
    import core.deploy.orchestrator

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "ims/token/v3" in url:
            return httpx.Response(200, json={"access_token": "tok_abc", "expires_in": 3600})
        if url.rstrip("/").endswith("/companies"):
            return httpx.Response(
                200,
                json={"data": [{"id": "CO123", "attributes": {"org_id": "ORG@AdobeOrg"}}]},
            )
        if "schemaregistry/stats" in url:
            return httpx.Response(stats_status, json=stats_json)
        return httpx.Response(404, json={"error": "unexpected", "url": url})

    real_async_client = httpx.AsyncClient  # capture before patching to avoid recursion

    def make_client(*args, **kwargs):
        kwargs.pop("transport", None)
        return real_async_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(core.deploy.orchestrator.httpx, "AsyncClient", make_client)


@pytest.fixture
def credentials():
    from core.deploy.orchestrator import AdobeCredentials

    return AdobeCredentials(
        client_secret="secret",
        api_key="client-id",
        ims_org="ORG@AdobeOrg",
        technical_account_id="account@techacct.adobe.com",
        company_id="CO123",
    )


def test_integration_reproduces_verified_live_state(monkeypatch, credentials):
    """token OK + Reactor OK + AEP Platform 403 -> reactor_ready, NOT aep_ready."""
    _install_mock_transport(
        monkeypatch,
        stats_status=403,
        stats_json={"error_code": "403003", "message": "Api Key is invalid"},
    )

    result = asyncio.run(run_preflight(credentials, "xerago3"))

    assert result.ims is True
    assert result.reactor is True
    assert result.company_count == 1
    assert result.platform is False
    assert result.sandbox is False
    assert result.aep_ready is False
    assert result.reactor_ready is True
    assert result.checks["platform"].status_code == 403


def test_integration_switched_on_state(monkeypatch, credentials):
    """When AEP entitlement is added (stats 200) -> aep_ready flips True, no code change."""
    _install_mock_transport(
        monkeypatch,
        stats_status=200,
        stats_json={"tenantId": "_acme"},
    )

    result = asyncio.run(run_preflight(credentials, "xerago3"))

    assert result.ims is True
    assert result.reactor is True
    assert result.platform is True
    assert result.sandbox is True
    assert result.tenant_id == "_acme"
    assert result.aep_ready is True


# --------------------------------------------------------------------------- #
# preflight_banner_payload (WBS 1.6)
# --------------------------------------------------------------------------- #
def test_banner_payload_connected_is_quiet_success():
    result = PreflightResult(
        sandbox_name="xerago3", ims=True, reactor=True, platform=True, sandbox=True, tenant_id="_acme"
    )
    payload = preflight_banner_payload(result)
    assert payload["connected"] is True
    assert payload["severity"] == "success"
    assert payload["sandbox_name"] == "xerago3"


def test_banner_payload_not_connected_warns_with_next_action():
    result = PreflightResult(
        sandbox_name="xerago3",
        ims=True,
        reactor=True,
        platform=False,
        sandbox=False,
        checks={"platform": PreflightCheck(ok=False, status_code=403, detail="Api Key is invalid")},
    )
    payload = preflight_banner_payload(result)
    assert payload["connected"] is False
    assert payload["severity"] == "warning"
    assert "simulated" in payload["title"]
    assert "Experience Platform" in payload["message"]
    assert "Adobe Experience Platform API" in payload["next_action"]
