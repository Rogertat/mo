"""Phase 6 — GTM rollback scenario → event_name scope."""

from __future__ import annotations

from core.platform.gtm.scope import (
    event_names_from_heal_rows,
    resolve_gtm_rollback_event_names,
)


def test_gtm_scenario_ids_map_to_event_names():
    rows = [
        {
            "scenario_id": "cta_1",
            "row_key": "row-a",
            "expected_contract": {"datalayer_event_name": "select_content"},
        },
        {
            "scenario_id": "form_1",
            "row_key": "row-b",
            "event_name": "form_submit",
        },
    ]
    assert event_names_from_heal_rows(rows, scenario_ids=["cta_1"]) == ["select_content"]
    assert event_names_from_heal_rows(rows, row_keys=["row-b"]) == ["form_submit"]


def test_resolve_gtm_rollback_event_names_prefers_explicit():
    names = resolve_gtm_rollback_event_names(
        event_names=["page_view"],
        scenario_ids=["cta_1"],
        manifest={
            "heal_context": {
                "heal_rows": [
                    {
                        "scenario_id": "cta_1",
                        "expected_contract": {"datalayer_event_name": "select_content"},
                    }
                ]
            }
        },
    )
    assert names == ["page_view"]


def test_resolve_gtm_rollback_event_names_from_scenarios():
    names = resolve_gtm_rollback_event_names(
        scenario_ids=["cta_1"],
        manifest={
            "heal_context": {
                "heal_rows": [
                    {
                        "scenario_id": "cta_1",
                        "expected_contract": {"datalayer_event_name": "select_content"},
                    }
                ]
            }
        },
    )
    assert names == ["select_content"]
