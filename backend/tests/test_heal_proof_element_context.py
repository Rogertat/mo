"""Phase 5 — element context on metric-match contracts; no generic click PASS."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.heal.launch.core.proof_drivers.scripts import (
    MissingElementContextError,
    click_interaction,
    form_interaction,
)
from core.heal.launch.core.runtime_proof import build_runtime_proof_contracts

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "heal"


def test_metric_match_contract_includes_element_context(monkeypatch):
    row = json.loads(
        (FIXTURES / "heal_row_click_with_element_context.json").read_text(encoding="utf-8")
    )
    row.pop("expected_contract", None)

    monkeypatch.setattr(
        "core.heal.launch.core.runtime_proof.find_matching_metric_for_row",
        lambda specs, row: {
            "metric": {"events": [{"datalayer_event_name": "cta_click", "event_name": "cta_click"}]},
            "event_name": "cta_click",
        },
    )
    monkeypatch.setattr(
        "core.heal.launch.core.runtime_proof.get_profile_for_row",
        lambda row: type(
            "P",
            (),
            {"proof_driver_key": "click", "proof_wait_ms": 1000},
        )(),
    )
    contracts = build_runtime_proof_contracts(
        {"goals": []},
        [row],
        heal_url=row["source_url"],
    )
    assert contracts, "expected at least one metric-match contract"
    ctx = contracts[0].get("element_context") or {}
    assert ctx.get("css_selector") or ctx.get("selector") or ctx.get("text")
    assert contracts[0].get("scenario_id") == "cta_click_1"


@pytest.mark.asyncio
async def test_missing_element_context_does_not_generic_click_pass(monkeypatch):
    monkeypatch.setattr(
        "core.heal.launch.core.proof_drivers.scripts._allow_generic_click",
        lambda: False,
    )

    class _FakePage:
        async def evaluate(self, *a, **k):
            raise AssertionError("generic click must not run")

    with pytest.raises(MissingElementContextError):
        await click_interaction(
            _FakePage(),
            {"scenario_id": "cta_click_1", "interaction_filter_key": "click", "element_context": {}},
        )


@pytest.mark.asyncio
async def test_form_proof_default_non_committing(monkeypatch):
    monkeypatch.setattr(
        "core.heal.launch.core.proof_drivers.scripts._allow_side_effects",
        lambda: False,
    )
    monkeypatch.setattr(
        "core.heal.launch.core.proof_drivers.scripts.parse_form_tracking_scenario",
        lambda scenario_id: {"phase_key": "formsubmit"},
    )
    seen = {}

    class _FakePage:
        async def evaluate(self, script, *args):
            seen["script"] = script
            seen["args"] = args
            return None

    await form_interaction(
        _FakePage(),
        {"scenario_id": "form_submit", "interaction_filter_key": "form"},
    )
    assert "preventDefault" in str(seen.get("script") or "")
    assert seen.get("args") and seen["args"][0] is False
