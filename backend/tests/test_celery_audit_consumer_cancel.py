"""Cooperative cancel + Celery time limits for /run_audit consumer."""

from __future__ import annotations

import pytest


def test_is_run_audit_cancelled_false_without_session(monkeypatch):
    from core.celery_audit_consumer import _is_run_audit_cancelled

    assert _is_run_audit_cancelled(None) is False
    assert _is_run_audit_cancelled("") is False


def test_check_run_audit_cancelled_raises_when_flag_set(monkeypatch):
    from core.celery_audit_consumer import (
        RunAuditCancelledError,
        _check_run_audit_cancelled,
    )

    monkeypatch.setattr(
        "core.celery_audit_consumer._is_run_audit_cancelled",
        lambda _sid: True,
    )
    moves: list[tuple] = []
    monkeypatch.setattr(
        "core.celery_audit_consumer._append_move",
        lambda audit_id, move, **kwargs: moves.append((audit_id, move, kwargs)),
    )

    with pytest.raises(RunAuditCancelledError):
        _check_run_audit_cancelled(99, "audit_test-session", move="interaction_cancelled")

    assert moves
    assert moves[0][1] == "interaction_cancelled"
    assert moves[0][2]["overall_status"] == "CANCELLED"


def test_run_audit_task_limits_configured(monkeypatch):
    monkeypatch.setenv("AUDIT_RUN_AUDIT_SINGLE_SOFT_TIME_LIMIT_S", "1200")
    monkeypatch.setenv("AUDIT_RUN_AUDIT_SINGLE_HARD_TIME_LIMIT_S", "1500")
    monkeypatch.setenv("AUDIT_RUN_AUDIT_MULTI_SOFT_TIME_LIMIT_S", "7200")
    monkeypatch.setenv("AUDIT_RUN_AUDIT_MULTI_HARD_TIME_LIMIT_S", "7500")

    from core import celery_audit_consumer

    celery_audit_consumer._configure_run_audit_task_limits()
    annotations = celery_audit_consumer.app.conf.task_annotations

    assert annotations["core.celery_audit_consumer.handle"]["soft_time_limit"] == 1200
    assert annotations["core.celery_audit_consumer.handle"]["time_limit"] == 1500
    assert (
        annotations["core.celery_audit_consumer.handle_multiple_urls"]["soft_time_limit"]
        == 7200
    )
    assert (
        annotations["core.celery_audit_consumer.handle_multiple_urls"]["time_limit"]
        == 7500
    )


@pytest.mark.asyncio
async def test_run_multi_serial_stops_on_cooperative_cancel(monkeypatch):
    """Local simulation: serial multi-URL run exits after cancel flag is set."""
    import asyncio

    from core.audit.orchestrator import AuditOrchestrator
    from core.celery_audit_consumer import run_multi

    session_id = "audit_local_cancel_sim"
    AuditOrchestrator._cancellation_flags.pop(session_id, None)
    AuditOrchestrator._cancellation_db_cache.pop(session_id, None)

    pages_visited: list[str] = []
    finalized: dict[str, object] = {}
    cancel_after_pages = 2

    def fake_is_cancelled(sid: str) -> bool:
        return len(pages_visited) >= cancel_after_pages

    async def fake_resolve_url_list(_req):
        return ["https://example.com/a", "https://example.com/b", "https://example.com/c"]

    async def fake_visit_page(url, *_args, **_kwargs):
        pages_visited.append(url)
        await asyncio.sleep(0)
        return 1, 0, len(pages_visited) * 10

    def fake_finalize_cancelled(audit_id, *, audit_session_id=None):
        finalized["audit_id"] = audit_id
        finalized["session_id"] = audit_session_id

    monkeypatch.setattr(
        "core.celery_audit_consumer.resolve_url_list",
        fake_resolve_url_list,
    )
    monkeypatch.setattr("core.celery_audit_consumer.visit_page", fake_visit_page)
    monkeypatch.setattr("core.celery_audit_consumer._page_parallel_cap", lambda: 1)
    monkeypatch.setattr(
        "core.celery_audit_consumer._is_run_audit_cancelled",
        fake_is_cancelled,
    )
    monkeypatch.setattr(
        "core.celery_audit_consumer._start_crawl_logging",
        lambda **_kwargs: None,
    )
    monkeypatch.setattr(
        "core.celery_audit_consumer._stamp_run_audit_page_progress",
        lambda **_kwargs: None,
    )
    monkeypatch.setattr(
        "core.celery_audit_consumer._append_move",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        "core.celery_audit_consumer._finalize_run_audit_cancelled",
        fake_finalize_cancelled,
    )
    monkeypatch.setattr(
        "core.celery_audit_consumer.finalize_audit",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("finalize_audit should not run on cancel")
        ),
    )

    await run_multi(
        4242,
        {"audit_type": "gtm", "url": "https://example.com/a"},
        audit_session_id=session_id,
    )

    assert pages_visited == [
        "https://example.com/a",
        "https://example.com/b",
    ]
    assert finalized["audit_id"] == 4242
    assert finalized["session_id"] == session_id
