"""Ensure CDP finish persist keeps expected_contract for Technical Fix."""

from __future__ import annotations

from core.audit.aggregation.runtime_finish import (
    _scenario_rows_as_dicts,
    persist_finish_scenario_rows,
)
from core.audit.prescriptive_audit_fields import enrich_scenario_api_dict


class _FakeSession:
    def __init__(self) -> None:
        self.added: list = []
        self.deleted: list = []

    def exec(self, _statement):  # noqa: ANN001
        return _EmptyResult()

    def delete(self, row) -> None:  # noqa: ANN001
        self.deleted.append(row)

    def add(self, row) -> None:  # noqa: ANN001
        self.added.append(row)


class _EmptyResult:
    def all(self):
        return []


def test_persist_finish_scenario_rows_merges_expected_contract_into_metadata():
    session = _FakeSession()
    contract = {
        "interaction_filter_key": "button_click",
        "datalayer_event_name": "internalcampaignClick",
        "platform": "adobe_launch",
        "expected_datalayer_push": {
            "event": "internalcampaignClick",
            "internalCampaign": {"ctatext": "Subscribe"},
        },
    }
    written = persist_finish_scenario_rows(
        session,
        audit_id=42,
        scenarios=[
            {
                "scenario_id": "cdp_launch_button_click",
                "scenario_title": "Button click - Subscribe",
                "status": "FAIL",
                "source_url": "https://example.com/",
                "interaction_filter_key": "button_click",
                "details": "No Adobe Analytics beacon observed after 'Subscribe'.",
                "element_metadata": {
                    "control_label": "Subscribe",
                    "text": "Subscribe",
                    "selector": "button.subscribe",
                },
                "expected_contract": contract,
                "gap_code": "missing_datalayer",
                "prescriptive_mode": True,
            },
            {
                "scenario_id": "cdp_launch_page_load",
                "scenario_title": "Page View",
                "status": "FAIL",
                "source_url": "https://example.com/",
                "interaction_filter_key": "page_load",
                "details": "No page view beacon.",
                # page_load intentionally has no expected_contract
            },
        ],
    )
    assert written == 2
    assert len(session.added) == 2

    click_row = session.added[0]
    meta = click_row.element_metadata or {}
    assert meta.get("expected_contract") == contract
    assert meta.get("gap_code") == "missing_datalayer"
    assert meta.get("prescriptive_mode") is True
    assert meta.get("selector") == "button.subscribe"

    enriched = enrich_scenario_api_dict(
        {
            "scenario_id": click_row.scenario_id,
            "element_metadata": click_row.element_metadata,
        }
    )
    assert enriched.get("expected_contract") == contract

    page_row = session.added[1]
    page_meta = page_row.element_metadata or {}
    assert "expected_contract" not in page_meta


def test_scenario_rows_as_dicts_promotes_prescriptive_fields():
    class _OrmRow:
        scenario_id = "cdp_launch_card_click"
        scenario_title = "Card click"
        status = "FAIL"
        source_url = "https://example.com/"
        interaction_filter_key = "card_click"
        details = "No beacon"
        evidence = []
        recommendation = None
        category = "Click Interactions"
        ui_details = None
        element_metadata = {
            "expected_contract": {
                "interaction_filter_key": "card_click",
                "datalayer_event_name": "internalcampaignClick",
            },
            "gap_code": "missing_datalayer",
        }

    rows = _scenario_rows_as_dicts([_OrmRow()])
    assert rows[0]["expected_contract"]["interaction_filter_key"] == "card_click"
    assert rows[0]["gap_code"] == "missing_datalayer"
