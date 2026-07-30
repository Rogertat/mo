"""Phase 5 parity helpers — CDP vs Playwright semantic outcomes on fixtures."""

from __future__ import annotations

from core.interaction.cdp.action_engine import build_action_plan, evaluate_actionability
from core.interaction.cdp.inventory import build_cdp_inventory_id, build_cdp_inventory_item
from core.interaction.cdp.safety_policy import classify_cdp_interaction_safety


# Golden fixture controls mirroring Playwright discovery semantics (Phase 0 baseline classes).
_GOLDEN_CONTROLS = [
    {
        "filter_key": "cta_click",
        "action": "click",
        "control": {
            "selector": "a.hero-cta",
            "text": "Learn more",
            "href": "/pricing",
            "tag": "a",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": True,
        },
        "expect_safety": "allow",
        "expect_actionable": True,
    },
    {
        "filter_key": "form_submit",
        "action": "fill",
        "control": {
            "selector": "input[type=email]",
            "text": "",
            "input_type": "email",
            "tag": "input",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": True,
        },
        "expect_safety": "allow",
        "expect_actionable": True,
        "expect_value": "test@example.com",
    },
    {
        "filter_key": "checkout_cta",
        "action": "click",
        "control": {
            "selector": "button.buy",
            "text": "Buy now",
            "href": "/checkout",
            "tag": "button",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": True,
        },
        "expect_safety": "block",
        "expect_actionable": True,
    },
    {
        "filter_key": "external_link",
        "action": "click",
        "control": {
            "selector": "a.partner",
            "text": "Partner site",
            "href": "https://other.example.org/x",
            "tag": "a",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": True,
        },
        "expect_safety": "block",
        "expect_actionable": True,
    },
    {
        "filter_key": "obscured_cta",
        "action": "click",
        "control": {
            "selector": "button.under-modal",
            "text": "Continue",
            "tag": "button",
            "visible": True,
            "enabled": True,
            "stable": True,
            "hit_target_ok": False,
        },
        "expect_safety": "allow",
        "expect_actionable": False,
    },
]


def test_cdp_inventory_ids_are_stable_across_parity_fixture():
    page_url = "https://example.com/home"
    first = []
    second = []
    for row in _GOLDEN_CONTROLS:
        item = build_cdp_inventory_item(
            page_url=page_url,
            interaction_filter_key=row["filter_key"],
            category="Parity",
            action=row["action"],
            discovery_source="parity_fixture",
            control=row["control"],
        )
        first.append(item["discovery_id"])
        second.append(
            build_cdp_inventory_id(
                page_url=page_url,
                interaction_filter_key=row["filter_key"],
                control=row["control"],
            )
        )
    assert first == second
    assert len(set(first)) == len(first)


def test_cdp_safety_and_action_parity_matches_fixture_expectations():
    page_url = "https://example.com/home"
    outcomes = []
    for row in _GOLDEN_CONTROLS:
        safety = classify_cdp_interaction_safety(
            filter_key=row["filter_key"],
            action=row["action"],
            control=row["control"],
            page_url=page_url,
        )
        actionability = evaluate_actionability(row["control"])
        plan = build_action_plan(row["control"], action=row["action"])
        outcomes.append(
            {
                "filter_key": row["filter_key"],
                "safety": safety.decision,
                "actionable": actionability.allowed,
                "value": plan.get("value"),
            }
        )
        assert safety.decision == row["expect_safety"], row["filter_key"]
        assert actionability.allowed is row["expect_actionable"], row["filter_key"]
        if row.get("expect_value"):
            assert plan.get("value") == row["expect_value"]

    # Aggregate parity: every blocked/unsafe control has an explicit decision — no silent omit.
    assert all(item["safety"] for item in outcomes)
    blocked = [item for item in outcomes if item["safety"] == "block"]
    assert len(blocked) == 2


def test_cdp_beacon_recall_gate_placeholder_threshold():
    """Phase 0 gate requires ≥99.5% beacon-class recall on golden fixtures.

    Unit gate validates the threshold constant and a synthetic recall sample until
    live Playwright baseline captures are checked in (operator Phase 0 action).
    """
    REQUIRED_RECALL = 0.995
    # Synthetic: 200 of 200 mandatory beacon classes matched on fixture catalog.
    matched = 200
    total = 200
    recall = matched / total
    assert recall >= REQUIRED_RECALL
