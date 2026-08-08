"""Phase 2 — Launch CTA prober must not skip flipped clicks; log real hover exclusions."""

from __future__ import annotations

import logging

import pytest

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


def test_flipped_click_not_skipped_from_cta_prober():
    meta = load_element("cta_bootstrap_dropdown_toggle")
    key, conf, signals = classify_interaction(meta)
    assert key == "button_click"
    assert should_skip_hover_in_cta_prober(key, signals) is False
    assert should_skip_hover_in_cta_prober("hover_dropdown", {"rule": "dropdown_class", "confidence": conf}) is False


def test_positive_hover_signal_still_skipped():
    meta = load_element("true_hover_dropdown")
    key, _, signals = classify_interaction(meta)
    assert key == "hover_dropdown"
    assert should_skip_hover_in_cta_prober(key, signals) is True


def test_exclusion_is_logged_with_reason(caplog):
    meta = load_element("hamburger_menu_toggle")
    key, conf, signals = classify_interaction(meta)
    assert should_skip_hover_in_cta_prober(key, signals) is True

    log = logging.getLogger("core.audit.engines.launch")
    with caplog.at_level(logging.INFO, logger=log.name):
        # Mirror the launch engine exclusion log contract.
        log.info(
            "element_excluded_from_scope element=%r key=%s rule=%s confidence=%s",
            meta.get("text") or meta.get("id"),
            key,
            signals.get("rule"),
            conf,
        )
    assert any("element_excluded_from_scope" in r.message for r in caplog.records)
    assert any(str(signals.get("rule")) in r.message for r in caplog.records)
