"""Adobe credential normalization for Reactor API requests."""

import json

import httpx
import pytest
from fastapi import HTTPException

from core.platform.launch.integrity import format_analytics_discovery_error
from core.deploy.orchestrator import (
    AdobeCredentials,
    DEFAULT_ADOBE_OAUTH_SCOPES,
    REACTOR_NO_AVAILABLE_ORGS_DETAIL,
    format_implementation_error,
    format_reactor_api_error,
    normalize_ims_origin,
    resolve_adobe_credentials_from_storage,
    validate_launch_reactor_credentials,
)


def test_format_analytics_discovery_error_maps_invalid_api_key():
    detail = format_analytics_discovery_error(
        403,
        '{"error_code":"403003","message":"Api Key is invalid"}',
    )
    assert "403003" in detail
    assert "Analytics API" in detail


def test_adobe_credentials_strip_leading_whitespace_from_ims_org():
    creds = AdobeCredentials(
        client_secret=" secret ",
        api_key=" client-id ",
        ims_org=" 71A2F92C57DB73627F000101@AdobeOrg",
        technical_account_id="account",
        company_id=" CO1234567890ABCDEF0123456789ABCD ",
    )
    assert creds.ims_org == "71A2F92C57DB73627F000101@AdobeOrg"
    assert creds.company_id == "CO1234567890ABCDEF0123456789ABCD"
    assert creds.api_key == "client-id"
    assert creds.client_secret == "secret"


def test_resolve_adobe_credentials_reads_scope_singular_from_saved_schema():
    creds = resolve_adobe_credentials_from_storage(
        {
            "client_id": "api-key",
            "client_secret": "secret",
            "organization_id": "71A2F92C57DB73627F000101@AdobeOrg",
            "company_id": "CO1234567890ABCDEF0123456789ABCD",
            "scope": "openid,AdobeID,read_organizations,additional_info.projectedProductContext",
        }
    )
    assert creds.api_key == "api-key"
    assert creds.ims_org == "71A2F92C57DB73627F000101@AdobeOrg"
    assert creds.company_id == "CO1234567890ABCDEF0123456789ABCD"
    assert "additional_info.projectedProductContext" in creds.scopes


def test_resolve_adobe_credentials_prefers_client_id_over_legacy_api_key():
    creds = resolve_adobe_credentials_from_storage(
        {
            "client_id": "current-client-id",
            "api_key": "stale-legacy-api-key",
            "client_secret": "secret",
            "organization_id": "org@AdobeOrg",
            "company_id": "COabc",
        }
    )
    assert creds.api_key == "current-client-id"


def test_resolve_adobe_credentials_prefers_scopes_plural_when_present():
    creds = resolve_adobe_credentials_from_storage(
        {
            "api_key": "api-key",
            "client_secret": "secret",
            "ims_org": "org@AdobeOrg",
            "scopes": "scope-from-plural",
            "scope": "scope-from-singular",
            "company_id": "COabc",
        }
    )
    assert creds.scopes == "scope-from-plural"


def test_resolve_adobe_credentials_uses_full_default_when_scope_missing():
    creds = resolve_adobe_credentials_from_storage(
        {
            "client_id": "api-key",
            "client_secret": "secret",
            "organization_id": "org@AdobeOrg",
            "company_id": "COabc",
        }
    )
    assert creds.scopes == DEFAULT_ADOBE_OAUTH_SCOPES


def test_validate_launch_reactor_credentials_requires_org_and_company():
    with pytest.raises(HTTPException) as exc_info:
        validate_launch_reactor_credentials(
            resolve_adobe_credentials_from_storage(
                {
                    "client_id": "api-key",
                    "client_secret": "secret",
                }
            )
        )
    assert exc_info.value.status_code == 400
    assert "Organization ID" in str(exc_info.value.detail)
    assert "Company ID" in str(exc_info.value.detail)


def test_normalize_ims_origin_accepts_host_or_https_url():
    assert normalize_ims_origin("ims-na1.adobelogin.com") == "https://ims-na1.adobelogin.com"
    assert normalize_ims_origin("https://ims-na1.adobelogin.com") == "https://ims-na1.adobelogin.com"
    assert normalize_ims_origin("https://ims-na1.adobelogin.com/") == "https://ims-na1.adobelogin.com"


def test_resolve_adobe_credentials_reads_ims_origin_from_schema():
    creds = resolve_adobe_credentials_from_storage(
        {
            "client_id": "api-key",
            "client_secret": "secret",
            "organization_id": "org@AdobeOrg",
            "company_id": "COabc",
            "ims": "https://ims-na1.adobelogin.com",
        }
    )
    assert creds.ims == "ims-na1.adobelogin.com"


def test_format_reactor_api_error_maps_no_available_orgs():
    body = json.dumps(
        {
            "errors": [
                {
                    "code": "no-available-orgs",
                    "title": "No Available Orgs",
                    "detail": "User ID example@techacct.adobe.com is not authorized for Launch access with any organizations",
                }
            ]
        }
    )
    assert format_reactor_api_error("Failed to load Adobe Launch property", body) == (
        REACTOR_NO_AVAILABLE_ORGS_DETAIL
    )


def test_format_implementation_error_uses_http_exception_detail():
    exc = HTTPException(
        status_code=500,
        detail="Client data layer extension not found for data element creation.",
    )
    assert (
        format_implementation_error(exc)
        == "Client data layer extension not found for data element creation."
    )


def test_format_implementation_error_maps_empty_connect_timeout():
    exc = httpx.ConnectTimeout(
        "",
        request=httpx.Request("POST", "https://reactor.adobe.io/rules"),
    )
    message = format_implementation_error(exc)
    assert "ConnectTimeout" in message
    assert "retry Auto Heal" in message
