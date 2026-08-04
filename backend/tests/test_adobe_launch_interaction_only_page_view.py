"""Interaction-only Launch heals must not create/repair/co-publish Global Page View."""

from core.heal.launch.core.deploy_plan import filter_rules_for_heal_selection
from core.heal.launch.deploy.rules import should_manage_global_page_view_for_rule_batch


def test_interaction_only_batch_skips_global_page_view_management():
    scroll_rules = [
        {
            "name": "01|Global|Scroll|Adobe Analytics|Scroll Depth",
            "trigger_type": "scroll",
            "metric_name": "Scroll Depth",
        }
    ]
    assert should_manage_global_page_view_for_rule_batch(scroll_rules) is False

    click_rules = [
        {
            "name": "01|Global|Click|Adobe Analytics|CTA",
            "trigger_type": "click",
            "metric_name": "CTA Click",
        }
    ]
    assert should_manage_global_page_view_for_rule_batch(click_rules) is False


def test_pageload_batch_and_empty_batch_manage_global_page_view():
    pageload_rules = [
        {
            "name": "01|Global|Page Load|Adobe Analytics|Page View",
            "trigger_type": "pageload",
            "metric_name": "Page View",
        }
    ]
    assert should_manage_global_page_view_for_rule_batch(pageload_rules) is True
    assert should_manage_global_page_view_for_rule_batch([]) is True
    assert should_manage_global_page_view_for_rule_batch(None) is True


def test_scroll_heal_filters_out_pageload_rules():
    filtered = filter_rules_for_heal_selection(
        [
            {"rule_name": "Scroll Depth", "trigger_type": "scroll"},
            {"rule_name": "Page Load", "trigger_type": "pageload"},
            {"rule_name": "CTA", "trigger_type": "click"},
        ],
        {
            "scenario_ids": ["cdp_launch_scroll"],
            "heal_rows": [
                {
                    "scenario_id": "cdp_launch_scroll",
                    "interaction_filter_key": "scroll",
                    "category": "Scroll",
                }
            ],
        },
    )
    assert [r["rule_name"] for r in filtered] == ["Scroll Depth"]
    assert should_manage_global_page_view_for_rule_batch(filtered) is False


def test_parallax_scroll_batch_does_not_manage_page_view():
    """Regression: parallax Auto Heal must not enable/co-publish Page View Rule Using API."""
    rules = [
        {
            "name": "01|Global|Scroll|Adobe Analytics|Parallax Scroll",
            "trigger_type": "scroll",
            "interaction_filter_key": "parallax_scroll",
        }
    ]
    assert should_manage_global_page_view_for_rule_batch(rules) is False
