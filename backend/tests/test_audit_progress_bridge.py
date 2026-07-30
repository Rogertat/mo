"""Tests for audit progress bridge helpers (Phase 4 / E4-S5)."""

from __future__ import annotations

from core.realtime.audit_progress_bridge import translate_progress_to_ws_message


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
    assert msg["type"] == "audit_progress"
    assert msg["audit_session_id"] == "s1"
    assert msg["state"] == "SCANNING_PAGES"
    assert msg["page_ledger"]["completed"] == 2
