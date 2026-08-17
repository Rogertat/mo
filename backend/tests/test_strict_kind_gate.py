"""Phase 2 strict kind gate — flag default OFF, 2880-shaped fixtures."""

from __future__ import annotations

from unittest.mock import patch

from core.audit.cdp_slice.page_load_reconcile import reconcile_page_load_scenarios
from core.audit.cdp_slice.strict_kind_gate import apply_strict_interaction_kind
from core.platform.ids import PLATFORM_GTM

XERAGO_PAGE_VIEW = (
    "https://www.google-analytics.com/g/collect?v=2&tid=G-2WFEMCDKNM"
    "&dl=https%3A%2F%2Fwww.xerago.ai%2F&en=page_view&tfd=2052"
)
XERAGO_CLICK = (
    "https://www.google-analytics.com/g/collect?v=2&tid=G-2WFEMCDKNM&en=click"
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


def test_flag_off_leaves_otp_page_view_pass():
    scenarios = _2880_scenarios()
    with patch(
        "core.audit.cdp_slice.strict_kind_gate.gate_enabled",
        return_value=False,
    ):
        out = apply_strict_interaction_kind(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "FAIL"
    assert out[1]["status"] == "PASS"
    assert not (out[1].get("element_metadata") or {}).get("strict_kind_gated")


def test_flag_on_otp_page_view_only_becomes_fail():
    scenarios = _2880_scenarios()
    with patch(
        "core.audit.cdp_slice.strict_kind_gate.gate_enabled",
        return_value=True,
    ):
        out = apply_strict_interaction_kind(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "FAIL"
    assert out[1]["status"] == "FAIL"
    assert out[1]["evidence"] == [XERAGO_PAGE_VIEW]
    assert out[1]["element_metadata"]["strict_kind_gated"] is True
    assert out[1]["element_metadata"]["strict_kind_reason"] == "page_view_only"
    assert "page view only" in str(out[1]["details"]).lower()


def test_flag_on_otp_click_evidence_stays_pass():
    scenarios = [
        {
            "interaction_filter_key": "otp_verification",
            "status": "PASS",
            "evidence": [XERAGO_CLICK],
            "element_metadata": {},
        }
    ]
    with patch(
        "core.audit.cdp_slice.strict_kind_gate.gate_enabled",
        return_value=True,
    ):
        out = apply_strict_interaction_kind(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "PASS"
    assert not (out[0].get("element_metadata") or {}).get("strict_kind_gated")


def test_flag_on_mixed_page_view_and_click_stays_pass():
    scenarios = [
        {
            "interaction_filter_key": "otp_verification",
            "status": "PASS",
            "evidence": [XERAGO_PAGE_VIEW, XERAGO_CLICK],
            "element_metadata": {},
        }
    ]
    with patch(
        "core.audit.cdp_slice.strict_kind_gate.gate_enabled",
        return_value=True,
    ):
        out = apply_strict_interaction_kind(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "PASS"


def test_flag_on_does_not_touch_page_load_pass():
    scenarios = [
        {
            "interaction_filter_key": "page_load",
            "status": "PASS",
            "evidence": [XERAGO_PAGE_VIEW],
            "element_metadata": {},
        }
    ]
    with patch(
        "core.audit.cdp_slice.strict_kind_gate.gate_enabled",
        return_value=True,
    ):
        out = apply_strict_interaction_kind(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "PASS"
    assert not (out[0].get("element_metadata") or {}).get("strict_kind_gated")


def test_flag_on_hover_fail_unchanged():
    scenarios = [
        {
            "interaction_filter_key": "hover",
            "status": "FAIL",
            "evidence": [XERAGO_PAGE_VIEW],
            "element_metadata": {},
        }
    ]
    with patch(
        "core.audit.cdp_slice.strict_kind_gate.gate_enabled",
        return_value=True,
    ):
        out = apply_strict_interaction_kind(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "FAIL"
    assert not (out[0].get("element_metadata") or {}).get("strict_kind_gated")


def test_flag_on_warn_unchanged():
    scenarios = [
        {
            "interaction_filter_key": "otp_verification",
            "status": "WARN",
            "evidence": [XERAGO_PAGE_VIEW],
            "element_metadata": {},
        }
    ]
    with patch(
        "core.audit.cdp_slice.strict_kind_gate.gate_enabled",
        return_value=True,
    ):
        out = apply_strict_interaction_kind(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "WARN"


def test_phase1_then_phase2_2880_shape():
    scenarios = _2880_scenarios()
    with patch(
        "core.audit.cdp_slice.page_load_reconcile.reconcile_enabled",
        return_value=True,
    ), patch(
        "core.audit.cdp_slice.strict_kind_gate.gate_enabled",
        return_value=True,
    ):
        out = reconcile_page_load_scenarios(
            scenarios, bucket=[], platform=PLATFORM_GTM
        )
        out = apply_strict_interaction_kind(
            out, bucket=[], platform=PLATFORM_GTM
        )
    assert out[0]["status"] == "PASS"
    assert out[0]["element_metadata"]["page_load_reconciled"] is True
    assert out[1]["status"] == "FAIL"
    assert out[1]["element_metadata"]["strict_kind_gated"] is True
