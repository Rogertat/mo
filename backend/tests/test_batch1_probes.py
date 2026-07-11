"""Tests for Batch 1 planned subtype probes (input, selection, popup overlay)."""

from core.audit.diagnosis_capabilities import get_diagnosis_capabilities
from core.audit.interaction_filter_defaults import clear_interaction_registry_cache
from core.audit.interaction_filter_service import sync_registry_audit_interaction_filters
from core.audit.interaction_scope import (
    GATE_INPUT_PROBE,
    GATE_POPUP_OVERLAY_PROBE,
    GATE_SELECTION_PROBE,
    engine_gates_for_scope,
    scope_keys_include_gate,
)
from core.interaction.probes.input_probe import (
    INPUT_SUBTYPE_KEYS,
    input_subtype_keys_for_scope,
)
from core.interaction.probes.popup_overlay_probe import (
    POPUP_OVERLAY_SUBTYPE_KEYS,
    popup_overlay_subtype_keys_for_scope,
)
from core.interaction.probes.selection_probe import (
    SELECTION_SUBTYPE_KEYS,
    selection_subtype_keys_for_scope,
)
from core.audit.interaction_scope import InteractionScopeRunner

_BATCH1_NEW_KEYS = (
    *INPUT_SUBTYPE_KEYS,
    *SELECTION_SUBTYPE_KEYS,
    *POPUP_OVERLAY_SUBTYPE_KEYS,
)


def _sync_registry():
    clear_interaction_registry_cache()
    sync_registry_audit_interaction_filters()


def test_input_subtype_scope_filters():
    runner = InteractionScopeRunner(interaction_scope=["text_input", "cta"])
    assert input_subtype_keys_for_scope(runner) == {"text_input"}


def test_selection_subtype_scope_unrestricted():
    runner = InteractionScopeRunner(interaction_scope=None)
    assert selection_subtype_keys_for_scope(runner) == set(SELECTION_SUBTYPE_KEYS)


def test_popup_overlay_gate_resolution():
    _sync_registry()
    assert scope_keys_include_gate(["modal_interaction"], GATE_POPUP_OVERLAY_PROBE)
    gates = engine_gates_for_scope(["tabs", "filters"])
    assert GATE_SELECTION_PROBE in gates


def test_batch1_new_keys_diagnosis_supported():
    _sync_registry()
    caps = get_diagnosis_capabilities("launch")
    supported = set(caps.get("supported_interaction_keys") or [])
    for key in _BATCH1_NEW_KEYS:
        assert key in supported, key

    planned = [
        item
        for item in caps.get("filter_keys") or []
        if item.get("key") in _BATCH1_NEW_KEYS
    ]
    assert planned
    assert all(item.get("diagnosis_supported") for item in planned)
