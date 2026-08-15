"""Tests for Batch 1 planned subtype probes (input, selection, popup overlay)."""

import asyncio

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
    run_input_probe,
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


def test_input_probe_emits_info_for_absent_radio_in_scope():
    class _Locator:
        first = None

        async def count(self):
            return 0

    class _Page:
        def locator(self, _selector):
            return _Locator()

    runner = InteractionScopeRunner(interaction_scope=["radio_button_selection"])
    scenarios = asyncio.run(run_input_probe(_Page(), scope_runner=runner))
    assert len(scenarios) == 1
    row = scenarios[0]
    assert row["interaction_filter_key"] == "radio_button_selection"
    assert row["status"] == "INFO"
    assert row["scenario_id"] == "radio_button_selection_tracking"
    assert row.get("expected_event_name") == "web.webinteraction.fieldChange"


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
