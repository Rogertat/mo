"""Celery sync bridge + retry classification for durable page collection."""

from __future__ import annotations

import asyncio

import pytest

from core.audit.page_scan import cdp_runner
from core.audit.page_scan.cdp_runner import (
    _new_page_collection_loop,
    _run_pool_shutdown,
    _shutdown_page_collection_loop,
    execute_page_collection,
    format_page_collection_error,
)
from core.jobs.audit_tasks import _is_retryable


def test_format_page_collection_error_empty_oserror():
    err = OSError()
    assert str(err) == ""
    text = format_page_collection_error(err)
    assert "OSError" in text
    assert text.strip()


def test_format_page_collection_error_includes_errno_and_winerror():
    err = OSError(22, "invalid")
    err.winerror = 232
    text = format_page_collection_error(err)
    assert "errno=22" in text
    assert "winerror=232" in text
    assert "invalid" in text


def test_format_page_collection_error_keeps_message():
    text = format_page_collection_error(RuntimeError("browser websocket closed"))
    assert "browser websocket closed" in text
    assert "RuntimeError" in text


def test_is_retryable_empty_oserror():
    assert _is_retryable(OSError()) is True


def test_is_retryable_timeout():
    assert _is_retryable(TimeoutError("timed out")) is True


def test_is_retryable_page_collection_wrapper():
    assert _is_retryable(RuntimeError("page_collection_failed: OSError: empty_message"))


def test_is_retryable_empty_message_non_oserror():
    class _Opaque(Exception):
        def __str__(self) -> str:
            return ""

    assert _is_retryable(_Opaque()) is True


def test_is_retryable_permanent_message():
    assert _is_retryable(RuntimeError("permanent failure")) is False


def test_new_page_collection_loop_non_windows(monkeypatch):
    monkeypatch.setattr(cdp_runner.py_platform, "system", lambda: "Linux")
    loop = _new_page_collection_loop()
    try:
        assert loop is not None
        assert not loop.is_closed()
    finally:
        loop.close()


def test_run_pool_shutdown_skips_closed_loop():
    loop = asyncio.new_event_loop()
    loop.close()
    _run_pool_shutdown(loop)  # no-op


def test_shutdown_page_collection_loop_handles_pool_errors(monkeypatch):
    loop = asyncio.new_event_loop()

    def _boom(_loop):
        raise RuntimeError("pool down")

    monkeypatch.setattr(cdp_runner, "_run_pool_shutdown", _boom)
    _shutdown_page_collection_loop(loop)
    assert loop.is_closed()


def test_execute_page_collection_uses_owned_loop(monkeypatch):
    seen = {}

    async def _fake_collect(url, *, platforms=None, interaction_scope=None, audit_logger=None, **_kwargs):
        seen["loop"] = asyncio.get_running_loop()
        seen["url"] = url
        return {"ok": True, "mode": "stub", "url": url, "scenarios": []}

    def _fake_shutdown(loop):
        seen["shutdown_loop"] = loop
        if not loop.is_closed():
            loop.close()

    monkeypatch.setattr(cdp_runner, "collect_page_via_cdp", _fake_collect)
    monkeypatch.setattr(cdp_runner, "_shutdown_page_collection_loop", _fake_shutdown)

    out = execute_page_collection("https://example.com/", platforms=["launch"])
    assert out["ok"] is True
    assert seen["url"] == "https://example.com/"
    assert seen.get("loop") is not None
    assert seen.get("shutdown_loop") is seen["loop"]


def test_execute_page_collection_wraps_empty_errors(monkeypatch):
    async def _boom(url, *, platforms=None, interaction_scope=None, audit_logger=None, **_kwargs):
        raise OSError()

    def _fake_shutdown(loop):
        if not loop.is_closed():
            loop.close()

    monkeypatch.setattr(cdp_runner, "collect_page_via_cdp", _boom)
    monkeypatch.setattr(cdp_runner, "_shutdown_page_collection_loop", _fake_shutdown)

    with pytest.raises(RuntimeError) as exc_info:
        execute_page_collection("https://example.com/")
    assert "page_collection_failed" in str(exc_info.value)
    assert "OSError" in str(exc_info.value)
