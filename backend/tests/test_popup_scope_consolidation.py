"""Pop up interaction consolidates modal + alert popup scope keys."""

from core.audit.interaction_scope import (
    GATE_CTA_TRACKING,
    GATE_POPUP_OVERLAY_PROBE,
    InteractionScopeRunner,
    engine_gates_for_scope,
    filter_out_of_scope_interaction_scenarios,
)
from core.interaction.legacy_click_filter_keys import normalize_legacy_click_filter_key
from core.interaction.probes.popup_overlay_probe import popup_overlay_subtype_keys_for_scope


def test_legacy_popup_aliases_normalize_to_popup():
    assert normalize_legacy_click_filter_key("modal_interaction") == "popup"
    assert normalize_legacy_click_filter_key("alert_popup") == "popup"


def test_popup_scope_runs_modal_and_alert_overlay_subtypes():
    runner = InteractionScopeRunner(interaction_scope=["popup"])
    assert popup_overlay_subtype_keys_for_scope(runner) == {
        "modal_interaction",
        "alert_popup",
    }


def test_popup_scope_enables_overlay_probe_gate():
    gates = engine_gates_for_scope(["popup"])
    assert GATE_CTA_TRACKING in gates
    assert GATE_POPUP_OVERLAY_PROBE in gates


def test_popup_scope_keeps_modal_and_alert_scenario_rows():
    runner = InteractionScopeRunner(interaction_scope=["popup"])
    rows = filter_out_of_scope_interaction_scenarios(
        [
            {"scenario_id": "modal_interaction_tracking", "interaction_filter_key": "modal_interaction"},
            {"scenario_id": "alert_popup_tracking", "interaction_filter_key": "alert_popup"},
            {"scenario_id": "tooltip_tracking", "interaction_filter_key": "tooltip"},
        ],
        runner,
    )
    assert len(rows) == 2
    assert {row["interaction_filter_key"] for row in rows} == {
        "modal_interaction",
        "alert_popup",
    }
