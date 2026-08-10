"""Phase 6 — GTM interaction events are UNVERIFIABLE via page-collect proof."""

from __future__ import annotations

import pytest

from core.heal.verification_status import PROOF_INCONCLUSIVE, normalize_proof_result_status
from core.platform.gtm.heal_proof_driver import GtmProofDriver


@pytest.mark.asyncio
async def test_gtm_proof_unverifiable_non_pageload():
    driver = GtmProofDriver()
    result = await driver.verify(
        "https://example.com/",
        {
            "flow": "gtm_heal",
            "heal_context": {
                "heal_rows": [
                    {"expected_contract": {"datalayer_event_name": "select_item"}}
                ]
            },
            "page_data": {
                "detected": True,
                "gtm_container_detected": True,
                "data_layer": [{"event": "page_view"}],
                "ga4_events": [{"event_name": "page_view"}],
            },
        },
    )
    assert result["status"] == "unverifiable"
    assert normalize_proof_result_status(result) == PROOF_INCONCLUSIVE
