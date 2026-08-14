"""Tests for deploy-request approval notifications (WBS 3.5).

Unit: the pure template builder + the gated, best-effort SMTP sender (with a
MOCK transport — never a real connection). Integration: submit/approve/reject
fire notifications to the right recipients via an injected recording sender
(mock SMTP — NO real mail); cancel is silent; delivery is best-effort.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from database import get_db
from middleware.jwt_auth import get_current_user
from models import ActivityLogDB, DeployRequestDB, UserDB
from controllers import deploy_request_controller as deploy_request_routes
from controllers.deploy_request_controller import get_notification_sender
from core.deploy.notifications import (
    EVENT_APPROVED,
    EVENT_REJECTED,
    EVENT_SUBMITTED,
    build_notification,
    deliver_notifications,
    send_email_smtp,
)

REQ = {
    "id": 7,
    "project_id": 1,
    "deployment_type": "adobe",
    "requested_by_email": "dev@x.com",
    "reviewed_by_email": "boss@x.com",
    "review_comment": "looks good",
}


# =========================================================================== #
# Unit — template builder
# =========================================================================== #
def test_submitted_template():
    n = build_notification(EVENT_SUBMITTED, REQ)
    assert "Review needed" in n.subject
    assert "#7" in n.subject
    assert "dev@x.com" in n.body


def test_approved_template_includes_comment():
    n = build_notification(EVENT_APPROVED, REQ)
    assert "Approved" in n.subject
    assert "boss@x.com" in n.body
    assert "looks good" in n.body


def test_rejected_template_includes_reason():
    n = build_notification(EVENT_REJECTED, REQ)
    assert "Rejected" in n.subject
    assert "looks good" in n.body


# =========================================================================== #
# Unit — gated, best-effort SMTP sender (mock transport)
# =========================================================================== #
class _FakeSMTP:
    def __init__(self):
        self.logged_in = False
        self.sent = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, u, p):
        self.logged_in = True

    def send_message(self, msg):
        self.sent.append(msg)


_SMTP_CFG = {
    "host": "smtp.example.com",
    "port": 465,
    "username": "u@x.com",
    "password": "pw",
    "from_email": "u@x.com",
    "from_name": "Deploy Bot",
}


def test_sender_disabled_by_default_no_send(monkeypatch):
    monkeypatch.delenv("DEPLOY_EMAIL_NOTIFICATIONS", raising=False)
    fake = _FakeSMTP()
    sent = send_email_smtp("to@x.com", "s", "b", smtp_settings=_SMTP_CFG, smtp_factory=lambda: fake)
    assert sent is False
    assert fake.sent == []  # transport never used


def test_sender_sends_when_enabled(monkeypatch):
    monkeypatch.setenv("DEPLOY_EMAIL_NOTIFICATIONS", "true")
    fake = _FakeSMTP()
    sent = send_email_smtp("to@x.com", "s", "b", smtp_settings=_SMTP_CFG, smtp_factory=lambda: fake)
    assert sent is True
    assert fake.logged_in is True
    assert len(fake.sent) == 1


def test_sender_skips_when_unconfigured(monkeypatch):
    monkeypatch.setenv("DEPLOY_EMAIL_NOTIFICATIONS", "true")
    cfg = dict(_SMTP_CFG, host="")  # missing host
    assert send_email_smtp("to@x.com", "s", "b", smtp_settings=cfg, smtp_factory=lambda: _FakeSMTP()) is False


def test_sender_never_raises(monkeypatch):
    monkeypatch.setenv("DEPLOY_EMAIL_NOTIFICATIONS", "true")

    def boom():
        raise RuntimeError("smtp down")

    # Even a connection failure returns False rather than raising.
    assert send_email_smtp("to@x.com", "s", "b", smtp_settings=_SMTP_CFG, smtp_factory=boom) is False


def test_deliver_dedups_and_collects_sent():
    calls = []

    def rec(to, subject, body):
        calls.append(to)
        return True

    sent = deliver_notifications(EVENT_SUBMITTED, REQ, ["a@x.com", "a@x.com", "b@x.com", ""], sender=rec)
    assert sent == ["a@x.com", "b@x.com"]  # deduped, blanks dropped
    assert calls == ["a@x.com", "b@x.com"]


def test_deliver_swallows_sender_errors():
    def boom(to, subject, body):
        raise RuntimeError("nope")

    assert deliver_notifications(EVENT_APPROVED, REQ, ["a@x.com"], sender=boom) == []


# =========================================================================== #
# Integration — routes fire notifications via an injected recording sender
# =========================================================================== #
BASE = "/api/deploy-requests"


class RecordingSender:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, to, subject, body):
        if self.fail:
            raise RuntimeError("smtp down")
        self.calls.append({"to": to, "subject": subject, "body": body})
        return True


def _user(uid, role, email):
    return UserDB(id=uid, name=role, email=email, role=role, hashed_password="x")


AUDITOR = _user(4, "auditor", "auditor@x.com")
REVIEWER = _user(2, "reviewer", "rev@x.com")


@pytest.fixture
def engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    for model in (UserDB, DeployRequestDB, ActivityLogDB):
        model.__table__.create(bind=eng)
    with Session(eng) as s:  # seeded approver users -> submit-notification recipients
        s.add(_user(1, "admin", "admin@x.com"))
        s.add(_user(2, "reviewer", "rev@x.com"))
        s.commit()
    yield eng
    eng.dispose()


def _client(engine, user, sender):
    app = FastAPI()
    app.include_router(deploy_request_routes.router)

    def _get_db_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = _get_db_override
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_notification_sender] = lambda: sender
    return TestClient(app)


def _submit(engine, sender):
    resp = _client(engine, AUDITOR, sender).post(
        BASE, json={"project_id": 1, "config_id": 10, "deployment_type": "adobe"}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def test_submit_notifies_approvers(engine):
    sender = RecordingSender()
    _submit(engine, sender)
    recipients = {c["to"] for c in sender.calls}
    assert recipients == {"admin@x.com", "rev@x.com"}
    assert all("Review needed" in c["subject"] for c in sender.calls)


def test_approve_notifies_requester(engine):
    sender = RecordingSender()
    rid = _submit(engine, RecordingSender())  # submit with a throwaway sender
    sender.calls.clear()
    resp = _client(engine, REVIEWER, sender).post(f"{BASE}/{rid}/approve", json={"comment": "ok"})
    assert resp.status_code == 200, resp.text
    assert [c["to"] for c in sender.calls] == ["auditor@x.com"]
    assert "Approved" in sender.calls[0]["subject"]


def test_reject_notifies_requester(engine):
    rid = _submit(engine, RecordingSender())
    sender = RecordingSender()
    resp = _client(engine, REVIEWER, sender).post(f"{BASE}/{rid}/reject", json={"comment": "no"})
    assert resp.status_code == 200, resp.text
    assert [c["to"] for c in sender.calls] == ["auditor@x.com"]
    assert "Rejected" in sender.calls[0]["subject"]


def test_cancel_is_silent(engine):
    rid = _submit(engine, RecordingSender())
    sender = RecordingSender()
    resp = _client(engine, AUDITOR, sender).post(f"{BASE}/{rid}/cancel", json={})
    assert resp.status_code == 200, resp.text
    assert sender.calls == []  # no notification on cancel


def test_notification_failure_does_not_break_request(engine):
    # A failing sender must not break submit (best-effort).
    resp = _client(engine, AUDITOR, RecordingSender(fail=True)).post(
        BASE, json={"project_id": 1, "config_id": 10, "deployment_type": "adobe"}
    )
    assert resp.status_code == 200, resp.text
