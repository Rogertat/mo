import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from core.deploy import cancellation


class FakeSession:
    def __init__(self):
        self.added = []
        self.commits = 0

    def add(self, value):
        self.added.append(value)

    def commit(self):
        self.commits += 1


def make_config(results):
    return SimpleNamespace(
        implementation_id="adobe_impl_1_123",
        implementation_results=json.dumps(results),
        auto_tag_status="implementing",
        error_details="old error",
        updated_at=None,
    )


def test_cancel_request_is_durable_and_idempotent(monkeypatch):
    config = make_config(
        {
            "implementation_id": "adobe_impl_1_123",
            "status": "running",
            "steps": [],
            "cancellable": True,
        }
    )
    monkeypatch.setattr(
        cancellation, "lock_implementation_config", lambda *_: config
    )
    db = FakeSession()

    response = cancellation.request_implementation_cancellation(
        db, "adobe_impl_1_123"
    )

    stored = json.loads(config.implementation_results)
    assert response["status"] == "cancel_requested"
    assert stored["cancel_requested"] is True
    assert db.commits == 1

    cancellation.mark_implementation_cancelled(config, stored)
    response = cancellation.request_implementation_cancellation(
        db, "adobe_impl_1_123"
    )
    assert response["status"] == "cancelled"


def test_cancel_is_rejected_after_publish_gate(monkeypatch):
    config = make_config(
        {
            "implementation_id": "adobe_impl_1_123",
            "status": "running",
            "steps": [],
            "publish_started": True,
            "cancellable": False,
        }
    )
    monkeypatch.setattr(
        cancellation, "lock_implementation_config", lambda *_: config
    )

    with pytest.raises(HTTPException) as exc_info:
        cancellation.request_implementation_cancellation(
            FakeSession(), "adobe_impl_1_123"
        )

    assert exc_info.value.status_code == 409
    assert "already publishing" in str(exc_info.value.detail)


def test_cancelled_state_marks_running_step_without_failure():
    config = make_config({})
    results = {
        "implementation_id": "adobe_impl_1_123",
        "status": "running",
        "steps": [{"id": "rules", "status": "running"}],
        "error": "stale",
    }

    cancellation.mark_implementation_cancelled(config, results)

    stored = json.loads(config.implementation_results)
    assert config.auto_tag_status == "cancelled"
    assert config.error_details is None
    assert stored["status"] == "cancelled"
    assert stored["implementation_finalized"] is True
    assert stored["steps"][0]["status"] == "cancelled"
    assert "error" not in stored
