"""Session teardown helpers must be importable and not hang when idle."""

from __future__ import annotations

from conftest import _leftover_nondaemon_threads, _run_coro_timeout


async def _noop():
    return None


def test_run_coro_timeout_returns_when_idle():
    _run_coro_timeout(_noop(), 2.0)


def test_leftover_nondaemon_threads_lists_running_threads():
    leftover = _leftover_nondaemon_threads()
    assert isinstance(leftover, list)
