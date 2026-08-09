#!/usr/bin/env python3
"""Analytics presence audit read/delete helpers."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlmodel import Session, select

from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB

logger = logging.getLogger(__name__)


class AnalyticsPresenceService:
    """Service for reading and deleting analytics presence audits."""

    def __init__(self, db: Session):
        self.db = db

    def get_audit_by_session_id(self, audit_session_id: str) -> Optional[AnalyticsPresenceAuditDB]:
        statement = select(AnalyticsPresenceAuditDB).where(
            AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
        )
        return self.db.exec(statement).first()

    def get_audits_by_project(
        self, project_id: int, limit: int = 50, offset: int = 0
    ) -> List[AnalyticsPresenceAuditDB]:
        statement = (
            select(AnalyticsPresenceAuditDB)
            .where(AnalyticsPresenceAuditDB.project_id == project_id)
            .order_by(AnalyticsPresenceAuditDB.created_date.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(self.db.exec(statement).all())

    def get_audit_scenarios(self, audit_id: int) -> List[AnalyticsPresenceScenarioDB]:
        statement = (
            select(AnalyticsPresenceScenarioDB)
            .where(AnalyticsPresenceScenarioDB.audit_id == audit_id)
            .order_by(AnalyticsPresenceScenarioDB.id)
        )
        return list(self.db.exec(statement).all())

    def get_audit_summary(self) -> Dict[str, Any]:
        audits = list(self.db.exec(select(AnalyticsPresenceAuditDB)).all())
        if not audits:
            return {
                "total_audits": 0,
                "successful_audits": 0,
                "failed_audits": 0,
                "average_health_score": 0,
                "most_common_issues": [],
                "recent_audits": [],
            }

        successful_audits = len(
            [a for a in audits if a.overall_status in ["PASS", "WARN"]]
        )
        failed_audits = len([a for a in audits if a.overall_status == "FAIL"])
        health_scores = [a.health_score for a in audits if a.health_score is not None]
        average_health_score = (
            sum(health_scores) / len(health_scores) if health_scores else 0
        )

        failed_scenarios = list(
            self.db.exec(
                select(AnalyticsPresenceScenarioDB).where(
                    AnalyticsPresenceScenarioDB.status == "FAIL"
                )
            ).all()
        )
        issue_counts: Dict[str, int] = {}
        for scenario in failed_scenarios:
            issue = scenario.scenario_title
            issue_counts[issue] = issue_counts.get(issue, 0) + 1
        most_common_issues = [
            issue for issue, _ in sorted(issue_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        ]

        recent_audits = list(
            self.db.exec(
                select(AnalyticsPresenceAuditDB)
                .order_by(AnalyticsPresenceAuditDB.created_date.desc())
                .limit(10)
            ).all()
        )
        return {
            "total_audits": len(audits),
            "successful_audits": successful_audits,
            "failed_audits": failed_audits,
            "average_health_score": round(average_health_score, 2),
            "most_common_issues": most_common_issues,
            "recent_audits": recent_audits,
        }

    def delete_audit(self, audit_id: int) -> bool:
        audit = self.db.get(AnalyticsPresenceAuditDB, audit_id)
        if not audit:
            return False
        for scenario in self.get_audit_scenarios(audit_id):
            self.db.delete(scenario)
        self.db.delete(audit)
        self.db.commit()
        logger.info("Deleted audit %s and scenarios", audit_id)
        return True


AuditPresence = AnalyticsPresenceService
