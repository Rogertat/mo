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
      return subtype === \"...\";
    """
    assert "var data = event && (event.detail || event);" in source
    match = re.search(r'return subtype === "([^"]+)";', source)
    assert match, f"missing subtype literal in:\n{source}"
    expected = match.group(1)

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
        from_root = root.get("category") or root.get("subtype")
    else:
        from_root = None
    subtype = str(from_root or data.get("category") or data.get("subtype") or "").lower()
    return subtype == expected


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
    # Filter-key map prefers the site category literal ("CTA click") over the
    # short blueprint stub ("cta") so Launch scope matches xerabank pushes.
    assert 'subtype === "cta click"' in source
    push = {
        "event": "clickInteraction",
        "clickInteraction": {"category": "CTA click", "subtype": "CTA click"},
    }
    assert _simulate_condition(source, push) is True


def test_card_click_condition_ignores_mismatched_button_click_payload():
    """card_click must gate on Card click even when expected_push says Button click."""
    contract = TrackingContract(
        interaction_filter_key="card_click",
        platform="adobe_launch",
        datalayer_event_name="clickInteraction",
        datalayer_root="click",
        event_trigger_type="click",
        expected_datalayer_push={
            "event": "clickInteraction",
            "click": {
                "label": "Close profile",
                "subtype": "Button click",
                "placement": "Body",
            },
        },
    )
    source = build_datalayer_push_condition_source(contract)
    assert 'subtype === "card click"' in source
    assert "button click" not in source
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


def test_dropdown_listen_condition_matches_site_dropdown_payload():
    """dropdown heal must gate on Dropdown — not Button click — or listen never fires.

    Live failure (2026-07-23 xerabank blog): site pushed
    ``dropdownInteraction`` with ``click.category=Dropdown`` /
    ``click.subtype=Dropdown menus``, but Auto Heal stamped
    ``return subtype === "button click"``, so proof stayed FAIL after deploy.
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
    assert 'subtype === "dropdown"' in source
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
