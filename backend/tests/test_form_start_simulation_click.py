"""formStart simulation must click into a field (Launch Core focus needs a trusted gesture)."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from core.interaction.form_engine import _simulate_start


@pytest.mark.asyncio
async def test_simulate_start_clicks_field_instead_of_only_synthetic_focus():
    field = MagicMock()
    field.count = AsyncMock(return_value=1)
    field.scroll_into_view_if_needed = AsyncMock()
    field.click = AsyncMock()

    locator = MagicMock()
    locator.first = field

    frame = MagicMock()
    frame.locator = MagicMock(return_value=locator)
    frame.evaluate = AsyncMock()

    await _simulate_start(frame, "#newsletterForm")

    frame.locator.assert_called_once()
    css = frame.locator.call_args[0][0]
    assert "#newsletterForm" in css
    assert "input" in css
    field.click.assert_awaited()
    frame.evaluate.assert_not_awaited()


@pytest.mark.asyncio
async def test_simulate_start_falls_back_to_evaluate_when_no_field():
    field = MagicMock()
    field.count = AsyncMock(return_value=0)

    locator = MagicMock()
    locator.first = field

    frame = MagicMock()
    frame.locator = MagicMock(return_value=locator)
    frame.evaluate = AsyncMock()

    await _simulate_start(frame, "#newsletterForm")

    frame.evaluate.assert_awaited()
    field.click.assert_not_called()
