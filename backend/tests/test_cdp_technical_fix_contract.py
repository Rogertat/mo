"""CDP Dark Data / Mistracked rows must carry expected_contract for Technical Fix."""

from core.audit.cdp_slice.runner import _build_scenario
from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_LAUNCH


def test_dark_data_click_to_top_gets_expected_contract():
    row = _build_scenario(
        platform_id=PLATFORM_AEP_WEBSDK,
        page_url="https://example.com",
        filter_key="click_to_top",
        title="Click to top - Back to top",
        category="Click Interactions",
        status="FAIL",
        details="No AEP Edge beacon observed after interaction.",
        evidence=[],
        metadata={
            "control_label": "Back to top",
            "text": "Back to top",
            "section_heading": "Back to top",
            "tag": "button",
        },
    )
    contract = row.get("expected_contract") or {}
    assert isinstance(contract, dict)
    assert contract.get("interaction_filter_key") == "click_to_top"
    assert "linkClicks" in str(contract.get("datalayer_event_name") or "")
    assert "Back to top" in str(contract.get("expected_datalayer_push") or {})
    assert row.get("prescriptive_mode") is True


def test_mistracked_button_click_gets_expected_contract_for_launch():
    row = _build_scenario(
        platform_id=PLATFORM_LAUNCH,
        page_url="https://example.com",
        filter_key="button_click",
        title="Button click - Subscribe",
        category="Click Interactions",
        status="WARN",
        details="Duplicate click beacons observed.",
        evidence=[],
        metadata={"control_label": "Subscribe", "text": "Subscribe", "href": "/subscribe"},
    )
    contract = row.get("expected_contract") or {}
    assert contract.get("platform") == "adobe_launch"
    assert contract.get("interaction_filter_key") == "button_click"
    assert str(contract.get("datalayer_event_name") or "")


def test_fail_card_click_stamps_selector_and_gap_code():
    row = _build_scenario(
        platform_id=PLATFORM_LAUNCH,
        page_url="https://example.com",
        filter_key="card_click",
        title="Card click - Apply Now",
        category="Click Interactions",
        status="FAIL",
        details="No Launch beacon after clicking 'Apply Now'.",
        evidence=[],
        metadata={
            "control_label": "Apply Now",
            "text": "Apply Now",
            "tag": "a",
            "href": "/apply",
            "selector": "main .card-list a:nth-of-type(2)",
        },
    )
    meta = row.get("element_metadata") or {}
    assert meta.get("selector") == "main .card-list a:nth-of-type(2)"
    assert meta.get("selector_unique") is True
    assert meta.get("selector_source") == "cdp_stamp"
    assert row.get("gap_code") == "missing_datalayer"
    assert isinstance(row.get("expected_contract"), dict)


def test_fail_button_click_without_selector_gets_missing_tracking_gap():
    row = _build_scenario(
        platform_id=PLATFORM_LAUNCH,
        page_url="https://example.com",
        filter_key="button_click",
        title="Button click - Subscribe",
        category="Click Interactions",
        status="FAIL",
        details="No beacon.",
        evidence=[],
        metadata={"control_label": "Subscribe", "text": "Subscribe", "tag": "button"},
    )
    assert row.get("gap_code") == "missing_datalayer"
    assert "selector" not in (row.get("element_metadata") or {})


def test_page_load_and_scroll_get_technical_fix_contract():
    page = _build_scenario(
        platform_id=PLATFORM_AEP_WEBSDK,
        page_url="https://example.com",
        filter_key="page_load",
        title="Page View",
        category="Page Lifecycle",
        status="FAIL",
        details="No AEP page view beacon observed after load.",
        evidence=[],
    )
    scroll = _build_scenario(
        platform_id=PLATFORM_AEP_WEBSDK,
        page_url="https://example.com",
        filter_key="scroll",
        title="Scroll",
        category="Scroll Interactions",
        status="FAIL",
        details="No AEP Edge beacon observed after interaction.",
        evidence=[],
    )
    page_contract = page.get("expected_contract") or {}
    scroll_contract = scroll.get("expected_contract") or {}
    assert isinstance(page_contract, dict)
    assert page_contract.get("interaction_filter_key") == "page_load"
    assert str(page_contract.get("datalayer_event_name") or "")
    assert isinstance(scroll_contract, dict)
    assert scroll_contract.get("interaction_filter_key") == "scroll"
    assert str(scroll_contract.get("datalayer_event_name") or "")
    assert page.get("prescriptive_mode") is True
    assert scroll.get("prescriptive_mode") is True


def test_accurate_and_not_present_skip_technical_fix_contract():
    accurate = _build_scenario(
        platform_id=PLATFORM_AEP_WEBSDK,
        page_url="https://example.com",
        filter_key="click_to_top",
        title="Click to top - Back to top",
        category="Click Interactions",
        status="PASS",
        details="AEP interaction beacon observed.",
        evidence=[],
        metadata={"control_label": "Back to top"},
    )
    missing = _build_scenario(
        platform_id=PLATFORM_AEP_WEBSDK,
        page_url="https://example.com",
        filter_key="popup",
        title="Popup Tracking",
        category="Click Interactions",
        status="INFO",
        details="No popup control found on this page.",
        evidence=[],
    )
    assert "expected_contract" not in accurate
    assert "expected_contract" not in missing
