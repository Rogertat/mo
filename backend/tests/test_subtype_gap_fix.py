"""Regression tests for closing the 9-subtype auto-heal gap on Launch + GTM.

These tests pin the behaviour described in
docs/Interaction-Auto-Heal-Subtype-Gap-Fix.md:

- The 5 scroll subtypes and 4 hover subtypes flip `heal_supported` to `True`
  on `adobe_launch` and `gtm` audits.
- `page_load` remains `heal_supported: True` with its Partial notes.
- AEP remains `heal_supported: False` for these keys (separate workstream).
- Heal scenario-id -> issue-type mappings resolve correctly for every
  subtype scenario id so the heal endpoint can locate its issue type.
"""

from __future__ import annotations

from core.audit.diagnosis_capabilities import get_diagnosis_capabilities
from core.audit.interaction_filter_defaults import (
    default_audit_interaction_filter_mapping_rows,
    default_filter_keys,
)
from core.audit.interaction_filter_service import (
    invalidate_audit_interaction_filters_cache,
    sync_registry_audit_interaction_filters,
)
from core.heal.interaction_config import (
    get_heal_interaction_mappings,
    invalidate_heal_interaction_mappings_cache,
)
from core.heal.interaction_defaults import default_heal_interaction_mapping_rows


SCROLL_SUBTYPE_KEYS = (
    "horizontal_scroll",
    "infinite_scroll",
    "sticky_scroll",
    "scroll_reveal_animation",
    "parallax_scroll",
)

HOVER_SUBTYPE_KEYS = (
    "hover_animation",
    "hover_tooltip",
    "hover_dropdown",
    "hover_zoom",
)

UNFINISHED_KEYS = SCROLL_SUBTYPE_KEYS + HOVER_SUBTYPE_KEYS

SCROLL_SUBTYPE_SCENARIOS = (
    "horizontal_scroll_tracking",
    "infinite_scroll_tracking",
    "sticky_scroll_tracking",
    "scroll_reveal_animation_tracking",
    "parallax_scroll_tracking",
)

HOVER_SUBTYPE_SCENARIOS = (
    "hover_animation_tracking",
    "hover_tooltip_tracking",
    "hover_dropdown_tracking",
    "hover_zoom_tracking",
)


def _sync_registry():
    invalidate_audit_interaction_filters_cache()
    invalidate_heal_interaction_mappings_cache()
    sync_registry_audit_interaction_filters()
    get_heal_interaction_mappings()


def test_filter_key_to_issue_type_rows_seeded_for_unfinished_subtypes():
    """Registry JSON must include filter_key_to_issue_type rows for all 9 keys."""
    rows = [
        row
        for row in default_audit_interaction_filter_mapping_rows()
        if row.get("mapping_kind") == "filter_key_to_issue_type"
    ]
    by_source = {row["source_key"]: row["target_key"] for row in rows if row.get("source_key")}

    assert len(by_source) == 71, f"Expected 71 filter_key_to_issue_type rows, got {len(by_source)}"

    expected_issue = {
        "horizontal_scroll": "Scroll depth",
        "infinite_scroll": "Scroll depth",
        "sticky_scroll": "Scroll depth",
        "scroll_reveal_animation": "Scroll depth",
        "parallax_scroll": "Scroll depth",
        "hover_animation": "Hover",
        "hover_tooltip": "Hover",
        "hover_dropdown": "Hover",
        "hover_zoom": "Hover",
    }
    for key, issue in expected_issue.items():
        assert by_source.get(key) == issue, (
            f"Registry missing/incorrect filter_key_to_issue_type for {key}: {by_source.get(key)}"
        )


def test_heal_scenario_mappings_seeded_for_scroll_subtypes():
    """heal_interaction_defaults must map each scroll subtype scenario id to Scroll depth."""
    rows = default_heal_interaction_mapping_rows()
    scenario_map = {
        row["source_key"]: (row.get("target_key") or "")
        for row in rows
        if row.get("mapping_kind") == "scenario_issue_type"
    }
    for scenario_id in SCROLL_SUBTYPE_SCENARIOS:
        assert scenario_id in scenario_map, (
            f"Missing scenario_issue_type for {scenario_id}"
        )
        assert scenario_map[scenario_id] == "Scroll depth", (
            f"{scenario_id} mapped to {scenario_map[scenario_id]!r}, expected 'Scroll depth'"
        )

    for scenario_id in HOVER_SUBTYPE_SCENARIOS:
        assert scenario_id in scenario_map, (
            f"Missing scenario_issue_type for {scenario_id}"
        )
        assert scenario_map[scenario_id] == "Hover", (
            f"{scenario_id} mapped to {scenario_map[scenario_id]!r}, expected 'Hover'"
        )


def test_unfinished_subtypes_heal_supported_on_launch_and_gtm():
    _sync_registry()
    caps_launch = get_diagnosis_capabilities("launch")
    caps_gtm = get_diagnosis_capabilities("gtm")

    for key in UNFINISHED_KEYS:
        launch_row = next(r for r in caps_launch["filter_keys"] if r["key"] == key)
        gtm_row = next(r for r in caps_gtm["filter_keys"] if r["key"] == key)
        assert launch_row["diagnosis_supported"] is True, f"{key} diagnosis not supported on launch"
        assert gtm_row["diagnosis_supported"] is True, f"{key} diagnosis not supported on gtm"
        assert launch_row["heal_supported"] is True, f"{key} heal not supported on launch"
        assert gtm_row["heal_supported"] is True, f"{key} heal not supported on gtm"
        assert not launch_row.get("notes"), f"{key} launch unexpectedly carries notes"
        assert not gtm_row.get("notes"), f"{key} gtm unexpectedly carries notes"


def test_aep_remains_heal_unsupported_for_unfinished_subtypes():
    _sync_registry()
    caps = get_diagnosis_capabilities("aep_websdk")
    for key in UNFINISHED_KEYS:
        row = next(r for r in caps["filter_keys"] if r["key"] == key)
        assert row["diagnosis_supported"] is True
        assert row["heal_supported"] is False
        assert "AEP heal not implemented" in (row.get("notes") or "")


def test_page_load_remains_heal_supported_with_partial_notes():
    _sync_registry()
    caps_gtm = get_diagnosis_capabilities("gtm")
    caps_launch = get_diagnosis_capabilities("launch")
    for caps, platform in ((caps_launch, "launch"), (caps_gtm, "gtm")):
        row = next(r for r in caps["filter_keys"] if r["key"] == "page_load")
        assert row["heal_supported"] is True
        assert row.get("notes"), f"page_load on {platform} missing Partial notes"


def test_capability_heal_supported_keys_count_is_seventy_on_launch_and_gtm():
    """70, not 71: the legacy `cta` filter key was retired from the registry (c4e7a745)."""
    _sync_registry()
    caps_launch = get_diagnosis_capabilities("launch")
    caps_gtm = get_diagnosis_capabilities("gtm")
    assert len(caps_launch["heal_supported_interaction_keys"]) == 70
    assert len(caps_gtm["heal_supported_interaction_keys"]) == 70

    for key in UNFINISHED_KEYS:
        assert key in caps_launch["heal_supported_interaction_keys"], key
        assert key in caps_gtm["heal_supported_interaction_keys"], key


def test_registry_filter_keys_present_for_all_unfinished_subtypes():
    by_key = {item["key"]: item for item in default_filter_keys()}
    for key in UNFINISHED_KEYS:
        assert key in by_key, f"Filter key {key} missing from registry seed"
        assert by_key[key].get("engine_gate") not in (None, "", "planned"), key
        assert by_key[key].get("execution_profile") not in (None, "", "planned"), key