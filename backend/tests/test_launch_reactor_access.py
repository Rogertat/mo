"""Launch Reactor company/property access validation."""

import pytest
from fastapi import HTTPException

from core.deploy.orchestrator import (
    AdobeCredentials,
    AutotagService,
    REACTOR_COMPANY_ORG_MISMATCH_DETAIL,
    REACTOR_NO_AVAILABLE_ORGS_DETAIL,
    _property_company_id,
)


def _credentials(**overrides):
    base = {
        "client_secret": "secret",
        "api_key": "client-id",
        "ims_org": "71A2F92C57DB73627F000101@AdobeOrg",
        "technical_account_id": "account@techacct.adobe.com",
        "company_id": "CO1234567890ABCDEF0123456789ABCD",
    }
    base.update(overrides)
    return AdobeCredentials(**base)


def test_property_company_id_reads_relationship():
    row = {
        "id": "PRabc",
        "relationships": {
            "company": {"data": {"id": "COcompany", "type": "companies"}}
        },
    }
    assert _property_company_id(row) == "COcompany"


def test_resolve_company_for_credentials_accepts_matching_org():
    service = AutotagService()
    creds = _credentials()
    companies = [
        {
            "id": creds.company_id,
            "attributes": {"org_id": creds.ims_org},
        }
    ]
    assert service.resolve_company_for_credentials(companies, creds) == creds.company_id


def test_resolve_company_for_credentials_rejects_org_mismatch():
    service = AutotagService()
    creds = _credentials(company_id="COsaved")
    companies = [
        {
            "id": "COactual",
            "attributes": {"org_id": creds.ims_org},
        }
    ]
    with pytest.raises(HTTPException) as exc_info:
        service.resolve_company_for_credentials(companies, creds)
    assert exc_info.value.status_code == 400
    assert str(exc_info.value.detail) == REACTOR_COMPANY_ORG_MISMATCH_DETAIL


def test_resolve_company_for_credentials_maps_no_available_orgs():
    service = AutotagService()
    creds = _credentials()
    with pytest.raises(HTTPException) as exc_info:
        service.resolve_company_for_credentials([], creds)
    assert exc_info.value.status_code == 403
    assert str(exc_info.value.detail) == REACTOR_NO_AVAILABLE_ORGS_DETAIL
