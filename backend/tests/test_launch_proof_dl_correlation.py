"""Launch inject proof: healCorrelationId lives on data layer, not Analytics eVars."""

from __future__ import annotations

import asyncio

from core.heal.launch.core.proof_evidence import (
    data_layer_carries_heal_correlation,
    evaluate_proof_driver_evidence,
)
from core.platform.launch.proof_driver import LaunchProofDriver
from core.proof.runner import ProofReport, RowProofResult, RuntimeProofRunner


def test_data_layer_carries_xdrh_heal_correlation():
    pushes = [
        {"event": "clickInteraction", "healCorrelationId": "xdrh-abc123-xyz"},
        {"event": "pageView"},
    ]
    assert data_layer_carries_heal_correlation(pushes) is True


def test_data_layer_correlation_absent_without_field():
    pushes = [{"event": "clickInteraction", "clickInteraction": {"label": "Back to top"}}]
    assert data_layer_carries_heal_correlation(pushes) is False


def test_evaluate_proof_driver_evidence_accepts_dl_correlation_without_evar():
    beacon = (
        "https://example.com/b/ss/rsid/1/AA-1"
        "?pe=lnk_o&pev2=Back%20to%20top&v1=cta&events=event1"
    )
    evidence = evaluate_proof_driver_evidence(
        [beacon],
        correlation_id="deploy-corr-id",
        datalayer_event_name="clickInteraction",
        data_layer_pushes=[
            {
                "event": "clickInteraction",
                "healCorrelationId": "xdrh-k1m2n3-abcd",
            }
        ],
        heal_correlation_field="healCorrelationId",
    )
    assert evidence["matched_event_name"] is True
    assert evidence["has_correlation_id"] is True
    assert evidence["data_layer_correlation"] is True


def test_evaluate_proof_driver_evidence_low_confidence_without_dl_or_evar():
    beacon = (
        "https://example.com/b/ss/rsid/1/AA-1"
        "?pe=lnk_o&pev2=Back%20to%20top&v1=cta&events=event1"
    )
    evidence = evaluate_proof_driver_evidence(
        [beacon],
        correlation_id="deploy-corr-id",
        datalayer_event_name="clickInteraction",
        data_layer_pushes=[{"event": "clickInteraction"}],
        heal_correlation_field="healCorrelationId",
    )
    assert evidence["matched_event_name"] is True
    assert evidence["has_correlation_id"] is False
    assert evidence["data_layer_correlation"] is False


def test_launch_proof_driver_maps_low_confidence_only_to_inconclusive():
    class _SimRunner(RuntimeProofRunner):
        async def run(self, rows, *, url, correlation_id, driver=None, max_attempts=None, retry_delay_s=None):
            report = ProofReport(correlation_id=correlation_id, url=url)
            report.rows.append(
                RowProofResult(
                    row_key="row::click_to_top",
                    interaction_filter_key="click_to_top",
                    status="LOW_CONFIDENCE",
                    passed_attempts=2,
                    attempts=[],
                    note="No heal correlation on data layer or Analytics beacon",
                )
            )
            return report

    driver = LaunchProofDriver(runner=_SimRunner())
    result = asyncio.run(
        driver.verify(
            "https://example.com",
            {
                "rows": [{"row_key": "r1", "interaction_filter_key": "click_to_top"}],
                "correlation_id": "c1",
            },
        )
    )
    assert result["status"] == "inconclusive"
    assert "low confidence" in str(result.get("reason") or "").lower()
