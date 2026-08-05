from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlmodel import Session, SQLModel, create_engine, select

from db.query.scan_execution_queries import (
    cleanup_scan_execution_older_than,
    create_or_get_interaction,
    create_or_get_page,
    get_page_by_hash,
    ledger_retention_days,
    retention_cutoff,
    update_page_state,
)
from models.scan_execution import (
    AuditScanAttemptDB,
    AuditScanInteractionDB,
    AuditScanJourneyDB,
    AuditScanPageDB,
)


def _db():
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(
        engine,
        tables=[
            AuditScanPageDB.__table__,
            AuditScanInteractionDB.__table__,
            AuditScanJourneyDB.__table__,
            AuditScanAttemptDB.__table__,
        ],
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


def test_ledger_retention_days_default_and_override(monkeypatch):
    monkeypatch.delenv("AUDIT_SCAN_LEDGER_RETENTION_DAYS", raising=False)
    assert ledger_retention_days() == 90
    monkeypatch.setenv("AUDIT_SCAN_LEDGER_RETENTION_DAYS", "30")
    assert ledger_retention_days() == 30
    cutoff = retention_cutoff(older_than_days=7)
    assert cutoff < datetime.now(timezone.utc)


def test_cleanup_scan_execution_older_than_ttl():
    engine = _db()
    old = datetime.now(timezone.utc) - timedelta(days=120)
    recent = datetime.now(timezone.utc) - timedelta(days=1)
    with Session(engine) as db:
        stale_page = AuditScanPageDB(
            audit_id=1,
            audit_session_id="old-sess",
            normalized_url="https://example.com/old",
            url_hash="oldhash",
            created_at=old,
            updated_at=old,
        )
        fresh_page = AuditScanPageDB(
            audit_id=1,
            audit_session_id="new-sess",
            normalized_url="https://example.com/new",
            url_hash="newhash",
            created_at=recent,
            updated_at=recent,
        )
        db.add(stale_page)
        db.add(fresh_page)
        db.commit()
        db.refresh(stale_page)
        db.refresh(fresh_page)

        db.add(
            AuditScanInteractionDB(
                audit_id=1,
                audit_session_id="old-sess",
                page_id=stale_page.id,
                interaction_filter_key="button_click",
                locator_fingerprint="loc-old",
                created_at=old,
                updated_at=old,
            )
        )
        db.add(
            AuditScanJourneyDB(
                audit_id=1,
                audit_session_id="old-sess",
                journey_key="j1",
                created_at=old,
                updated_at=old,
            )
        )
        db.add(
            AuditScanAttemptDB(
                audit_id=1,
                audit_session_id="old-sess",
                entity_type="page",
                entity_id=stale_page.id,
                attempt_number=1,
                started_at=old,
            )
        )
        db.commit()

        dry = cleanup_scan_execution_older_than(db, older_than_days=90, dry_run=True)
        assert dry["deleted"] is False
        assert dry["counts"]["pages"] >= 1
        assert dry["counts"]["interactions"] >= 1

        result = cleanup_scan_execution_older_than(db, older_than_days=90)
        assert result["deleted"] is True
        assert result["counts"]["pages"] >= 1
        assert result["counts"]["interactions"] >= 1

        remaining_pages = list(db.exec(select(AuditScanPageDB)).all())
        assert len(remaining_pages) == 1
        assert remaining_pages[0].url_hash == "newhash"
        assert list(db.exec(select(AuditScanInteractionDB)).all()) == []
        assert list(db.exec(select(AuditScanJourneyDB)).all()) == []
