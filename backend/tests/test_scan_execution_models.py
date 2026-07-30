from __future__ import annotations

from sqlmodel import SQLModel, create_engine

from models.scan_execution import (
    AuditScanAttemptDB,
    AuditScanInteractionDB,
    AuditScanJourneyDB,
    AuditScanPageDB,
)


def test_scan_execution_models_create_tables():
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
    names = set(SQLModel.metadata.tables.keys())
    assert "audit_scan_pages" in names
    assert "audit_scan_interactions" in names
    assert "audit_scan_journeys" in names
    assert "audit_scan_attempts" in names
