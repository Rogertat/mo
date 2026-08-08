"""Phase 2 integration — dropdown-toggle CTA stays a click scenario, not hover skip."""

from __future__ import annotations

import pytest

from core.audit.cdp_slice.runner import _canonical_filter_key_for_control
from core.audit.interaction_filter_defaults import clear_interaction_registry_cache
from core.audit.interaction_filter_service import sync_registry_audit_interaction_filters
from core.interaction.discovery.classifier import (
    classify_interaction,
    should_skip_hover_in_cta_prober,
)
from tests.support.detection_fixtures import load_element


@pytest.fixture(autouse=True)
def _sync_registry_interaction_filters():
    clear_interaction_registry_cache()
    sync_registry_audit_interaction_filters()


def test_click_detection_dropdown_toggle_cta_not_skipped():
    meta = load_element("cta_bootstrap_dropdown_toggle")
    key, conf, signals = classify_interaction(meta)
    assert key == "button_click"
    assert should_skip_hover_in_cta_prober(key, signals) is False

    # CDP runner must keep click spec key when heuristic would flip to hover.
    control = dict(meta)
    canonical = _canonical_filter_key_for_control("button_click", control)
    assert canonical == "button_click"
    assert conf <= 1.0


def test_runner_keeps_click_spec_against_weak_hover_heuristic():
    control = {
        "tag": "button",
        "class": "btn dropdown-toggle",
        "link_kind": "cta",
        "text": "Apply Now",
        "placement_id": "body",
    }
    assert _canonical_filter_key_for_control("button_click", control) == "button_click"
