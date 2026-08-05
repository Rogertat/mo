"""Phase 6 — consent-blocked page_load yields WARN, not FAIL."""

from __future__ import annotations

from core.audit.cdp_slice.runner import (
    _build_scenario,
    _page_load_verdict_with_consent,
)


def test_blocked_consent_yields_warn_not_fail():
    status, details, blocked = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon=None,
        consent={
            "cmp_detected": True,
            "accepted": False,
            "vendor": "OneTrust",
        },
    )
    assert status == "WARN"
    assert blocked == "consent"
    assert "OneTrust" in details

    row = _build_scenario(
        platform_id="launch",
        page_url="https://example.com/",
        filter_key="page_load",
        title="Page View",
        category="Page Lifecycle",
        status=status,
        details=details,
        evidence=[],
        blocked_reason=blocked,
        consent_state={"cmp_detected": True, "accepted": False, "vendor": "OneTrust"},
    )
    assert row["status"] == "WARN"
    assert row["blocked_reason"] == "consent"
    assert row["gap_code"] == "consent_blocked"
    assert row["consent_state"]["vendor"] == "OneTrust"


def test_no_cmp_missing_beacon_still_fail():
    status, details, blocked = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon=None,
        consent={"cmp_detected": False, "accepted": False, "vendor": ""},
    )
    assert status == "FAIL"
    assert blocked is None
    assert "No Adobe Launch page view" in details

    status2, _, blocked2 = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon={"url": "https://example.com/b/ss/x", "body": "", "platform": "launch"},
        consent={"cmp_detected": True, "accepted": False, "vendor": "OneTrust"},
    )
    assert status2 == "PASS"
    assert blocked2 is None
