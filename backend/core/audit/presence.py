#!/usr/bin/env python3
"""
Analytics Presence Audit Service
Service layer for integrating the analytics presence audit system with the backend API
"""

import os
import sys
import uuid
import asyncio
from datetime import datetime
from typing import Dict, List, Any, Optional
from pathlib import Path

# Add the Quantix V2 directory to the path
quantix_v2_path = Path(__file__).parent.parent.parent.parent / "Quantix V2" / "Quantix V2"
sys.path.insert(0, str(quantix_v2_path))

from sqlmodel import Session, select
from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB, ProjectDB
from core.audit.logger import AuditLogger
import logging

logger = logging.getLogger(__name__)

class AnalyticsPresenceService:
    """Service for managing analytics presence audits"""
    
    def __init__(self, db: Session):
        self.db = db
    
    async def run_audit(self, project_id: int, url: str) -> Dict[str, Any]:
        """
        Run analytics presence audit for a given URL
        
        Args:
            project_id: ID of the project
            url: URL to audit
            
        Returns:
            Dictionary with audit results
        """
        # Generate unique audit session ID
        audit_session_id = str(uuid.uuid4())
        
        # Initialize audit logger
        audit_logger = AuditLogger(audit_session_id)
        
        try:
            # Verify project exists
            project = self.db.get(ProjectDB, project_id)
            if not project:
                raise ValueError(f"Project with ID {project_id} not found")
            
            audit_logger.start_audit(url, project_id)
            logger.info(f"Starting analytics presence audit for project {project_id}, URL: {url}")
            
            # Run the advanced analytics audit engine (10 core logics)
            try:
                from core.audit.engines.launch import AdvancedAnalyticsAuditEngine

                audit_logger.info("Initializing AdvancedAnalyticsAuditEngine")

                engine = AdvancedAnalyticsAuditEngine(self.db)
                engine_result = await engine.run_comprehensive_audit(url, audit_logger)

                # Transform engine result into report shape expected by _save_audit_results
                summary = {
                    "overall_status": engine_result.get("overall_status", "UNKNOWN"),
                    "overall_health_score": engine_result.get("health_score", 0),
                    "total_scenarios": engine_result.get("total_scenarios", 0),
                    "passed_scenarios": engine_result.get("passed_scenarios", 0),
                    "failed_scenarios": engine_result.get("failed_scenarios", 0),
                    "warning_scenarios": engine_result.get("warning_scenarios", 0)
                }

                # Include ALL scenarios (PASS/FAIL/WARN) in report generation
                scenario_details = {}
                scenario_results = engine_result.get("scenario_results", []) or []
                for idx, s in enumerate(scenario_results, 1):
                    key = s.get("scenario_id") or f"scenario_{idx}"
                    scenario_details[key] = {
                        "scenario_id": s.get("scenario_id", key),
                        "title": s.get("scenario_title", ""),
                        "status": s.get("status", "UNKNOWN"),
                        "evidence": s.get("evidence", []),
                        "details": s.get("details", ""),
                        "recommendation": s.get("recommendation", "")
                    }

                # If engine failed early and returned no scenarios, persist an error scenario for visibility
                if not scenario_details:
                    engine_error = engine_result.get("error") or "Advanced audit engine returned no scenario results."
                    if audit_logger:
                        audit_logger.error(f"Advanced audit engine error: {engine_error}")
                    logger.error(f"Advanced audit engine returned no scenarios for project {project_id}, url {url}: {engine_error}")
                    scenario_details["engine_error"] = {
                        "scenario_id": "engine_error",
                        "title": "Advanced audit engine execution",
                        "status": "ERROR",
                        "evidence": ["Engine returned no scenario results"],
                        "details": engine_error,
                        "recommendation": "Verify Playwright/Chromium installation and site accessibility; see backend logs."
                    }

                report = {
                    "audit_summary": summary,
                    "scenario_details": scenario_details,
                    "recommendations": engine_result.get("recommendations", []),
                    "technical_details": engine_result.get("technical_details", {}),
                    "all_issues": engine_result.get("all_issues", []),  # Include all_issues from comprehensive validator
                    "category_validation": engine_result.get("category_validation", {}),  # Include category validation results
                    "validation_summary": engine_result.get("validation_summary", {})  # Include validation summary
                }

                # Save results to database
                _summary = report.get("audit_summary", {})
                logger.info(
                    "[ANALYTICS_PRESENCE] >>> SAVE_ENGINE_REPORT | project_id=%s session=%s url=%s "
                    "status=%s health=%s total=%s pass=%s fail=%s warn=%s",
                    project_id,
                    audit_session_id,
                    url,
                    _summary.get("overall_status"),
                    _summary.get("overall_health_score"),
                    _summary.get("total_scenarios"),
                    _summary.get("passed_scenarios"),
                    _summary.get("failed_scenarios"),
                    _summary.get("warning_scenarios"),
                )
                audit_id = await self._save_audit_results(
                    project_id=project_id,
                    audit_session_id=audit_session_id,
                    url=url,
                    report=report,
                    audit_logger=audit_logger
                )

                audit_logger.audit_complete(
                    health_score=summary["overall_health_score"],
                    total_scenarios=summary["total_scenarios"],
                    passed=summary["passed_scenarios"],
                    failed=summary["failed_scenarios"],
                    warnings=summary["warning_scenarios"]
                )

                return {
                    "audit_session_id": audit_session_id,
                    "status": "completed",
                    "message": f"Analytics presence audit completed for {url}",
                    "audit_id": audit_id,
                    "health_score": summary["overall_health_score"],
                    "overall_status": summary["overall_status"]
                }
            except Exception as e:
                # On unexpected engine/runtime errors, respect ENABLE_MOCK_AUDIT flag
                import os
                audit_logger.error(f"Advanced audit engine failed: {e}")
                logger.exception(f"Advanced audit engine failed for project {project_id}, url {url}")
                enable_mock = os.getenv("ENABLE_MOCK_AUDIT", "false").lower() == "true"
                if enable_mock:
                    return await self._create_mock_audit_results(project_id, audit_session_id, url, audit_logger)
                from fastapi import HTTPException
                # Surface the error to the client so we can fix the root cause (e.g., Playwright/Chromium)
                raise HTTPException(status_code=500, detail=f"Advanced audit engine failed: {str(e)}")
            
        except Exception as e:
            audit_logger.error(f"Error running analytics presence audit: {e}")
            logger.error(f"Error running analytics presence audit: {e}")
            raise
    
    async def _save_audit_results(self, project_id: int, audit_session_id: str, url: str, report: Dict[str, Any], audit_logger: AuditLogger = None) -> int:
        """Save audit results to database"""
        
        if audit_logger:
            audit_logger.info("Saving audit results to database")
        
        # Extract summary data
        summary = report.get("audit_summary", {})
        scenarios = report.get("scenario_details", {})
        recommendations = report.get("recommendations", [])
        technical_details = report.get("technical_details", {})
        all_issues = report.get("all_issues", [])
        category_validation = report.get("category_validation", {})
        validation_summary = report.get("validation_summary", {})
        
        # Merge all_issues into evidence_summary for frontend access
        evidence_summary_with_issues = {
            **summary,
            "all_issues": all_issues,
            "category_validation": category_validation,
            "validation_summary": validation_summary
        }
        
        # Also add all_issues to technical_details as a backup
        technical_details_with_issues = {
            **technical_details,
            "all_issues": all_issues
        }
        
        try:
            # Create main audit record
            audit = AnalyticsPresenceAuditDB(
                project_id=project_id,
                audit_session_id=audit_session_id,
                url=url,
                overall_status=summary.get("overall_status", "UNKNOWN"),
                health_score=summary.get("overall_health_score", 0),
                total_scenarios=summary.get("total_scenarios", 0),
                passed_scenarios=summary.get("passed_scenarios", 0),
                failed_scenarios=summary.get("failed_scenarios", 0),
                warning_scenarios=summary.get("warning_scenarios", 0),
                evidence_summary=evidence_summary_with_issues,
                recommendations=recommendations,
                technical_details=technical_details_with_issues
            )
            
            self.db.add(audit)
            self.db.commit()
            self.db.refresh(audit)
            
            if audit_logger:
                audit_logger.success(f"Created audit record with ID: {audit.id}")
            
            # Create scenario records - Only save FAIL and WARN scenarios to DB
            # Note: All scenarios (PASS/FAIL/WARN) are included in report generation above
            # but only FAIL/WARN scenarios are stored in database for UI display
            always_persist_scenarios = {
                # Scroll needs to appear in Excel even when PASS.
                "scroll_depth_tracking",
                "aep_scroll_depth",
            }
            scenario_count = 0
            for scenario_id, scenario_data in scenarios.items():
                status = scenario_data.get("status", "UNKNOWN")
                sid = (scenario_data.get("scenario_id", scenario_id) or "").strip()
                logger.info(
                    "[ANALYTICS_PRESENCE] >>> SCENARIO_EVAL | audit_id=%s key=%s sid=%s status=%s "
                    "will_persist=%s title=%s",
                    audit.id,
                    scenario_id,
                    sid,
                    status,
                    status in ("FAIL", "WARN") or sid in always_persist_scenarios,
                    (scenario_data.get("title") or "")[:80],
                )

                # Only save FAIL and WARN scenarios to database for UI display
                if status in ['FAIL', 'WARN'] or sid in always_persist_scenarios:
                    logger.info(
                        "[ANALYTICS_PRESENCE] >>> SCENARIO_PERSIST | audit_id=%s sid=%s status=%s title=%s",
                        audit.id,
                        sid or scenario_id,
                        status,
                        (scenario_data.get("title") or "")[:80],
                    )
                    scenario = AnalyticsPresenceScenarioDB(
                        audit_id=audit.id,
                        scenario_id=sid or scenario_id,
                        scenario_title=scenario_data.get("title", ""),
                        status=status,
                        evidence=scenario_data.get("evidence", []),
                        details=scenario_data.get("details", ""),
                        recommendation=scenario_data.get("recommendation", "")
                    )
                    self.db.add(scenario)
                    scenario_count += 1
            
            self.db.commit()
            
            if audit_logger:
                audit_logger.success(f"Saved {scenario_count} scenario records")
            
            logger.info(f"Saved audit results to database with ID: {audit.id}")
            return audit.id
            
        except Exception as e:
            if audit_logger:
                audit_logger.error(f"Failed to save audit results: {e}")
            logger.error(f"Failed to save audit results: {e}")
            self.db.rollback()
            raise
    
    async def _create_mock_audit_results(self, project_id: int, audit_session_id: str, url: str, audit_logger: AuditLogger = None) -> Dict[str, Any]:
        """Create mock audit results for testing when the actual audit system is not available"""
        
        if audit_logger:
            audit_logger.info("Creating mock audit results for testing")
        logger.info("Creating mock audit results for testing")
        
        # Mock audit data
        mock_report = {
            "audit_summary": {
                "overall_status": "PASS",
                "overall_health_score": 85,
                "total_scenarios": 7,
                "passed_scenarios": 6,
                "failed_scenarios": 0,
                "warning_scenarios": 1
            },
            "scenario_details": {
                "scenario_1": {
                    "scenario_id": "direct_appmeasurement",
                    "title": "Direct AppMeasurement.js embedded in page",
                    "status": "PASS",
                    "evidence": ["AppMeasurement script found: /scripts/AppMeasurement.js"],
                    "details": "Direct AppMeasurement.js implementation detected",
                    "recommendation": "AppMeasurement is properly implemented"
                },
                "scenario_2": {
                    "scenario_id": "launch_container",
                    "title": "Adobe Launch container via <script> tag",
                    "status": "PASS",
                    "evidence": ["Launch container found: launch-abc123.min.js"],
                    "details": "Adobe Launch container implementation detected",
                    "recommendation": "Launch container is properly implemented"
                },
                "scenario_3": {
                    "scenario_id": "legacy_dtm",
                    "title": "Legacy DTM (Dynamic Tag Manager)",
                    "status": "PASS",
                    "evidence": [],
                    "details": "No legacy DTM detected",
                    "recommendation": "Good - using modern tag management"
                },
                "scenario_4": {
                    "scenario_id": "spa_launch",
                    "title": "Single-page application (SPA) with Launch library",
                    "status": "INFO",
                    "evidence": [],
                    "details": "No SPA framework detected",
                    "recommendation": "Standard multi-page application"
                },
                "scenario_5": {
                    "scenario_id": "multiple_environments",
                    "title": "Multiple container environments (Dev / QA / Prod)",
                    "status": "PASS",
                    "evidence": ["RSID found: prod-rsid-123"],
                    "details": "Single environment detected: prod-rsid-123",
                    "recommendation": "Single environment configuration is correct"
                },
                "scenario_6": {
                    "scenario_id": "edge_network",
                    "title": "Server-side AppMeasurement (Edge Network or Web SDK)",
                    "status": "WARN",
                    "evidence": [],
                    "details": "No Edge Network / Web SDK detected",
                    "recommendation": "Consider implementing AEP Web SDK for modern analytics"
                },
                "scenario_7": {
                    "scenario_id": "meaningful_pagename",
                    "title": "Each page should report a meaningful pageName",
                    "status": "PASS",
                    "evidence": ["pageName found: Home Page"],
                    "details": "Meaningful pageName detected: Home Page",
                    "recommendation": "PageName is properly configured for analytics reporting"
                }
            },
            "recommendations": [
                "Consider implementing AEP Web SDK for modern analytics"
            ],
            "technical_details": {
                "total_network_requests": 45,
                "total_script_tags": 12,
                "analytics_requests": 3
            }
        }
        
        # Save mock results to database
        _mock_summary = mock_report["audit_summary"]
        logger.info(
            "[ANALYTICS_PRESENCE] >>> SAVE_MOCK_REPORT | project_id=%s session=%s url=%s "
            "status=%s health=%s total=%s pass=%s fail=%s warn=%s",
            project_id,
            audit_session_id,
            url,
            _mock_summary.get("overall_status"),
            _mock_summary.get("overall_health_score"),
            _mock_summary.get("total_scenarios"),
            _mock_summary.get("passed_scenarios"),
            _mock_summary.get("failed_scenarios"),
            _mock_summary.get("warning_scenarios"),
        )
        audit_id = await self._save_audit_results(
            project_id=project_id,
            audit_session_id=audit_session_id,
            url=url,
            report=mock_report,
            audit_logger=audit_logger
        )
        
        return {
            "audit_session_id": audit_session_id,
            "status": "completed",
            "message": f"Mock analytics presence audit completed for {url}",
            "audit_id": audit_id,
            "health_score": mock_report["audit_summary"]["overall_health_score"],
            "overall_status": mock_report["audit_summary"]["overall_status"]
        }
    
    def get_audit_by_session_id(self, audit_session_id: str) -> Optional[AnalyticsPresenceAuditDB]:
        """Get audit by session ID"""
        statement = select(AnalyticsPresenceAuditDB).where(
            AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
        )
        return self.db.exec(statement).first()
    
    def get_audits_by_project(self, project_id: int, limit: int = 50, offset: int = 0) -> List[AnalyticsPresenceAuditDB]:
        """Get audits for a specific project"""
        statement = select(AnalyticsPresenceAuditDB).where(
            AnalyticsPresenceAuditDB.project_id == project_id
        ).order_by(AnalyticsPresenceAuditDB.created_date.desc()).offset(offset).limit(limit)
        
        return self.db.exec(statement).all()
    
    def get_audit_scenarios(self, audit_id: int) -> List[AnalyticsPresenceScenarioDB]:
        """Get scenarios for a specific audit"""
        statement = select(AnalyticsPresenceScenarioDB).where(
            AnalyticsPresenceScenarioDB.audit_id == audit_id
        ).order_by(AnalyticsPresenceScenarioDB.id)
        
        return self.db.exec(statement).all()
    
    def get_audit_summary(self) -> Dict[str, Any]:
        """Get summary statistics for all audits"""
        # Get all audits
        audits = self.db.exec(select(AnalyticsPresenceAuditDB)).all()
        
        if not audits:
            return {
                "total_audits": 0,
                "successful_audits": 0,
                "failed_audits": 0,
                "average_health_score": 0,
                "most_common_issues": [],
                "recent_audits": []
            }
        
        # Calculate statistics
        successful_audits = len([a for a in audits if a.overall_status in ['PASS', 'WARN']])
        failed_audits = len([a for a in audits if a.overall_status == 'FAIL'])
        
        # Calculate average health score
        health_scores = [a.health_score for a in audits if a.health_score is not None]
        average_health_score = sum(health_scores) / len(health_scores) if health_scores else 0
        
        # Get most common issues
        failed_scenarios = self.db.exec(
            select(AnalyticsPresenceScenarioDB).where(
                AnalyticsPresenceScenarioDB.status == 'FAIL'
            )
        ).all()
        
        issue_counts = {}
        for scenario in failed_scenarios:
            issue = scenario.scenario_title
            issue_counts[issue] = issue_counts.get(issue, 0) + 1
        
        most_common_issues = sorted(issue_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        most_common_issues = [issue[0] for issue in most_common_issues]
        
        # Get recent audits
        recent_audits = self.db.exec(
            select(AnalyticsPresenceAuditDB).order_by(
                AnalyticsPresenceAuditDB.created_date.desc()
            ).limit(10)
        ).all()
        
        return {
            "total_audits": len(audits),
            "successful_audits": successful_audits,
            "failed_audits": failed_audits,
            "average_health_score": round(average_health_score, 2),
            "most_common_issues": most_common_issues,
            "recent_audits": recent_audits
        }
    
    def delete_audit(self, audit_id: int) -> bool:
        """Delete an audit and all its scenarios"""
        try:
            # Get the audit
            audit = self.db.get(AnalyticsPresenceAuditDB, audit_id)
            if not audit:
                return False
            
            # Delete all scenarios first
            scenarios = self.get_audit_scenarios(audit_id)
            for scenario in scenarios:
                self.db.delete(scenario)
            
            # Delete the audit
            self.db.delete(audit)
            self.db.commit()
            
            logger.info(f"Deleted audit {audit_id} and all its scenarios")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting audit {audit_id}: {e}")
            self.db.rollback()
            return False


# Architecture §5 / Step 2.8 — preferred name; old class name kept for callers.
AuditPresence = AnalyticsPresenceService
