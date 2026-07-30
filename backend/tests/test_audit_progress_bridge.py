"""Tests for audit progress bridge helpers (Phase 4 / E4-S5)."""

from __future__ import annotations

import sys
import types

from core.realtime.audit_progress_bridge import AuditProgressBridge, translate_progress_to_ws_message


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
    monkeypatch.setitem(
        sys.modules,
        "redis",
        types.SimpleNamespace(from_url=lambda *args, **kwargs: FakeRedis()),
    )

    bridge = AuditProgressBridge(on_message=events.append)
    assert bridge.start() is True
    msg = bridge.poll_once()
    assert msg["audit_session_id"] == "s2"
    assert events[0]["event"] == "page_completed"
    assert bridge._pubsub.pattern == "xdr:audit:progress:*"
