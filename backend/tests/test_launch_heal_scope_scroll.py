"""Regression: heal scope conditions and CMS push snippets for nested roots.

The July 2026 scroll heal deploy listened for ``scrollInteraction`` but stamped a
click-only condition (``data.clickInteraction || data.internalCampaign``) that
never read ``scroll.subtype``, so Send Beacon never ran. The CMS push snippet
also double-nested ``expected_push`` under the root.
"""

from __future__ import annotations

import json
import re

import pytest

from core.contract.generator import TrackingContract
from core.heal.launch.core.gap_resolver import (
    GapCode,
    Platform,
    ResolveContext,
    build_datalayer_push_statement,
    resolve_heal_actions,
)
from core.heal.launch.core.launch_rule_scope import (
    build_datalayer_push_condition_source,
    stamp_heal_rule_scope_on_metric,
)


def _scroll_contract(**kwargs) -> TrackingContract:
    base = {
        "interaction_filter_key": "scroll_reveal_animation",
        "platform": "adobe_launch",
        "datalayer_event_name": "scrollInteraction",
        "datalayer_root": "scroll",
        "event_trigger_type": "Scroll",
        "beacon_type": "link",
        "expected_datalayer_push": {
            "event": "scrollInteraction",
            "scroll": {
                "label": "section",
                "subtype": "Scroll reveal animation",
                "component": "product-card animate-on-scroll scroll-reveal visible",
                "regionPath": "/index.html",
            },
        },
        "required_field_paths": [
            "scroll.component",
            "scroll.label",
            "scroll.regionPath",
            "scroll.subtype",
        ],
        "dimension_mappings": [
            {"name": "Subtype", "data_layer_path": "scroll.subtype"},
        ],
        "issue_types": ["Scroll depth"],
    }
    base.update(kwargs)
    return TrackingContract(**base)


def _click_contract(**kwargs) -> TrackingContract:
    base = {
        "interaction_filter_key": "cta",
        "platform": "adobe_launch",
        "datalayer_event_name": "clickInteraction",
        "datalayer_root": "clickInteraction",
        "event_trigger_type": "click",
        "beacon_type": "link",
        "expected_datalayer_push": {
            "event": "clickInteraction",
            "clickInteraction": {"category": "cta", "subtype": "cta"},
        },
    }
    base.update(kwargs)
    return TrackingContract(**base)


def _simulate_condition(source: str, event_payload: dict) -> bool:
    """
    Evaluate the generated heal-condition JS against a push payload in Python.

    Mirrors the deployed custom-code shape:
      var data = event.detail || event;
      var root = data[<root>] || data.clickInteraction || data.internalCampaign || data;
      return allowed.indexOf(category) >= 0 || allowed.indexOf(subtype) >= 0;
    """
    assert "var data = event && (event.detail || event);" in source
    allowed_match = re.search(r"var allowed = (\[[^\]]*\]);", source)
    assert allowed_match, f"missing allowed literals in:\n{source}"
    allowed = [str(v).lower() for v in json.loads(allowed_match.group(1))]

    data = event_payload
    # Prefer explicit data["root"] access from the generated source.
    root_key_match = re.search(r'data\[("(?:\\.|[^"\\])*")\]', source)
    nested = None
    if root_key_match:
        nested = data.get(json.loads(root_key_match.group(1)))
    if nested is None:
        nested = data.get("clickInteraction") or data.get("internalCampaign")
    root = nested if nested is not None else data
    if isinstance(root, dict):
        category = str(root.get("category") or data.get("category") or "").lower()
        subtype = str(root.get("subtype") or data.get("subtype") or "").lower()
    else:
        category = str(data.get("category") or "").lower()
        subtype = str(data.get("subtype") or "").lower()
    return category in allowed or subtype in allowed


def test_scroll_condition_prefers_contract_datalayer_root():
    source = build_datalayer_push_condition_source(_scroll_contract())
    assert 'data["scroll"]' in source
    assert "scroll reveal animation" in source
    # Contract root must be evaluated before click/campaign fallbacks.
    scroll_pos = source.index('data["scroll"]')
    click_pos = source.index("data.clickInteraction")
    assert scroll_pos < click_pos


def test_scroll_condition_passes_for_nested_scroll_push():
    source = build_datalayer_push_condition_source(_scroll_contract())
    push = {
        "event": "scrollInteraction",
        "scroll": {
            "label": "section",
            "subtype": "Scroll reveal animation",
            "component": "product-card",
            "regionPath": "/index.html",
        },
    }
    assert _simulate_condition(source, push) is True


def test_scroll_condition_rejects_wrong_subtype():
    source = build_datalayer_push_condition_source(_scroll_contract())
    push = {
        "event": "scrollInteraction",
        "scroll": {"subtype": "Parallax Scroll"},
    }
    assert _simulate_condition(source, push) is False


