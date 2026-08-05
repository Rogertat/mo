"""Phase 13.4 / 13.5 — durable Redis fail-loud + orphan reaper."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.audit.deep_scan.page_ledger import (
    DurableRedisUnavailable,
    clear_page_ledger,
    get_page_ledger,
)
from core.jobs.audit_reaper import reap_orphaned_running_audits


@pytest.mark.unit
def test_redis_unreachable_aborts_durable_run(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "1")
    monkeypatch.delenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", raising=False)
    clear_page_ledger("fail-loud")

    with patch(
        "core.audit.deep_scan.page_ledger._redis_url",
        return_value="redis://127.0.0.1:1/0",
    ), patch(
        "core.jobs.audit_task_config.make_redis_client",
        side_effect=RuntimeError("connection refused"),
    ):
        # Force cache miss so we attempt Redis construction.
        clear_page_ledger("fail-loud")
        with pytest.raises(DurableRedisUnavailable):
            get_page_ledger("fail-loud")


@pytest.mark.unit
def test_memory_fallback_still_allowed_when_not_durable(monkeypatch):
    monkeypatch.setenv("AUDIT_DEEP_DURABLE_ORCHESTRATION", "0")
    monkeypatch.setenv("AUDIT_DEEP_PAGE_LEDGER_REDIS", "1")
    clear_page_ledger("local-mem")
    with patch(
        "core.audit.deep_scan.page_ledger._redis_url",
        return_value="redis://127.0.0.1:1/0",
    ), patch(
        "core.jobs.audit_task_config.make_redis_client",
        side_effect=RuntimeError("connection refused"),
    ):
        clear_page_ledger("local-mem")
        ledger = get_page_ledger("local-mem")
        assert ledger.enqueue_urls(["https://x.example/"]) == 1
    clear_page_ledger("local-mem")


@pytest.mark.unit
def test_reaper_fails_orphaned_running_audits(monkeypatch):
    monkeypatch.setenv("AUDIT_ORPHAN_REAPER_STALE_S", "300")
    now = datetime.now(timezone.utc)
    orphan = SimpleNamespace(
        id=1,
        audit_session_id="orphan-inproc",
        overall_status="RUNNING",
        created_date=now - timedelta(seconds=900),
        last_progress_at=now - timedelta(seconds=900),
        technical_details={},
        evidence_summary={},
    )
    durable = SimpleNamespace(
        id=2,
        audit_session_id="orphan-durable",
        overall_status="RUNNING",
        created_date=now - timedelta(seconds=900),
        last_progress_at=now - timedelta(seconds=900),
        technical_details={"durable_orchestration": True},
        evidence_summary={},
    )
    fresh = SimpleNamespace(
        id=3,
        audit_session_id="fresh",
        overall_status="RUNNING",
        created_date=now - timedelta(seconds=30),
        last_progress_at=now - timedelta(seconds=10),
        technical_details={},
        evidence_summary={},
    )

    session = MagicMock()
    session.exec.return_value.all.return_value = [orphan, durable, fresh]

    with patch("database.get_db_session") as gds, patch(
        "sqlalchemy.orm.attributes.flag_modified",
        lambda *a, **k: None,
    ):
        gds.return_value.__enter__.return_value = session
        gds.return_value.__exit__.return_value = False
        result = reap_orphaned_running_audits(now=now)

    assert "orphan-inproc" in result["failed"]
    assert orphan.overall_status == "FAILED"
    assert orphan.technical_details.get("failure_reason") == "orphaned_by_restart"
    assert "orphan-durable" in result["handed_to_watchdog"]
    assert durable.overall_status == "RUNNING"
    assert "fresh" in result["skipped"]
