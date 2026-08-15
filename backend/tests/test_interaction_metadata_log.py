"""Canonical interaction metadata log formatting."""

from __future__ import annotations

from core.interaction.detection_logger import build_page_interaction_rollup_lines
from core.interaction.metadata_log import (
    format_metadata_log_lines,
    metadata_one_liner,
    normalize_interaction_metadata,
    stamp_canonical_element_metadata,
)


def test_stamp_canonical_element_metadata_fills_identity():
    meta = stamp_canonical_element_metadata(
        {"control_label": "Sign up", "selector": "#signup", "tag": "button"},
        filter_key="button_click",
        category="click",
        platform_id="aep_websdk",
        control_present=True,
        action="click",
    )
    assert meta["filter_key"] == "button_click"
    assert meta["category"] == "click"
    assert meta["platform_id"] == "aep_websdk"
    assert meta["platform"] == "aep_websdk"
    assert meta["control_present"] is True
    assert meta["action"] == "click"


def test_normalize_info_not_on_page_present_no():
    row = {
        "status": "INFO",
        "gap_code": "interaction_not_on_page",
        "interaction_filter_key": "hamburger_menu",
        "category": "click",
        "element_metadata": {
            "filter_key": "hamburger_menu",
            "platform_id": "launch",
            "control_present": False,
        },
    }
    n = normalize_interaction_metadata(row, platform="launch")
    assert n["key"] == "hamburger_menu"
    assert n["present"] == "no"
    assert n["platform"] == "launch"


def test_format_metadata_log_lines_consistent_shape():
    row = {
        "interaction_filter_key": "card_click",
        "status": "FAIL",
        "element_metadata": {
            "control_label": "Apply Now",
            "tag": "A",
            "selector": "a.apply",
            "href": "/apply",
            "platform_id": "gtm",
            "control_present": True,
            "category": "click",
        },
    }
    lines = format_metadata_log_lines(row, stamp="12:00:00", platform="gtm")
    text = "\n".join(lines)
    assert "--- METADATA ---" in text
    assert "key=card_click" in text
    assert "platform=gtm" in text
    assert 'label="Apply Now"' in text
    assert "selector=a.apply" in text
    assert "href=/apply" in text
    assert "present=yes" in text


def test_rollup_emits_metadata_for_discovered_and_scored():
    inventory = [
        {
            "interaction_filter_key": "button_click",
            "discovery_source": "cdp_catalog",
            "element_metadata": {
                "control_label": "Sign up",
                "selector": "#signup",
                "tag": "BUTTON",
                "platform_id": "aep_websdk",
                "control_present": True,
                "category": "click",
            },
        }
    ]
    scenarios = [
        {
            "scenario_id": "cdp_aep_websdk_button_click",
            "scenario_title": "Button Click",
            "status": "PASS",
            "interaction_filter_key": "button_click",
            "category": "click",
            "element_metadata": {
                "control_label": "Sign up",
                "selector": "#signup",
                "tag": "BUTTON",
                "platform_id": "aep_websdk",
                "control_present": True,
            },
            "evidence_window": {"matched": True, "observed_reason": "matched_platform_beacon"},
        },
        {
            "scenario_id": "cdp_aep_websdk_hamburger_menu",
            "scenario_title": "Hamburger",
            "status": "INFO",
            "interaction_filter_key": "hamburger_menu",
            "gap_code": "interaction_not_on_page",
            "element_metadata": {
                "filter_key": "hamburger_menu",
                "platform_id": "aep_websdk",
                "control_present": False,
            },
        },
    ]
    _, detail = build_page_interaction_rollup_lines(
        "https://example.com/",
        inventory=inventory,
        scenarios=scenarios,
        stamp="12:00:00",
        platform="aep_websdk",
    )
    text = "\n".join(detail)
    assert "platform=aep_websdk" in text
    assert text.count("--- METADATA ---") >= 3  # 1 discovered + 2 scored
    assert "key=button_click" in text
    assert "key=hamburger_menu" in text
    assert "present=no" in text
    assert "meta: key=button_click" in text


def test_metadata_one_liner_compact():
    line = metadata_one_liner(
        {
            "interaction_filter_key": "scroll",
            "element_metadata": {
                "tag": "BODY",
                "selector": "body",
                "control_present": True,
                "platform_id": "launch",
            },
        },
        platform="launch",
    )
    assert "key=scroll" in line
    assert "present=yes" in line
