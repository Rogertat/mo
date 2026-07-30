"""Unit tests for audit dead-letter / failed-terminal helpers (Phase 4)."""

from __future__ import annotations

from core.jobs.audit_dead_letter import (
    clear_dead_letters,
    dlq_key,
    list_dead_letters,
    record_dead_letter,
    route_dead_letter_queue_name,
)


class _FakeRedis:
    def __init__(self):
        self.lists = {}

    def rpush(self, key, value):
        self.lists.setdefault(key, []).append(value)
        return len(self.lists[key])

    def ltrim(self, key, start, end):
        items = self.lists.get(key, [])
        if start < 0:
            items = items[start:]
        else:
            stop = end + 1 if end >= 0 else None
            items = items[start:stop]
        self.lists[key] = items

    def lrange(self, key, start, end):
        items = self.lists.get(key, [])
        if end < 0:
            return items[start:]
        return items[start : end + 1]

    def llen(self, key):
        return len(self.lists.get(key, []))

    def delete(self, key):
        return 1 if self.lists.pop(key, None) is not None else 0


class _FailingRedis:
    def rpush(self, *args, **kwargs):
        raise RuntimeError("redis down")

    def ltrim(self, *args, **kwargs):
        raise RuntimeError("redis down")

    def lrange(self, *args, **kwargs):
        raise RuntimeError("redis down")

    def llen(self, *args, **kwargs):
        raise RuntimeError("redis down")

    def delete(self, *args, **kwargs):
        raise RuntimeError("redis down")


def test_record_and_list_dead_letters_memory_fallback():
    clear_dead_letters("dlq-mem-sess", client=_FakeRedis())
    entry = record_dead_letter(
        audit_session_id="dlq-mem-sess",
        audit_id=9,
        page_id="p1",
        url="https://example.com/fail",
        attempt=2,
        reason="collection_failed_terminal",
        error="timeout",
        task_id="task-1",
        client=_FailingRedis(),
    )
    assert entry.url == "https://example.com/fail"
    listed = list_dead_letters("dlq-mem-sess", client=_FailingRedis())
    assert any(e.page_id == "p1" for e in listed)
    assert clear_dead_letters("dlq-mem-sess", client=_FailingRedis()) >= 1


def test_record_dead_letter_redis_list():
    fake = _FakeRedis()
    clear_dead_letters("dlq-redis-sess", client=fake)
    record_dead_letter(
        audit_session_id="dlq-redis-sess",
        audit_id=1,
        page_id="p2",
        url="https://example.com/a",
        attempt=1,
        reason="collection_soft_fail",
        error="scenario_failures",
        client=fake,
    )
    key = dlq_key("dlq-redis-sess")
    assert fake.llen(key) == 1
    entries = list_dead_letters("dlq-redis-sess", client=fake)
    assert len(entries) == 1
    assert entries[0].reason == "collection_soft_fail"
    assert entries[0].terminal is True


def test_route_dead_letter_queue_name(monkeypatch):
    monkeypatch.delenv("AUDIT_DLQ_QUEUE", raising=False)
    assert route_dead_letter_queue_name() == "audit-dead-letter"
    monkeypatch.setenv("AUDIT_DLQ_QUEUE", "custom-dlq")
    assert route_dead_letter_queue_name() == "custom-dlq"
