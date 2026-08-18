"""Unit tests for core.audit.cta_tracking_engine (Playwright helpers + CTA detection)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from core.audit.cta_tracking_engine import (
    check_link_tracking_in_payload,
    check_popup_exists,
    detect_comprehensive_tracking,
    escape_popup,
    filter_clickable_elements,
    handle_cookie_consent,
    handle_navigation_and_new_tabs,
    refresh_and_recover,
    try_backdrop_click,
    try_cancel_button,
    try_close_button,
    try_escape_key,
    try_js_removal,
)


@pytest.mark.parametrize(
    "url,expected_type",
    [
        ("https://x.com/b/ss/?pe=lnk_o&x=1", "lnk_o (Custom Link)"),
        ("https://x.com/b/ss/?lnk_o=foo", "lnk_o (Custom Link)"),
        ("https://x.com/b/ss/?pe=lnk_d", "lnk_d (Download Link)"),
        ("https://x.com/b/ss/?lnk_d=1", "lnk_d (Download Link)"),
        ("https://x.com/b/ss/?pe=lnk_e", "lnk_e (Exit Link)"),
        ("https://x.com/b/ss/?lnk_e=1", "lnk_e (Exit Link)"),
        ("https://x.com/b/ss/?pe=pageview", None),
    ],
)
def test_check_link_tracking_in_payload(url, expected_type):
    found, link_type = check_link_tracking_in_payload(url)
    if expected_type is None:
        assert found is False
        assert link_type is None
    else:
        assert found is True
        assert link_type == expected_type


class _MockButton:
    def __init__(self, **kwargs):
        self._visible = kwargs.get("visible", True)
        self._enabled = kwargs.get("enabled", True)
        self._tag = kwargs.get("tag", "button")
        self._text = kwargs.get("text", "Click")
        self._aria = kwargs.get("aria", None)
        self._title = kwargs.get("title", None)
        self._raise_eval = kwargs.get("fail_eval", False)

    async def is_visible(self):
        return self._visible

    async def is_enabled(self):
        return self._enabled

    async def evaluate(self, script):
        if self._raise_eval:
            raise RuntimeError("eval failed")
        return self._tag

    async def inner_text(self):
        return self._text

    async def get_attribute(self, name):
        if name == "aria-label":
            return self._aria
        if name == "title":
            return self._title
        return None


def _mock_page(**kwargs):
    page = MagicMock()
    page.url = kwargs.get("url", "https://example.com/")
    page.evaluate = AsyncMock(return_value=kwargs.get("evaluate", False))
    page.keyboard = MagicMock()
    page.keyboard.press = AsyncMock()
    page.goto = AsyncMock()
    page.wait_for_load_state = AsyncMock()
    page.go_back = AsyncMock()

    locator = MagicMock()
    button = kwargs.get("button")
    if button is not None:
        locator.first = button
        locator.is_visible = button.is_visible
        locator.click = AsyncMock()
    else:
        locator.first = MagicMock()
        locator.is_visible = AsyncMock(return_value=kwargs.get("visible", False))
        locator.click = AsyncMock()
    page.locator = MagicMock(return_value=locator)

    context = MagicMock()
    context.pages = kwargs.get("pages", [page])
    context.on = MagicMock()
    page.context = context
    return page


@pytest.mark.asyncio
async def test_handle_cookie_consent_clicks_accept():
    accept = MagicMock()
    accept.is_visible = AsyncMock(return_value=True)
    accept.click = AsyncMock()
    page = _mock_page(button=accept)
    with patch("core.audit.cta_tracking_engine.asyncio.sleep", new_callable=AsyncMock):
        assert await handle_cookie_consent(page) is True
    accept.click.assert_awaited_once()


@pytest.mark.asyncio
async def test_handle_cookie_consent_returns_false_when_none_visible():
    page = _mock_page(visible=False)
    assert await handle_cookie_consent(page) is False


@pytest.mark.asyncio
async def test_filter_clickable_elements_skips_hidden_and_empty_decorative():
    buttons = [
        _MockButton(visible=False),
        _MockButton(enabled=False),
        _MockButton(tag="span", text="", aria=None, title=None),
        _MockButton(tag="button", text="Go"),
        _MockButton(tag="a", aria="menu"),
    ]
    page = _mock_page()
    out = await filter_clickable_elements(buttons, page)
    assert len(out) == 2


@pytest.mark.asyncio
async def test_filter_clickable_elements_keeps_button_on_eval_error():
    page = _mock_page()
    btn = _MockButton(fail_eval=True)
    out = await filter_clickable_elements([btn], page)
    assert out == [btn]


@pytest.mark.asyncio
async def test_check_popup_exists_true_and_false():
    page = _mock_page(evaluate=True)
    assert await check_popup_exists(page) is True
    page.evaluate = AsyncMock(side_effect=RuntimeError("boom"))
    assert await check_popup_exists(page) is False


@pytest.mark.asyncio
async def test_try_close_button_success():
    btn = MagicMock()
    btn.is_visible = AsyncMock(return_value=True)
    btn.click = AsyncMock()
    page = _mock_page(button=btn)
    assert await try_close_button(page) is True


@pytest.mark.asyncio
async def test_try_escape_key_success():
    page = _mock_page()
    assert await try_escape_key(page) is True
    page.keyboard.press.assert_awaited_once_with("Escape")


@pytest.mark.asyncio
async def test_try_backdrop_click_and_js_removal():
    page = _mock_page(evaluate=True)
    assert await try_backdrop_click(page) is True
    assert await try_js_removal(page) is True


@pytest.mark.asyncio
async def test_try_cancel_button_success():
    btn = MagicMock()
    btn.is_visible = AsyncMock(return_value=True)
    btn.click = AsyncMock()
    page = _mock_page(button=btn)
    assert await try_cancel_button(page) is True


@pytest.mark.asyncio
async def test_escape_popup_uses_first_successful_method():
    page = _mock_page()
    with (
        patch(
            "core.audit.cta_tracking_engine.try_close_button",
            new_callable=AsyncMock,
            return_value=True,
        ),
        patch(
            "core.audit.cta_tracking_engine.check_popup_exists",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch("core.audit.cta_tracking_engine.asyncio.sleep", new_callable=AsyncMock),
    ):
        ok, method = await escape_popup(page)
    assert ok is True
    assert method == "X/Close button"


@pytest.mark.asyncio
async def test_escape_popup_returns_false_when_all_fail():
    page = _mock_page()
    with (
        patch(
            "core.audit.cta_tracking_engine.try_close_button",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch(
            "core.audit.cta_tracking_engine.try_escape_key",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch(
            "core.audit.cta_tracking_engine.try_backdrop_click",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch(
            "core.audit.cta_tracking_engine.try_cancel_button",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch(
            "core.audit.cta_tracking_engine.try_js_removal",
            new_callable=AsyncMock,
            return_value=False,
        ),
    ):
        ok, method = await escape_popup(page)
    assert ok is False
    assert method is None


@pytest.mark.asyncio
async def test_handle_navigation_and_new_tabs_closes_extra_pages():
    main = _mock_page(url="https://example.com/a")
    extra = MagicMock()
    extra.close = AsyncMock()
    context = MagicMock()
    context.pages = [main, extra]
    with patch("core.audit.cta_tracking_engine.asyncio.sleep", new_callable=AsyncMock):
        assert await handle_navigation_and_new_tabs(main, context, "https://example.com/a") is True
    extra.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_handle_navigation_and_new_tabs_goes_back_when_url_changed():
    main = _mock_page(url="https://example.com/other")
    context = MagicMock()
    context.pages = [main]
    with patch("core.audit.cta_tracking_engine.asyncio.sleep", new_callable=AsyncMock):
        assert await handle_navigation_and_new_tabs(main, context, "https://example.com/") is True
    main.go_back.assert_awaited_once()


@pytest.mark.asyncio
async def test_refresh_and_recover_success():
    page = _mock_page()
    with (
        patch(
            "core.audit.cta_tracking_engine.handle_cookie_consent",
            new_callable=AsyncMock,
            return_value=True,
        ),
        patch("core.audit.cta_tracking_engine.asyncio.sleep", new_callable=AsyncMock),
    ):
        assert await refresh_and_recover(page, "https://example.com") is True


@pytest.mark.asyncio
async def test_detect_comprehensive_tracking_fails_without_analytics():
    page = _mock_page()
    result = await detect_comprehensive_tracking(page, [], "https://example.com")
    assert result["status"] == "FAIL"
    assert "not implemented" in result["details"].lower()


@pytest.mark.asyncio
async def test_detect_comprehensive_tracking_info_when_no_buttons():
    page = _mock_page()
    locator = MagicMock()
    locator.all = AsyncMock(return_value=[])
    page.locator = MagicMock(return_value=locator)
    page.evaluate = AsyncMock()
    events = [{"url": "https://adobe.com/b/ss/?pe=pageview"}]
    with (
        patch(
            "core.audit.cta_tracking_engine.filter_clickable_elements",
            new_callable=AsyncMock,
            return_value=[],
        ),
        patch("core.audit.cta_tracking_engine.asyncio.sleep", new_callable=AsyncMock),
    ):
        result = await detect_comprehensive_tracking(page, events, "https://example.com")
    assert result["status"] == "INFO"
    assert "No clickable elements" in result["details"]


@pytest.mark.asyncio
async def test_detect_comprehensive_tracking_warn_when_clicks_not_tracked():
    page = _mock_page()
    btn = MagicMock()
    btn.inner_text = AsyncMock(return_value="Buy now")
    btn.evaluate = AsyncMock(return_value="button")
    btn.scroll_into_view_if_needed = AsyncMock()
    btn.click = AsyncMock()

    locator = MagicMock()
    locator.all = AsyncMock(return_value=[btn])
    page.locator = MagicMock(return_value=locator)
    page.evaluate = AsyncMock()
    page.url = "https://example.com/"

    popup_locator = MagicMock()
    popup_locator.first = MagicMock()
    popup_locator.first.is_visible = AsyncMock(return_value=False)

    def locator_side_effect(selector):
        if "Continue" in selector or "Proceed" in selector:
            return popup_locator
        return locator

    page.locator = MagicMock(side_effect=locator_side_effect)
    page.evaluate = AsyncMock()

    events = [{"url": "https://adobe.com/b/ss/?pe=pageview"}]
    with (
        patch(
            "core.audit.cta_tracking_engine.filter_clickable_elements",
            new_callable=AsyncMock,
            return_value=[btn],
        ),
        patch(
            "core.audit.cta_tracking_engine.handle_cookie_consent",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch(
            "core.audit.cta_tracking_engine.check_popup_exists",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch(
            "core.audit.cta_tracking_engine.handle_navigation_and_new_tabs",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch("core.audit.cta_tracking_engine.random.choice", return_value=btn),
        patch("core.audit.cta_tracking_engine.asyncio.sleep", new_callable=AsyncMock),
    ):
        result = await detect_comprehensive_tracking(page, events, "https://example.com")

    assert result["status"] == "WARN"
    assert result["failed_tracking_count"] >= 1
    assert result["total_interactions_tested"] >= 1


@pytest.mark.asyncio
async def test_detect_comprehensive_tracking_records_successful_click():
    page = _mock_page()
    btn = MagicMock()
    btn.inner_text = AsyncMock(return_value="Buy")
    btn.evaluate = AsyncMock(return_value="button")
    btn.scroll_into_view_if_needed = AsyncMock()
    btn.click = AsyncMock()

    locator = MagicMock()
    locator.all = AsyncMock(return_value=[btn])
    popup_locator = MagicMock()
    popup_locator.first = MagicMock()
    popup_locator.first.is_visible = AsyncMock(return_value=False)
    page.locator = MagicMock(
        side_effect=lambda selector: popup_locator if "Continue" in selector else locator
    )
    page.url = "https://example.com/"
    page.evaluate = AsyncMock()

    request_handlers: list = []

    def capture_on(event, handler):
        if event == "request":
            request_handlers.append(handler)

    page.context.on = MagicMock(side_effect=capture_on)

    events = [{"url": "https://adobe.com/b/ss/?pe=pageview"}]

    async def fire_tracking_after_click(*_args, **_kwargs):
        for handler in request_handlers:
            await handler(SimpleNamespace(url="https://metrics.example.com/b/ss/?pe=lnk_o"))

    btn.click = AsyncMock(side_effect=fire_tracking_after_click)

    with (
        patch(
            "core.audit.cta_tracking_engine.filter_clickable_elements",
            new_callable=AsyncMock,
            return_value=[btn],
        ),
        patch(
            "core.audit.cta_tracking_engine.handle_cookie_consent",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch(
            "core.audit.cta_tracking_engine.check_popup_exists",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch(
            "core.audit.cta_tracking_engine.handle_navigation_and_new_tabs",
            new_callable=AsyncMock,
            return_value=False,
        ),
        patch("core.audit.cta_tracking_engine.random.choice", return_value=btn),
        patch("core.audit.cta_tracking_engine.asyncio.sleep", new_callable=AsyncMock),
    ):
        result = await detect_comprehensive_tracking(page, events, "https://example.com")

    assert result["status"] == "PASS"
    assert result["button_click_events_detected"] is True
    assert result["link_tracking_params_detected"] is True
    assert result["successful_tracking_count"] >= 1
