"""AEP scroll must force-reload before capture so one-shot milestones can re-fire."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from core.interaction.scroll_engine import _ensure_navigation


@pytest.mark.asyncio
async def test_ensure_navigation_force_reload_even_when_already_on_url():
    page = MagicMock()
    page.url = "https://example.com/page"
    page.goto = AsyncMock()
    page.wait_for_load_state = AsyncMock()

    await _ensure_navigation(page, "https://example.com/page", force_reload=True)

    page.goto.assert_awaited_once()
    assert page.goto.await_args.args[0] == "https://example.com/page"


@pytest.mark.asyncio
async def test_ensure_navigation_skips_goto_when_same_url_without_force():
    page = MagicMock()
    page.url = "https://example.com/page"
    page.goto = AsyncMock()
    page.wait_for_load_state = AsyncMock()

    await _ensure_navigation(page, "https://example.com/page", force_reload=False)

    page.goto.assert_not_called()
    page.wait_for_load_state.assert_awaited()
