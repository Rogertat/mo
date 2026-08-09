"""Tests for audit progress bridge helpers (Phase 4 / E4-S5)."""

from __future__ import annotations

from unittest.mock import MagicMock

from core.realtime.audit_progress_bridge import (
    AuditProgressBridge,
    translate_progress_to_ws_message,
)


def test_translate_progress_to_ws_message():
    event = {
        "audit_session_id": "s1",
        "event": "page_done",
        "state": "SCANNING_PAGES",
        "fencing_token": 3,
        "page_ledger": {"queued": 1, "completed": 2},
        "payload": {"url": "https://example.com/"},
    }
    msg = translate_progress_to_ws_message(event)
    assert msg["type"] == "audit_status_update"
    assert msg["audit_session_id"] == "s1"
    assert msg["state"] == "SCANNING_PAGES"
    assert msg["stage_label"] == "Checking pages"
    assert msg["page_ledger"]["completed"] == 2
    assert msg["urls_completed"] == 2


def test_persist_progress_updates_evidence_summary(monkeypatch):
    from core.realtime import audit_progress_bridge as bridge

    audit = MagicMock()
    audit.technical_details = {}
    audit.evidence_summary = {}
    session = MagicMock()
    session.exec.return_value.first.return_value = audit
    session_cm = MagicMock()
    session_cm.__enter__.return_value = session
    session_cm.__exit__.return_value = False

    monkeypatch.setattr("database.get_db_session", lambda: session_cm)
    monkeypatch.setattr(
        "core.jobs.audit_task_config.load_audit_task_limits",
        lambda: type("L", (), {"max_inflight_pages_per_audit": 5})(),
    )

    ok = bridge._persist_progress_to_db(
        "sess-ev",
        {
            "event": "page_completed",
            "state": "SCANNING_PAGES",
            "page_ledger": {
                "page_count": 6,
                "queued": 1,
                "leased": 1,
                "completed": 4,
                "failed": 0,
            },
            "payload": {},
        },
    )
    assert ok is True
    assert audit.evidence_summary["total_urls"] == 6
    assert audit.evidence_summary["completed_urls"] == 4
    assert "durable_progress" in audit.technical_details
    session.commit.assert_called()


def test_bridge_start_subscribes_to_all_sessions(monkeypatch):
    events = []

    class FakePubSub:
        def __init__(self):
            self.pattern = None

        def psubscribe(self, pattern):
            self.pattern = pattern

        def get_message(self, timeout=0.1):
            return {
                "type": "pmessage",
                "data": '{"audit_session_id":"s2","event":"page_completed"}',
            }

        def close(self):
            return None

    class FakeRedis:
        def __init__(self):
            self.pubsub_obj = FakePubSub()

        def pubsub(self, ignore_subscribe_messages=True):
            return self.pubsub_obj

    monkeypatch.setattr(
        "core.realtime.audit_progress_bridge.durable_orchestration_enabled",
        lambda: True,
    )
    monkeypatch.setattr(
        "core.realtime.audit_progress_bridge.resolve_optional_redis_url",
        lambda: "redis://example",
    )
    monkeypatch.setattr(
        "core.realtime.audit_progress_bridge.make_redis_client",
        lambda *args, **kwargs: FakeRedis(),
    )

    bridge = AuditProgressBridge(on_message=events.append)
    assert bridge.start() is True
    msg = bridge.poll_once()
    assert msg["audit_session_id"] == "s2"
    assert events[0]["event"] == "page_completed"
    assert bridge._pubsub.pattern == "xdr:audit:progress:*"