def test_click_condition_still_passes_for_nested_click_push():
    source = build_datalayer_push_condition_source(_click_contract())
    assert 'data["clickInteraction"]' in source
    # Site expected_push wins over the filter-key map ("CTA click").
    assert '"cta"' in source
    assert "cta click" not in source
    push = {
        "event": "clickInteraction",
        "clickInteraction": {"category": "cta", "subtype": "cta"},
    }
    assert _simulate_condition(source, push) is True


def test_card_click_condition_uses_site_expected_push():
    """Listen scope prefers crawled category/subtype for every interaction."""
    contract = TrackingContract(
        interaction_filter_key="card_click",
        platform="adobe_launch",
        datalayer_event_name="clickInteraction",
        datalayer_root="click",
        event_trigger_type="click",
        expected_datalayer_push={
            "event": "clickInteraction",
            "click": {
                "label": "Arun Mehta",
                "subtype": "Card click",
                "placement": "Body",
            },
        },
    )
    source = build_datalayer_push_condition_source(contract)
    assert "card click" in source
    assert (
        _simulate_condition(
            source,
            {
                "event": "clickInteraction",
                "click": {"subtype": "Card click", "label": "Arun Mehta"},
            },
        )
        is True
    )
    assert (
        _simulate_condition(
            source,
            {
                "event": "clickInteraction",
                "click": {"subtype": "Button click", "label": "Close profile"},
            },
        )
        is False
    )


def test_card_click_falls_back_to_map_when_expected_push_has_no_category():
    """Map is only used when the crawled push has neither category nor subtype."""
    contract = TrackingContract(
        interaction_filter_key="card_click",
        platform="adobe_launch",
        datalayer_event_name="clickInteraction",
        datalayer_root="click",
        event_trigger_type="click",
        expected_datalayer_push={
            "event": "clickInteraction",
            "click": {"label": "Arun Mehta", "placement": "Body"},
        },
    )
    source = build_datalayer_push_condition_source(contract)
    assert "card click" in source
    assert (
        _simulate_condition(
            source,
            {
                "event": "clickInteraction",
                "click": {"subtype": "Card click", "label": "Arun Mehta"},
            },
        )
        is True
    )


def test_dropdown_listen_condition_matches_site_dropdown_payload():
    """dropdown heal must use live site category/subtype — not the hardcoded map alone.

    Live failure (2026-07-23 xerabank blog): site pushed
    ``dropdownInteraction`` with ``click.category=Dropdown`` /
    ``click.subtype=Dropdown menus``, but Auto Heal stamped a map literal that
    did not match, so proof stayed FAIL after deploy.
    """
    contract = TrackingContract(
        interaction_filter_key="dropdown",
        platform="adobe_launch",
        datalayer_event_name="dropdownInteraction",
        datalayer_root="click",
        event_trigger_type="click",
        expected_datalayer_push={
            "event": "dropdownInteraction",
            "click": {
                "subtype": "Dropdown menus",
                "action": "open",
                "label": "Help & Support",
                "category": "Dropdown",
                "placement": "Header",
            },
        },
    )
    source = build_datalayer_push_condition_source(contract)
    assert "dropdown" in source
    assert "dropdown menus" in source
    assert "button click" not in source
    assert (
        _simulate_condition(
            source,
            {
                "event": "dropdownInteraction",
                "click": {
                    "subtype": "Dropdown menus",
                    "action": "open",
                    "label": "Help & Support",
                    "category": "Dropdown",
                    "placement": "Header",
                    "regionPath": "/blog.html",
                },
            },
        )
        is True
    )
    # Category-only live push still matches when site category was crawled.
    assert (
        _simulate_condition(
            source,
            {
                "event": "dropdownInteraction",
                "click": {"category": "Dropdown", "label": "Help & Support"},
            },
        )
        is True
    )
    assert (
        _simulate_condition(
            source,
            {
                "event": "dropdownInteraction",
                "click": {"category": "Button click", "label": "Apply now"},
            },
        )
        is False
    )


@pytest.mark.parametrize(
    "filter_key,expected_push,live_push,should_pass",
    [
        (
            "button_click",
            {"click": {"category": "Button click", "label": "Apply"}},
            {"click": {"category": "Button click", "label": "Apply"}},
            True,
        ),
        (
            "text_link",
            {"click": {"subtype": "Text link click", "label": "Learn more"}},
            {"click": {"subtype": "Text link click", "label": "Learn more"}},
            True,
        ),
        (
            "click_phone",
            {"click": {"category": "Phone Click", "label": "+91"}},
            {"click": {"category": "Phone Click", "label": "+91"}},
            True,
        ),
        (
            "location",
            {"click": {"category": "Branch Finder", "subtype": "Location"}},
            {"click": {"category": "Branch Finder", "label": "Chennai"}},
            True,
        ),
        (
            "popup",
            {"click": {"subtype": "Modal interaction", "label": "Close"}},
            {"click": {"subtype": "Modal interaction", "label": "Close"}},
            True,
        ),
        (
            "popup",
            {"click": {"subtype": "Modal interaction", "label": "Close"}},
            {"click": {"subtype": "CTA click", "label": "Close"}},
            False,
        ),
    ],
)
def test_listen_condition_prefers_site_literals_for_all_click_keys(
    filter_key, expected_push, live_push, should_pass
):
    """Every mapped click key gates on crawled site values, not the hardcoded map."""
    contract = TrackingContract(
        interaction_filter_key=filter_key,
        platform="adobe_launch",
        datalayer_event_name="clickInteraction",
        datalayer_root="click",
        event_trigger_type="click",
        expected_datalayer_push={"event": "clickInteraction", **expected_push},
    )
    source = build_datalayer_push_condition_source(contract)
    # Site literals must appear; map-only CTA click must not override Modal.
    for payload in expected_push.values():
        if isinstance(payload, dict):
            for field in ("category", "subtype"):
                value = str(payload.get(field) or "").strip()
                if value:
                    assert value.lower() in source
    assert (
        _simulate_condition(
            source,
            {"event": "clickInteraction", **live_push},
        )
        is should_pass
    )


