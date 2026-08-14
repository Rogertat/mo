"""T09 — interaction_filter_key is write-time only; API equals DB."""

from __future__ import annotations

import inspect

from controllers.base_controller import get_analytics_presence_audit_scenarios
from core.audit.prescriptive_audit_fields import prepare_scenario_db_kwargs
from core.interaction.discovery.classifier import (
    classify_interaction,
    should_skip_hover_in_cta_prober,
)
from tests.support.detection_fixtures import load_element


def test_scenarios_api_does_not_soft_fill_filter_key():
    source = inspect.getsource(get_analytics_presence_audit_scenarios)
    assert "resolve_filter_key" not in source
    assert "soft-fill" in source or "Write-time only" in source


def test_misclass_fixture_cta_not_skipped_as_hover():
    meta = load_element("cta_bootstrap_dropdown_toggle")
    key, conf, signals = classify_interaction(meta)
    assert key == "button_click"
    assert key != "hover_dropdown"
    assert should_skip_hover_in_cta_prober(key, signals) is False
    assert float(conf or 0.0) >= 0.0


def test_write_kwargs_populate_key_for_filterable_scenario():
    kwargs = prepare_scenario_db_kwargs(
        {
            "scenario_id": "scroll_depth_tracking",
            "scenario_title": "Scroll Depth",
            "status": "PASS",
        }
    )
    assert kwargs["interaction_filter_key"] == "scroll"
