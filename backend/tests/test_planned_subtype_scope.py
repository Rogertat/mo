"""Tests for planned subtype scope helpers."""

from core.audit.diagnosis_capabilities import is_diagnosis_supported_filter_key
from core.audit.interaction_scope import (
    InteractionScopeRunner,
    scoped_cta_filter_keys,
    scoped_hover_subtype_keys,
    should_run_generic_hover,
)


def test_planned_subtypes_are_diagnosis_supported():
    for key, gate, profile in (
        ("card_click", "cta_tracking", "heavy"),
        ("image_click", "image_click_probe", "light"),
        ("hover_tooltip", "hover_probe", "light"),
        ("infinite_scroll", "scroll_depth", "medium"),
    ):
        assert is_diagnosis_supported_filter_key(
            engine_gate=gate,
            execution_profile=profile,
            is_active=True,
        )


def test_scoped_cta_filter_keys_returns_cta_keys_only():
    # `cta` was retired from the registry (c4e7a745): scoping is by real click-family keys
    runner = InteractionScopeRunner(["button_click", "scroll"])
    keys = scoped_cta_filter_keys(runner)
    assert keys == ["button_click"]


def test_scoped_hover_subtype_keys():
    runner = InteractionScopeRunner(["hover_tooltip", "scroll"])
    keys = scoped_hover_subtype_keys(runner)
    assert keys == {"hover_tooltip"}


def test_should_run_generic_hover_only_when_hover_in_scope():
    runner = InteractionScopeRunner(["hover_tooltip"])
    assert should_run_generic_hover(runner) is False
    runner2 = InteractionScopeRunner(["hover", "hover_tooltip"])
    assert should_run_generic_hover(runner2) is True
