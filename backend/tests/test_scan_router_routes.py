"""Route-level tests for ScanRouter + feature flag behaviour."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from core.audit.scan_router import ScanRouter
from core.audit.scan_types import assert_scan_type_routing_allowed
from models.analytics_presence_schemas import AnalyticsPresenceAuditRequest


def _request(**overrides):
    payload = {
        "project_id": 1,
        "url": "https://example.com",
    }
    payload.update(overrides)
    return AnalyticsPresenceAuditRequest(**payload)


def test_page_scan_disabled_when_feature_flag_off():
    request = _request(scan_type="page_scan", urls=["https://example.com"])
    with patch("env_defaults.env_cdp_scan_types_enabled", return_value=False):
        assert ScanRouter.should_route(request) is False
        with pytest.raises(ValueError, match="CDP_SCAN_TYPES_ENABLED"):
            assert_scan_type_routing_allowed("page_scan")


def test_tag_scan_routes_when_feature_flag_off():
    request = _request(scan_type="tag_scan")
    with patch("env_defaults.env_cdp_scan_types_enabled", return_value=False):
        assert ScanRouter.should_route(request) is True


def test_deep_scan_routes_when_feature_flag_on():
    request = _request(scan_type="deep_scan")
    with patch("env_defaults.env_cdp_scan_types_enabled", return_value=True):
        assert ScanRouter.should_route(request) is True
