"""Phase 1 page-load reconcile — flag default OFF, 2880-shaped fixtures."""

from __future__ import annotations

from unittest.mock import patch

from core.audit.cdp_slice.page_load_reconcile import reconcile_page_load_scenarios
from core.platform.ids import PLATFORM_GTM

XERAGO_PAGE_VIEW = (
    "https://www.google-analytics.com/g/collect?v=2&tid=G-2WFEMCDKNM"
    "&dl=https%3A%2F%2Fwww.xerago.ai%2F&en=page_view&tfd=2052"
)


def _2880_scenarios():
    return [
        {
            "interaction_filter_key": "page_load",
            "scenario_title": "Page load",
            "status": "FAIL",
            "details": None,
            "evidence": [],
            "element_metadata": {},
        },
        {
            "interaction_filter_key": "otp_verification",
            "scenario_title": "OTP verification",
            "status": "PASS",
            "details": None,
            "evidence": [XERAGO_PAGE_VIEW],
            "element_metadata": {},
        },
    ]


def test_flag_off_leaves_2880_shape_unchanged():
    scenarios = _2880_scenarios()
    with patch(
        "core.audit.cdp_slice.page_load_reconcile.reconcile_enabled",
        return_value=False,
    ):
        out = reconcile_page_load_scenarios(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "FAIL"
    assert out[0]["evidence"] == []
    assert out[1]["status"] == "PASS"
    assert not (out[0].get("element_metadata") or {}).get("page_load_reconciled")


def test_flag_on_restamps_page_load_from_sibling_page_view():
    scenarios = _2880_scenarios()
    with patch(
        "core.audit.cdp_slice.page_load_reconcile.reconcile_enabled",
        return_value=True,
    ):
        out = reconcile_page_load_scenarios(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "PASS"
    assert any("en=page_view" in str(item) or XERAGO_PAGE_VIEW[:40] in str(item) for item in out[0]["evidence"])
    assert out[0]["element_metadata"]["page_load_reconciled"] is True
    assert out[0]["element_metadata"]["page_load_reconcile_source"] == "sibling_evidence"
    assert out[1]["status"] == "PASS"
    assert out[1]["interaction_filter_key"] == "otp_verification"


def test_flag_on_empty_bucket_and_no_sibling_page_view_stays_fail():
    scenarios = [
        {
            "interaction_filter_key": "page_load",
            "status": "FAIL",
            "evidence": [],
            "element_metadata": {},
        }
    ]
    with patch(
        "core.audit.cdp_slice.page_load_reconcile.reconcile_enabled",
        return_value=True,
    ):
        out = reconcile_page_load_scenarios(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "FAIL"


def test_flag_on_already_pass_unchanged():
    scenarios = [
        {
            "interaction_filter_key": "page_load",
            "status": "PASS",
            "evidence": [XERAGO_PAGE_VIEW],
            "element_metadata": {},
        }
    ]
    with patch(
        "core.audit.cdp_slice.page_load_reconcile.reconcile_enabled",
        return_value=True,
    ):
        out = reconcile_page_load_scenarios(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "PASS"
    assert not (out[0].get("element_metadata") or {}).get("page_load_reconciled")


def test_consent_warn_without_page_view_stays_warn():
    scenarios = [
        {
            "interaction_filter_key": "page_load",
            "status": "WARN",
            "blocked_reason": "consent",
            "evidence": [],
            "element_metadata": {},
        }
    ]
    with patch(
        "core.audit.cdp_slice.page_load_reconcile.reconcile_enabled",
        return_value=True,
    ):
        out = reconcile_page_load_scenarios(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "WARN"
    assert out[0]["blocked_reason"] == "consent"


def test_delayed_miss_with_bucket_page_view_becomes_pass():
    scenarios = [
        {
            "interaction_filter_key": "page_load",
            "status": "FAIL",
            "blocked_reason": "delayed_miss",
            "gap_code": "delayed_miss",
            "evidence": [],
            "element_metadata": {},
        }
    ]
    bucket = [{"url": XERAGO_PAGE_VIEW, "body": "", "platform": PLATFORM_GTM}]
    with patch(
        "core.audit.cdp_slice.page_load_reconcile.reconcile_enabled",
        return_value=True,
    ):
        out = reconcile_page_load_scenarios(
            scenarios, bucket=bucket, platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "PASS"
    assert "blocked_reason" not in out[0]
    assert out[0]["element_metadata"]["page_load_reconcile_source"] == "bucket"


def test_click_only_bucket_does_not_upgrade_page_load():
    scenarios = [
        {
            "interaction_filter_key": "page_load",
            "status": "FAIL",
            "evidence": [],
            "element_metadata": {},
        }
    ]
    click = (
        "https://www.google-analytics.com/g/collect?v=2&tid=G-2WFEMCDKNM&en=click"
    )
    with patch(
        "core.audit.cdp_slice.page_load_reconcile.reconcile_enabled",
        return_value=True,
    ):
        out = reconcile_page_load_scenarios(
            scenarios,
            bucket=[{"url": click, "body": "", "platform": PLATFORM_GTM}],
            platform=PLATFORM_GTM,
        )
    assert out[0]["status"] == "FAIL"
