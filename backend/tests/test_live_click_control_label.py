"""live_click_control_label resolves alloy-style image names (alt/aria)."""

import pytest

from core.interaction.probes.probe_common import live_click_control_label


class _FakeControl:
    def __init__(self, name: str):
        self._name = name

    async def evaluate(self, _script):
        return self._name


@pytest.mark.asyncio
async def test_live_click_control_label_uses_dom_name_over_stub():
    label = await live_click_control_label(
        _FakeControl("Xera Bank — Home"), fallback="Image link"
    )
    assert label == "Xera Bank — Home"


@pytest.mark.asyncio
async def test_live_click_control_label_falls_back_when_empty():
    label = await live_click_control_label(_FakeControl(""), fallback="Image link")
    assert label == "Image link"
