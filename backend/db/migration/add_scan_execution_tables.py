"""Idempotently create Phase 1 scan-execution ledger tables."""

from __future__ import annotations

from sqlalchemy import inspect

from database import engine
from models.scan_execution import (
    AuditScanAttemptDB,
    AuditScanInteractionDB,
    AuditScanJourneyDB,
    AuditScanPageDB,
)


def run() -> None:
    inspector = inspect(engine)
    existing = set(inspector.get_table_names())
    for model in (
        AuditScanPageDB,
        AuditScanInteractionDB,
        AuditScanJourneyDB,
        AuditScanAttemptDB,
    ):
        table = model.__table__
        if table.name in existing:
            continue
        table.create(bind=engine, checkfirst=True)


if __name__ == "__main__":
    run()
