from __future__ import annotations

from sqlmodel import Session, SQLModel, create_engine

from db.query.scan_execution_queries import (
    create_or_get_interaction,
    create_or_get_page,
    get_page_by_hash,
    update_page_state,
)
from models.scan_execution import AuditScanInteractionDB, AuditScanPageDB


def _db():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(
        engine,
        tables=[AuditScanPageDB.__table__, AuditScanInteractionDB.__table__],
    )
    return engine


def test_create_or_get_page_is_idempotent():
    engine = _db()
    with Session(engine) as db:
        first = create_or_get_page(
            db,
            audit_id=1,
            audit_session_id="sess-1",
            normalized_url="https://example.com/",
            url_hash="abc",
            discovery_sources=["seed"],
        )
        second = create_or_get_page(
            db,
            audit_id=1,
            audit_session_id="sess-1",
            normalized_url="https://example.com/",
            url_hash="abc",
            discovery_sources=["seed"],
        )
        assert first.id == second.id
        assert get_page_by_hash(db, audit_id=1, url_hash="abc").id == first.id


def test_create_interaction_and_update_page_state():
    engine = _db()
    with Session(engine) as db:
        page = create_or_get_page(
            db,
            audit_id=1,
            audit_session_id="sess-1",
            normalized_url="https://example.com/",
            url_hash="abc",
        )
        interaction = create_or_get_interaction(
            db,
            audit_id=1,
            audit_session_id="sess-1",
            page_id=page.id,
            interaction_filter_key="button_click",
            locator_fingerprint="locator-1",
            safety_classification="allow",
        )
        assert interaction.page_id == page.id

        page = update_page_state(db, page, state="audited", attempt_count=1)
        assert page.state == "audited"
        assert page.attempt_count == 1
