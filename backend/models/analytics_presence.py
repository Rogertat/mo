from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint, Index
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

class AnalyticsPresenceAuditDB(SQLModel, table=True):
    """Analytics Presence Audit table for storing comprehensive analytics audit results"""
    __tablename__ = "analytics_presence_audits"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="projects.id", index=True)
    audit_session_id: str = Field(max_length=255, index=True)
    url: str = Field(max_length=500)
    overall_status: str = Field(max_length=20)  # PASS, WARN, FAIL, UNKNOWN
    health_score: int = Field(default=0)  # 0-100
    total_scenarios: int = Field(default=0)
    passed_scenarios: int = Field(default=0)
    failed_scenarios: int = Field(default=0)
    warning_scenarios: int = Field(default=0)
    evidence_summary: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    recommendations: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    technical_details: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    interaction_scope: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    show_infrastructure_issues: bool = Field(default=False)
    performance_metrics: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    audit_group_id: Optional[str] = Field(default=None, max_length=64, index=True)
    # Phase 13.5 — heartbeat for orphan reaper / durable guardianship.
    last_progress_at: Optional[datetime] = Field(default=None, index=True)
    created_date: datetime = Field(default_factory=utc_now)
    
    # Relationships
    project: Optional["ProjectDB"] = Relationship(back_populates="analytics_presence_audits")
    scenario_results: List["AnalyticsPresenceScenarioDB"] = Relationship(back_populates="audit")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AnalyticsPresenceAuditDB(id={self.id}, project_id={self.project_id}, status={self.overall_status})>"
    
    def __str__(self):
        return f"AnalyticsPresenceAudit {self.id} - {self.url}"

class AnalyticsPresenceScenarioDB(SQLModel, table=True):
    """Analytics Presence Scenario table for storing individual scenario results"""
    __tablename__ = "analytics_presence_scenarios"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    audit_id: int = Field(foreign_key="analytics_presence_audits.id", index=True)
    scenario_id: str = Field(max_length=100)  # scenario_1, scenario_2, etc.
    scenario_title: str = Field(max_length=255)
    status: str = Field(max_length=20)  # PASS, WARN, FAIL, INFO, UNKNOWN
    evidence: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    details: Optional[str] = Field(default=None, max_length=1000)
    recommendation: Optional[str] = Field(default=None, max_length=1000)
    source_url: Optional[str] = Field(default=None, max_length=500)
    interaction_filter_key: Optional[str] = Field(default=None, max_length=32, index=True)
    category: Optional[str] = Field(default=None, max_length=128)
    ui_details: Optional[str] = Field(default=None, sa_column=Column(Text))
    element_metadata: Optional[Dict] = Field(default=None, sa_column=Column(JSON))
    created_date: datetime = Field(default_factory=utc_now)
    
    # Relationships
    audit: Optional["AnalyticsPresenceAuditDB"] = Relationship(back_populates="scenario_results")
    
    class Config:
        from_attributes = True
    
    def __repr__(self) -> str:
        return f"<AnalyticsPresenceScenarioDB(id={self.id}, scenario_id={self.scenario_id}, status={self.status})>"
    
    def __str__(self):
        return f"Scenario {self.scenario_id} - {self.status}"


class AuditPageCollectionDB(SQLModel, table=True):
    """Per-page scenarios/inventory for scalable durable audits (Phase 12).

    Replaces the growing ``technical_details.page_collections`` JSON blob.
    Unique on ``(audit_id, source_url)`` for idempotent upserts.
    """

    __tablename__ = "audit_page_collections"
    __table_args__ = (
        UniqueConstraint("audit_id", "source_url", name="uq_audit_page_collection_url"),
        Index("ix_audit_page_collections_session", "audit_session_id"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    audit_id: int = Field(foreign_key="analytics_presence_audits.id", index=True)
    audit_session_id: str = Field(max_length=255, index=True)
    source_url: str = Field(max_length=500)
    scenarios_json: Optional[List] = Field(default=None, sa_column=Column(JSON))
    inventory_json: Optional[List] = Field(default=None, sa_column=Column(JSON))
    status: str = Field(default="completed", max_length=32)  # completed | failed
    scenario_count: int = Field(default=0)
    passed_count: int = Field(default=0)
    failed_count: int = Field(default=0)
    created_date: datetime = Field(default_factory=utc_now)
    updated_date: datetime = Field(default_factory=utc_now)

    class Config:
        from_attributes = True