def test_stamp_metric_embeds_scroll_root_in_heal_condition():
    metric = stamp_heal_rule_scope_on_metric(
        {"metric_name": "Scroll Depth"},
        _scroll_contract(),
        {},
    )
    condition = metric["metadata"]["heal_condition_source"]
    assert 'data["scroll"]' in condition
    assert "scroll reveal animation" in condition


def test_push_statement_does_not_double_nest_expected_push():
    push = {
        "event": "scrollInteraction",
        "scroll": {
            "label": "section",
            "subtype": "Scroll reveal animation",
            "component": "product-card",
            "regionPath": "/index.html",
        },
    }
    statement = build_datalayer_push_statement(
        push_event="scrollInteraction",
        datalayer_root="scroll",
        expected_push=push,
    )
    # Extract the object passed to push(...)
    match = re.search(
        r"window\.(?:adobeDataLayer|dataLayer)\.push\((\{.*\})\);",
        statement,
        re.DOTALL,
    )
    assert match, statement
    obj = json.loads(match.group(1))
    assert obj["event"] == "scrollInteraction"
    assert obj["scroll"]["subtype"] == "Scroll reveal animation"
    # Regression: must NOT be scroll.scroll.*
    assert "scroll" not in obj["scroll"] or not isinstance(obj["scroll"].get("scroll"), dict)


def test_push_statement_nests_flat_fields_under_root():
    statement = build_datalayer_push_statement(
        push_event="internalcampaignClick",
        datalayer_root="internalCampaign",
        expected_push={"ctatext": "Contact Us", "category": "Internal Campaign"},
    )
    match = re.search(
        r"window\.(?:adobeDataLayer|dataLayer)\.push\((\{.*\})\);",
        statement,
        re.DOTALL,
    )
    assert match, statement
    obj = json.loads(match.group(1))
    assert obj == {
        "event": "internalcampaignClick",
        "internalCampaign": {
            "ctatext": "Contact Us",
            "category": "Internal Campaign",
        },
    }


def test_resolve_actions_scroll_snippet_is_not_double_nested():
    ctx = ResolveContext(
        interaction_filter_key="scroll_reveal_animation",
        gap_code=GapCode.MISSING_TRACKING,
        expected_contract=_scroll_contract(),
        platform=Platform.LAUNCH,
        element_context={
            "tag_name": "div",
            "text": None,
            "href": None,
            "placement_id": None,
        },
    )
    actions = resolve_heal_actions(ctx)
    snippet = next(a for a in actions if a.action_type == "datalayer_snippet")
    statement = snippet.payload["push_statement"]
    match = re.search(
        r"window\.(?:adobeDataLayer|dataLayer)\.push\((\{.*\})\);",
        statement,
        re.DOTALL,
    )
    assert match, statement
    obj = json.loads(match.group(1))
    assert obj["scroll"]["subtype"] == "Scroll reveal animation"
    assert not isinstance(obj["scroll"].get("scroll"), dict)


@pytest.mark.parametrize(
    "root,payload,expected_pass",
    [
        (
            "scroll",
            {"scroll": {"subtype": "Scroll reveal animation"}},
            True,
        ),
        (
            "form",
            {"form": {"subtype": "form submit"}},
            True,
        ),
        (
            "video",
            {"video": {"category": "video play"}},
            True,
        ),
    ],
)
def test_condition_supports_arbitrary_nested_roots(root, payload, expected_pass):
    subtype_or_category = payload[root].get("subtype") or payload[root].get("category")
    contract = TrackingContract(
        interaction_filter_key=f"{root}_key",
        platform="adobe_launch",
        datalayer_event_name=f"{root}Interaction",
        datalayer_root=root,
        event_trigger_type=root,
        expected_datalayer_push={"event": f"{root}Interaction", root: payload[root]},
    )
    source = build_datalayer_push_condition_source(contract)
    assert f'data["{root}"]' in source
    # Rewrite expected literal to match this parametrized subtype for simulation.
    # build uses lowercased category from contract.
    assert subtype_or_category.lower() in source
    assert _simulate_condition(source, {"event": f"{root}Interaction", **payload}) is expected_pass
