"""Unit tests for ``middleware.decorators.instrument`` (Phase 3.6)."""

from __future__ import annotations

import logging

import pytest

from middleware.decorators import instrument, log_call, log_operation


def test_instrument_sync_logs_start_and_done(caplog):
    @instrument("demo.sync")
    def add(a, b):
        return a + b

    with caplog.at_level(logging.INFO, logger="middleware.instrument"):
        assert add(2, 3) == 5
    messages = [r.message for r in caplog.records]
    assert "demo.sync start" in messages
    assert "demo.sync done" in messages


@pytest.mark.asyncio
async def test_instrument_async_logs_start_and_done(caplog):
    @instrument("demo.async")
    async def mul(a, b):
        return a * b

    with caplog.at_level(logging.INFO, logger="middleware.instrument"):
        assert await mul(2, 4) == 8
    messages = [r.message for r in caplog.records]
    assert "demo.async start" in messages
    assert "demo.async done" in messages


def test_instrument_logs_failed_and_reraises(caplog):
    @instrument("demo.fail")
    def boom():
        raise ValueError("nope")

    with caplog.at_level(logging.INFO, logger="middleware.instrument"):
        with pytest.raises(ValueError, match="nope"):
            boom()
    messages = [r.message for r in caplog.records]
    assert "demo.fail start" in messages
    assert "demo.fail failed" in messages
    assert "demo.fail done" not in messages


def test_log_call_is_instrument_alias():
    assert log_call is instrument


def test_log_operation_delegates(caplog):
    log = logging.getLogger("test.log_operation")

    @log_operation(log, "legacy.op")
    def ping():
        return "ok"

    with caplog.at_level(logging.INFO, logger="test.log_operation"):
        assert ping() == "ok"
    messages = [r.message for r in caplog.records]
    assert "legacy.op start" in messages
    assert "legacy.op done" in messages
