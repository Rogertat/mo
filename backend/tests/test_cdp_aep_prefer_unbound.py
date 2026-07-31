"""Regression: AEP CDP catalog slice must set `prefer` before evidence_window.

Bug (application_20260731_122220.log):
  UnboundLocalError: cannot access local variable 'prefer'
  when platform=aep_websdk — prefer was only assigned in the Launch/GTM branch,
  so Deep Scan interaction probing crashed after page_load and returned 1 FAIL row.
"""

from __future__ import annotations

import pytest

from core.audit.cdp_slice.runner import _run_catalog_slice
from core.platform.ids import PLATFORM_AEP_WEBSDK


class _ButtonSpec:
    key = "button_click"
    label = "Button click"
    category = "Click Interactions"
    action = "click"
    selector = "button.btn"


@pytest.mark.asyncio
async def test_aep_catalog_slice_sets_prefer_for_evidence_window(monkeypatch):
    from core.audit.cdp_slice import runner

    control = {
        "selector": "button.btn",
        "text": "Subscribe",
        "heading": "Footer",
        "tag": "button",
        "index": 0,
    }

    async def fake_discover_by_selector(*_args, **_kwargs):
        return [dict(control)]

    async def fake_ok(*_args, **_kwargs):
        return True

    async def fake_none(*_args, **_kwargs):
        return None

    class _Safety:
        allowed = True
        reason = ""

        def to_metadata(self):
            return {}

    monkeypatch.setattr(
        runner, "_catalog_specs_for_platform", lambda *_a, **_k: [_ButtonSpec()]
    )
    monkeypatch.setattr(
        runner,
        "classify_cdp_interaction_safety",
        lambda **_k: _Safety(),
    )
    monkeypatch.setattr(runner.cdp_runtime, "warm_page_for_catalog", fake_none)
    monkeypatch.setattr(runner.cdp_runtime, "prepare_discovery_for_key", fake_none)
    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover_by_selector)
    monkeypatch.setattr(runner, "_perform_action", fake_ok)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_none)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_none)
    monkeypatch.setattr(runner.cdp_runtime, "restore_url_if_needed", fake_none)
    monkeypatch.setattr(
        runner,
        "aep_verdict_for_window",
        lambda *_a, **_k: ("PASS", "AEP click beacon observed.", {"url": "/ee/v1/interact"}),
    )

    bucket: list = []
    rows = await _run_catalog_slice(
        object(),
        bucket,
        "https://xerabankaep.xerago.com/",
        {"button_click"},
        platform=PLATFORM_AEP_WEBSDK,
    )

    # Primary regression: slice must complete (no UnboundLocalError on prefer).
    assert rows, "expected at least one AEP catalog scenario"
    exercised = [
        r
        for r in rows
        if str(r.get("interaction_filter_key") or "") == "button_click"
        and str(r.get("status") or "").upper() == "PASS"
    ]
    assert exercised, f"expected PASS button_click row; got={rows!r}"
    assert exercised[0]["evidence_window"]["prefer"] == "click"
