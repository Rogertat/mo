"""Meta-tests for the shared AEP test harness + CI gate (WBS 0.5).

Proves the reusable conftest fixtures work and that the `live` marker is
registered (so live tests are deselected by default rather than erroring under
--strict-markers).
"""

import asyncio

from core.platform.launch.preflight import run_preflight


def test_adobe_http_mock_drives_preflight(adobe_http_mock, aep_credentials):
    """The shared HTTP mock can reproduce the verified live state end-to-end."""
    adobe_http_mock(routes={
        "ims/token/v3": (200, {"access_token": "tok"}),
        "/companies": (200, {"data": [{"id": "CO123"}]}),
        "schemaregistry/stats": (403, {"message": "Api Key is invalid"}),
    })

    result = asyncio.run(run_preflight(aep_credentials, "xerago3"))

    assert result.ims is True
    assert result.reactor is True
    assert result.platform is False
    assert result.reactor_ready is True
    assert result.aep_ready is False


def test_adobe_http_mock_switched_on(adobe_http_mock, aep_credentials):
    adobe_http_mock(routes={
        "ims/token/v3": (200, {"access_token": "tok"}),
        "/companies": (200, {"data": [{"id": "CO123"}]}),
        "schemaregistry/stats": (200, {"tenantId": "_acme"}),
    })

    result = asyncio.run(run_preflight(aep_credentials, "xerago3"))
    assert result.aep_ready is True
    assert result.tenant_id == "_acme"


def test_mock_aep_client_fixture(mock_aep_client):
    assert mock_aep_client.is_mock is True
    assert asyncio.run(mock_aep_client.get_tenant_id()) == "_acme"


def test_live_marker_is_registered(request):
    markers = list(request.config.getini("markers"))
    names = {m.split(":", 1)[0].strip() for m in markers}
    assert "live" in names
    assert "live_aep" in names
    assert "live_reactor" in names
