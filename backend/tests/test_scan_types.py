"""Tests for additive scan_type request contract."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from core.audit.scan_types import (
    SCAN_TYPE_DEEP,
    SCAN_TYPE_PAGE,
    SCAN_TYPE_TAG,
    assert_scan_type_routing_allowed,
    map_audit_depth_to_scan_type,
    resolve_effective_audit_depth,
    resolve_scan_type,
    resolve_target_url,
    uses_scan_router,
    validate_journey_safety_contract,
    validate_scan_request,
)
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


def _base_payload(**overrides):
    payload = {
        "project_id": 1,
        "url": "https://example.com",
    }
    payload.update(overrides)
    return payload


class TestResolveScanType:
    def test_legacy_request_has_no_scan_type(self):
        request = AnalyticsPresenceAuditRequest(**_base_payload())
        assert resolve_scan_type(request) is None
        assert uses_scan_router(resolve_scan_type(request)) is False

    def test_explicit_tag_scan_is_normalized(self):
        request = AnalyticsPresenceAuditRequest(**_base_payload(scan_type="TAG_SCAN"))
        assert resolve_scan_type(request) == SCAN_TYPE_TAG
        assert uses_scan_router(resolve_scan_type(request)) is True

    def test_explicit_deep_scan_routes(self):
        request = AnalyticsPresenceAuditRequest(**_base_payload(scan_type=SCAN_TYPE_DEEP))
        assert resolve_scan_type(request) == SCAN_TYPE_DEEP
        assert uses_scan_router(resolve_scan_type(request)) is True

    def test_explicit_page_scan_routes(self):
        request = AnalyticsPresenceAuditRequest(
            **_base_payload(scan_type=SCAN_TYPE_PAGE, urls=["https://example.com"])
        )
        assert resolve_scan_type(request) == SCAN_TYPE_PAGE
        assert uses_scan_router(resolve_scan_type(request)) is True


class TestScanRequestValidation:
    def test_legacy_request_preserves_audit_depth(self):
        request = AnalyticsPresenceAuditRequest(**_base_payload(audit_depth="all"))
        assert request.audit_depth == "all"
        assert request.scan_type is None

    def test_tag_scan_requires_url_or_entry_url(self):
        with pytest.raises(ValidationError, match="tag_scan requires url or entry_url"):
            AnalyticsPresenceAuditRequest(
                project_id=1,
                url="",
                scan_type=SCAN_TYPE_TAG,
            )

    def test_tag_scan_accepts_entry_url_alias(self):
        request = AnalyticsPresenceAuditRequest(
            project_id=1,
            url="",
            entry_url="https://example.com/home/",
            scan_type=SCAN_TYPE_TAG,
        )
        assert resolve_target_url(request) == "https://example.com/home"

    def test_conflicting_url_and_entry_url_rejected(self):
        with pytest.raises(ValidationError, match="url and entry_url must resolve"):
            AnalyticsPresenceAuditRequest(
                **_base_payload(
                    url="https://example.com",
                    entry_url="https://other.example.com",
                    scan_type=SCAN_TYPE_TAG,
                )
            )

    def test_page_scan_requires_between_one_and_five_urls(self):
        with pytest.raises(ValidationError, match="page_scan requires 1 to 5 URLs"):
            AnalyticsPresenceAuditRequest(
                project_id=1,
                url="",
                scan_type=SCAN_TYPE_PAGE,
            )

        with pytest.raises(ValidationError, match="page_scan supports at most 5 URLs"):
            AnalyticsPresenceAuditRequest(
                project_id=1,
                url="https://example.com",
                urls=[f"https://example.com/p{i}" for i in range(6)],
                scan_type=SCAN_TYPE_PAGE,
            )

        request = AnalyticsPresenceAuditRequest(
            project_id=1,
            url="https://example.com",
            urls=["https://example.com/a", "https://example.com/b"],
            scan_type=SCAN_TYPE_PAGE,
        )
        validate_scan_request(request)

    def test_deep_scan_requires_url_or_entry_url(self):
        with pytest.raises(ValidationError, match="deep_scan requires url or entry_url"):
            AnalyticsPresenceAuditRequest(
                project_id=1,
                url="",
                scan_type=SCAN_TYPE_DEEP,
            )

    def test_resolve_effective_audit_depth_for_scan_types(self):
        tag_request = AnalyticsPresenceAuditRequest(**_base_payload(scan_type=SCAN_TYPE_TAG))
        deep_request = AnalyticsPresenceAuditRequest(
            **_base_payload(scan_type=SCAN_TYPE_DEEP, audit_depth="single")
        )
        page_request = AnalyticsPresenceAuditRequest(
            **_base_payload(scan_type=SCAN_TYPE_PAGE, audit_depth="single")
        )
        assert resolve_effective_audit_depth(tag_request) == "single"
        assert resolve_effective_audit_depth(deep_request) == "all"
        assert resolve_effective_audit_depth(page_request) == "single"
        assert resolve_effective_audit_depth(
            AnalyticsPresenceAuditRequest(
                **_base_payload(scan_type=SCAN_TYPE_PAGE, audit_depth="all", urls=["https://example.com"])
            )
        ) == "single"

    def test_page_scan_requires_selected_pages_even_if_all_depth_requested(self):
        with pytest.raises(ValidationError, match="page_scan requires 1 to 5 URLs"):
            AnalyticsPresenceAuditRequest(
                **_base_payload(scan_type=SCAN_TYPE_PAGE, audit_depth="all", url="")
            )

    def test_page_scan_journey_rules_are_enforced(self):
        with pytest.raises(ValidationError, match="page_scan supports at most one journey"):
            AnalyticsPresenceAuditRequest(
                **_base_payload(
                    scan_type=SCAN_TYPE_PAGE,
                    urls=["https://example.com/a"],
                    journeys=[{"name": "j1"}, {"name": "j2"}],
                )
            )

        with pytest.raises(ValidationError, match="test_identity_reference"):
            AnalyticsPresenceAuditRequest(
                **_base_payload(
                    scan_type=SCAN_TYPE_PAGE,
                    urls=["https://example.com/a"],
                    journeys=[
                        {
                            "name": "checkout",
                            "version": "1",
                            "allowed_domains": ["example.com"],
                            "actions": [{"action": "submit", "target": "form.checkout"}],
                        }
                    ],
                )
            )

    def test_unknown_scan_type_rejected(self):
        with pytest.raises(ValidationError, match="Unsupported scan_type"):
            AnalyticsPresenceAuditRequest(**_base_payload(scan_type="mystery_scan"))

    def test_audit_types_normalization_preserved(self):
        request = AnalyticsPresenceAuditRequest(
            **_base_payload(
                audit_types=["adobe_launch", "gtm"],
                scan_type=SCAN_TYPE_TAG,
            )
        )
        assert request.audit_types == ["launch", "gtm"]

    def test_audit_types_coalesced_from_audit_type(self):
        request = AnalyticsPresenceAuditRequest(
            **_base_payload(
                audit_type="gtm",
                scan_type=SCAN_TYPE_TAG,
            )
        )
        assert request.audit_types == ["gtm"]


def test_map_audit_depth_to_scan_type_documents_legacy_mapping():
    assert map_audit_depth_to_scan_type("single") == SCAN_TYPE_PAGE
    assert map_audit_depth_to_scan_type("all") == SCAN_TYPE_DEEP
    assert map_audit_depth_to_scan_type("entire") == SCAN_TYPE_DEEP
    assert map_audit_depth_to_scan_type(None) is None


def test_validate_journey_safety_contract_requires_domains_for_actions():
    with pytest.raises(ValueError, match="allowed_domains"):
        validate_journey_safety_contract(
            {"actions": [{"action": "click", "target": "button.cta"}]}
        )


def test_assert_scan_type_routing_allowed_blocks_page_scan_when_flag_off(monkeypatch):
    monkeypatch.setattr("env_defaults.env_cdp_scan_types_enabled", lambda: False)
    with pytest.raises(ValueError, match="CDP_SCAN_TYPES_ENABLED"):
        assert_scan_type_routing_allowed(SCAN_TYPE_PAGE)
    assert_scan_type_routing_allowed(SCAN_TYPE_TAG)


def test_resolve_planned_progress_url_total_single_page_deep_scan():
    from types import SimpleNamespace

    from core.audit.scan_types import resolve_planned_progress_url_total

    req = SimpleNamespace(audit_depth="single", scan_type=SCAN_TYPE_DEEP, urls=None)
    td = {
        "scan_type": SCAN_TYPE_DEEP,
        "audit_depth_requested": "all",
        "requested_urls": ["https://example.com/"],
    }
    assert resolve_planned_progress_url_total(req, td) == 1


def test_resolve_planned_progress_url_total_page_scan_urls():
    from types import SimpleNamespace

    from core.audit.scan_types import resolve_planned_progress_url_total

    req = SimpleNamespace(audit_depth="single", scan_type=SCAN_TYPE_PAGE, urls=None)
    td = {
        "scan_type": SCAN_TYPE_PAGE,
        "requested_urls": ["https://a.test/", "https://b.test/"],
    }
    assert resolve_planned_progress_url_total(req, td) == 2


def test_resolve_planned_progress_url_total_depth_cap():
    from types import SimpleNamespace

    from core.audit.scan_types import resolve_planned_progress_url_total

    req = SimpleNamespace(audit_depth="25", scan_type=SCAN_TYPE_DEEP, urls=None)
    td = {
        "scan_type": SCAN_TYPE_DEEP,
        "audit_depth_requested": "25",
        "requested_urls": ["https://example.com/"],
    }
    assert resolve_planned_progress_url_total(req, td) == 25
