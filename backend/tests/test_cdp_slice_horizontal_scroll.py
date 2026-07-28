import pytest

from core.audit.cdp_slice.runner import _run_single_horizontal_scroll_scenario
from core.platform.ids import PLATFORM_LAUNCH


class _Spec:
    key = "horizontal_scroll"
    label = "Horizontal scroll"
    category = "Scroll Interactions"
    action = "scroll_h"
    selector = ".carousel"


@pytest.mark.asyncio
async def test_horizontal_scroll_emits_single_standardized_scenario(monkeypatch):
    from core.audit.cdp_slice import runner

    async def fake_discover_by_selector(*_args, **_kwargs):
        return [
            {"selector": ".carousel-1", "text": "Featured offers", "heading": "Hero", "index": 0},
            {"selector": ".carousel-2", "text": "Premium Savings", "heading": "Hero", "index": 1},
        ]

    async def fake_perform_action(*_args, **_kwargs):
        return True

    async def fake_wait_for_platform_beacon(*_args, **_kwargs):
        return None

    async def fake_drain_hooks(*_args, **_kwargs):
        return None

    monkeypatch.setattr(runner.cdp_runtime, "discover_by_selector", fake_discover_by_selector)
    monkeypatch.setattr(runner, "_perform_action", fake_perform_action)
    monkeypatch.setattr(runner.cdp_runtime, "wait_for_platform_beacon", fake_wait_for_platform_beacon)
    monkeypatch.setattr(runner.cdp_runtime, "drain_hooks", fake_drain_hooks)

    bucket = [{"platform": "launch", "url": "before", "body": ""}]
    bucket.append({"platform": "launch", "url": "after", "body": "pe=lnk_o"})

    row = await _run_single_horizontal_scroll_scenario(
        object(),
        bucket,
        "https://example.com",
        platform=PLATFORM_LAUNCH,
        spec=_Spec(),
    )

    assert row["interaction_filter_key"] == "horizontal_scroll"
    assert row["scenario_title"] == "Adobe Analytics Horizontal scroll"
