"""Tests for interaction_filter_key merge at scenario emit time."""

import pytest

from core.audit.interaction_filter_service import invalidate_audit_interaction_filters_cache
from core.audit.interaction_taxonomy import (
    apply_interaction_filter_key,
    apply_interaction_filter_keys,
)


@pytest.fixture(autouse=True)
def _cold_filter_cache():
    # Guard against filter-cache state leaked by earlier tests in a full-suite
    # run (the cache is a process-wide module global).
    invalidate_audit_interaction_filters_cache()
    yield


def test_apply_preserves_existing_key_when_resolver_returns_none():
    scenario = {
        "scenario_id": "cta_interaction_1",
        "interaction_filter_key": "cta",
        "element_metadata": {"placement_id": "header_nav"},
    }
    apply_interaction_filter_key(scenario, session=None)
    assert scenario["interaction_filter_key"] == "cta"


def test_apply_resolver_wins_when_no_existing_key():
    scenario = {
        "scenario_id": "scroll_depth_tracking",
        "element_metadata": {},
    }
    apply_interaction_filter_key(scenario, session=None)
    assert scenario["interaction_filter_key"] == "scroll"


def test_apply_resolver_wins_over_conflicting_existing_key():
    scenario = {
        "scenario_id": "image_click_tracking",
        # button_click is the post-retirement generic click key the resolver may override
        "interaction_filter_key": "button_click",
        "element_metadata": {},
    }
    apply_interaction_filter_key(scenario, session=None)
    assert scenario["interaction_filter_key"] == "image_click"


def test_apply_interaction_filter_keys_batch_preserves_probe_keys():
    scenarios = [
        {
            "scenario_id": "cta_interaction_2",
            "interaction_filter_key": "card_click",
            "element_metadata": {"placement_id": "body"},
        },
        {
            "scenario_id": "horizontal_scroll_tracking",
            "interaction_filter_key": "horizontal_scroll",
            "element_metadata": {},
        },
    ]
    apply_interaction_filter_keys(scenarios, session=None)
    assert scenarios[0]["interaction_filter_key"] == "card_click"
    assert scenarios[1]["interaction_filter_key"] == "horizontal_scroll"
