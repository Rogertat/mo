from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Column, JSON, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

from models.base import utc_now


class AuditScanPageDB(SQLModel, table=True):
    __tablename__ = "audit_scan_pages"
    __table_args__ = (
        UniqueConstraint("audit_id", "url_hash", name="uq_audit_scan_pages_audit_url_hash"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    audit_id: int = Field(index=True)
    audit_session_id: str = Field(max_length=255, index=True)
    normalized_url: str = Field(max_length=1024)
    url_hash: str = Field(max_length=64, index=True)
    discovery_sources: Optional[list] = Field(default=None, sa_column=Column(JSON))
    state: str = Field(default="discovered", max_length=32, index=True)
    attempt_count: int = Field(default=0)
    lease_owner: Optional[str] = Field(default=None, max_length=255)
    lease_heartbeat_at: Optional[datetime] = Field(default=None)
    error_code: Optional[str] = Field(default=None, max_length=64)
    error_message: Optional[str] = Field(default=None, sa_column=Column(Text))
    started_at: Optional[datetime] = Field(default=None)
    completed_at: Optional[datetime] = Field(default=None)
    created_at: datetime = Field(default_factory=utc_now, index=True)
    updated_at: datetime = Field(default_factory=utc_now)


class AuditScanInteractionDB(SQLModel, table=True):
    __tablename__ = "audit_scan_interactions"
    __table_args__ = (
        UniqueConstraint(
            "page_id",
            "locator_fingerprint",
            "interaction_filter_key",
            name="uq_audit_scan_interactions_page_locator_key",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    audit_id: int = Field(index=True)
    audit_session_id: str = Field(max_length=255, index=True)
    page_id: int = Field(index=True)
    interaction_filter_key: str = Field(max_length=64, index=True)
    locator_fingerprint: str = Field(max_length=128, index=True)
    safety_classification: Optional[str] = Field(default=None, max_length=32)
    eligible: bool = Field(default=True)
    attempted: bool = Field(default=False)
    executed: bool = Field(default=False)
    observed: bool = Field(default=False)
    state: str = Field(default="discovered", max_length=32, index=True)
    skip_reason: Optional[str] = Field(default=None, max_length=255)
    failure_reason: Optional[str] = Field(default=None, max_length=255)
    correlated_beacon_ids: Optional[list] = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utc_now, index=True)
    updated_at: datetime = Field(default_factory=utc_now)


class AuditScanJourneyDB(SQLModel, table=True):
    __tablename__ = "audit_scan_journeys"
    __table_args__ = (
        UniqueConstraint("audit_id", "journey_key", name="uq_audit_scan_journeys_audit_key"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    audit_id: int = Field(index=True)
    audit_session_id: str = Field(max_length=255, index=True)
    journey_key: str = Field(max_length=128, index=True)
    state: str = Field(default="discovered", max_length=32, index=True)
    failure_reason: Optional[str] = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=utc_now, index=True)
    updated_at: datetime = Field(default_factory=utc_now)


class AuditScanAttemptDB(SQLModel, table=True):
    __tablename__ = "audit_scan_attempts"
    __table_args__ = (
        UniqueConstraint(
            "audit_id",
            "entity_type",
            "entity_id",
            "attempt_number",
            name="uq_audit_scan_attempts_entity_attempt",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    audit_id: int = Field(index=True)
    audit_session_id: str = Field(max_length=255, index=True)
    entity_type: str = Field(max_length=32, index=True)
    entity_id: int = Field(index=True)
    attempt_number: int = Field(default=1)
    state: str = Field(default="started", max_length=32, index=True)
    error_code: Optional[str] = Field(default=None, max_length=64)
    error_message: Optional[str] = Field(default=None, sa_column=Column(Text))
    started_at: datetime = Field(default_factory=utc_now, index=True)
    completed_at: Optional[datetime] = Field(default=None)
