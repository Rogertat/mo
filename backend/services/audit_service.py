#!/usr/bin/env python3
"""
Audit Service - Bridges Quantix V2 Celery system with existing API
Handles project-based audits with real-time tracking
"""

import json
import time
import asyncio
from datetime import datetime
from typing import List, Dict, Optional, Any
from sqlmodel import Session, select
from celery import Celery
from celery.result import AsyncResult

# Import our models and schemas
from models import AuditDB, AuditLogDB, ProjectDB
from schemas import AuditCreate, AuditLogCreate

# Import Quantix V2 components
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'audit_system'))

try:
    from Quantix_Logics_Celery import run_celery_audit, load_expected_rsids
    from Quantix_Logics_Website_Crawler import WebsiteCrawler
    from celery_analytics_worker import app as celery_app
    QUANTIX_V2_AVAILABLE = True
except ImportError as e:
    print(f"Warning: Quantix V2 components not available: {e}")
    QUANTIX_V2_AVAILABLE = False

class AuditService:
    """Service for managing project-based audits with Celery integration"""
    
    def __init__(self, db: Session):
        self.db = db
        self.celery_app = celery_app if QUANTIX_V2_AVAILABLE else None
    
    async def start_project_audit(
        self, 
        project_id: int, 
        audit_type: str = "single_url",
        urls: Optional[List[str]] = None,
        crawl_depth: int = 2,
        max_pages: int = 20,
        proxy_enabled: bool = True,
        max_concurrent: int = 3
    ) -> Dict[str, Any]:
        """
        Start a project-based audit
        
        Args:
            project_id: ID of the project to audit
            audit_type: Type of audit (single_url, full_site, comparison)
            urls: List of URLs to audit (if None, uses project domain)
            crawl_depth: Maximum crawl depth for website auditing
            max_pages: Maximum pages to crawl
            proxy_enabled: Whether to use proxy rotation
            max_concurrent: Maximum concurrent workers
            
        Returns:
            Dict with audit_id and celery_task_id
        """
        if not QUANTIX_V2_AVAILABLE:
            raise Exception("Quantix V2 audit system not available")
        
        # Get project details
        project = self.db.get(ProjectDB, project_id)
        if not project:
            raise Exception(f"Project {project_id} not found")
        
        # Determine URLs to audit
        if not urls:
            if project.project_domain_url:
                urls = [project.project_domain_url]
            else:
                raise Exception("No URLs provided and project has no domain URL")
        
        # Create audit record
        audit_data = AuditCreate(
            project_id=project_id,
            project_name=project.title,
            analytics_tool=project.project_analytics_tool or "Unknown",
            platform=project.project_platform or "Web",
            audit_type=audit_type,
            crawl_depth=crawl_depth,
            pages_crawled=0,
            urls_to_audit=json.dumps(urls),
            proxy_enabled=proxy_enabled,
            max_concurrent=max_concurrent,
            status="starting"
        )
        
        db_audit = AuditDB(**audit_data.dict())
        self.db.add(db_audit)
        self.db.commit()
        self.db.refresh(db_audit)
        
        try:
            if audit_type == "full_site":
                # Use website crawler for full site audit
                task_id = await self._start_full_site_audit(
                    db_audit, urls[0], crawl_depth, max_pages, proxy_enabled
                )
            else:
                # Use Celery for single URL or comparison audit
                task_id = await self._start_celery_audit(
                    db_audit, urls, proxy_enabled, max_concurrent
                )
            
            # Update audit with task ID
            db_audit.celery_task_id = task_id
            db_audit.status = "running"
            self.db.add(db_audit)
            self.db.commit()
            
            return {
                "audit_id": db_audit.id,
                "celery_task_id": task_id,
                "status": "started",
                "message": f"Audit started for project {project.title}"
            }
            
        except Exception as e:
            # Update audit status to failed
            db_audit.status = "failed"
            db_audit.updated_date = datetime.now()
            self.db.add(db_audit)
            self.db.commit()
            raise Exception(f"Failed to start audit: {str(e)}")
    
    async def _start_full_site_audit(
        self, 
        db_audit: AuditDB, 
        start_url: str, 
        crawl_depth: int, 
        max_pages: int, 
        proxy_enabled: bool
    ) -> str:
        """Start a full site crawl audit"""
        # For now, we'll use a simple task ID
        # In production, you'd want to integrate with Celery properly
        task_id = f"full_site_audit_{db_audit.id}_{int(time.time())}"
        
        # Start the crawl in a background task
        asyncio.create_task(self._run_full_site_crawl(
            db_audit, start_url, crawl_depth, max_pages, proxy_enabled
        ))
        
        return task_id
    
    async def _start_celery_audit(
        self, 
        db_audit: AuditDB, 
        urls: List[str], 
        proxy_enabled: bool, 
        max_concurrent: int
    ) -> str:
        """Start a Celery-based audit"""
        # Load expected RSID mapping (empty for now)
        expected_map = {}
        
        # Start Celery batch task
        from celery_analytics_worker import batch_analyze_urls_task
        
        batch_task = batch_analyze_urls_task.delay(
            urls=urls,
            expected_rsid_map=expected_map,
            enable_proxy_rotation=proxy_enabled,
            max_concurrent=max_concurrent
        )
        
        return batch_task.id
    
    async def _run_full_site_crawl(
        self, 
        db_audit: AuditDB, 
        start_url: str, 
        crawl_depth: int, 
        max_pages: int, 
        proxy_enabled: bool
    ):
        """Run full site crawl in background"""
        try:
            from playwright.sync_api import sync_playwright
            
            # Update status
            db_audit.status = "crawling"
            self.db.add(db_audit)
            self.db.commit()
            
            # Create crawler
            crawler = WebsiteCrawler(start_url, max_pages, crawl_depth)
            
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                
                # Run crawl
                results = crawler.crawl_website(
                    browser, 
                    {},  # Empty expected RSID map
                    enable_proxy_rotation=proxy_enabled
                )
                
                browser.close()
            
            # Process results
            await self._process_crawl_results(db_audit, results)
            
        except Exception as e:
            # Update audit status to failed
            db_audit.status = "failed"
            db_audit.updated_date = datetime.now()
            self.db.add(db_audit)
            self.db.commit()
            print(f"Full site crawl failed: {e}")
    
    async def _process_crawl_results(self, db_audit: AuditDB, results: List[Dict]):
        """Process crawl results and create audit logs"""
        try:
            total_score = 0
            pages_analyzed = 0
            
            for result in results:
                # Create audit log for each page
                audit_log_data = AuditLogCreate(
                    project_id=db_audit.project_id,
                    project_name=db_audit.project_name,
                    audit_id=db_audit.id,
                    url_analyzed=result.get("url", ""),
                    tag_detected=self._extract_tags(result),
                    issues_found=self._extract_issues(result),
                    score=self._calculate_score(result),
                    full_analysis=result,
                    analysis_duration=0.0  # Could be calculated from result
                )
                
                db_audit_log = AuditLogDB(**audit_log_data.dict())
                self.db.add(db_audit_log)
                
                if audit_log_data.score:
                    total_score += audit_log_data.score
                    pages_analyzed += 1
            
            # Update audit with summary
            db_audit.pages_crawled = len(results)
            db_audit.status = "completed"
            db_audit.audit_date = datetime.now()
            db_audit.updated_date = datetime.now()
            
            # Calculate overall tag health
            if pages_analyzed > 0:
                avg_score = total_score / pages_analyzed
                if avg_score >= 80:
                    db_audit.tag_health = "Good"
                elif avg_score >= 60:
                    db_audit.tag_health = "Fair"
                else:
                    db_audit.tag_health = "Poor"
            
            self.db.add(db_audit)
            self.db.commit()
            
        except Exception as e:
            print(f"Error processing crawl results: {e}")
            db_audit.status = "failed"
            db_audit.updated_date = datetime.now()
            self.db.add(db_audit)
            self.db.commit()
    
    def _extract_tags(self, result: Dict) -> str:
        """Extract detected tags from audit result"""
        findings = result.get("findings", [])
        tags = []
        
        for finding in findings:
            if finding.get("status") == "PASS":
                check = finding.get("check", "")
                if "presence" in check.lower():
                    tags.append(check.replace("_presence", ""))
        
        return ", ".join(tags) if tags else "No tags detected"
    
    def _extract_issues(self, result: Dict) -> str:
        """Extract issues from audit result"""
        findings = result.get("findings", [])
        issues = []
        
        for finding in findings:
            if finding.get("status") in ["FAIL", "WARN"]:
                issues.append(finding.get("check", ""))
        
        return ", ".join(issues) if issues else "No issues found"
    
    def _calculate_score(self, result: Dict) -> float:
        """Calculate audit score from result"""
        findings = result.get("findings", [])
        if not findings:
            return 0.0
        
        pass_count = sum(1 for f in findings if f.get("status") == "PASS")
        total_count = len(findings)
        
        return (pass_count / total_count) * 100 if total_count > 0 else 0.0
    
    def _calculate_dashboard_metrics(self, audit_logs: List[AuditLogDB]) -> Dict[str, Any]:
        """Calculate dashboard-specific metrics from audit logs"""
        if not audit_logs:
            return {
                "overall_health_score": 0,
                "issues_by_category": {},
                "performance_metrics": {},
                "tag_integration_status": {},
                "analytics_configuration": {},
                "tag_performance": {},
                "issues_found_summary": [],
                "recommendations": [],
                "page_coverage": {}
            }
        
        # Initialize metrics
        total_issues = 0
        issues_by_category = {}
        tag_counts = {"total": 0, "active": 0, "failed": 0}
        performance_metrics = {"data_quality": 0, "tag_load_speed": 0, "error_rate": 0}
        all_tags = set()
        all_issues = []
        recommendations = []
        
        # Process each audit log
        for log in audit_logs:
            if log.full_analysis:
                analysis = log.full_analysis
                
                # Extract findings and categorize issues
                findings = analysis.get("findings", [])
                for finding in findings:
                    check = finding.get("check", "")
                    status = finding.get("status", "")
                    
                    if status in ["FAIL", "WARN"]:
                        total_issues += 1
                        all_issues.append({
                            "tag": check,
                            "issue": finding.get("message", check),
                            "severity": "High" if status == "FAIL" else "Medium",
                            "page": log.url_analyzed or "Unknown",
                            "status": "Open"
                        })
                        
                        # Categorize issues
                        category = self._categorize_issue(check)
                        issues_by_category[category] = issues_by_category.get(category, 0) + 1
                    
                    elif status == "PASS":
                        # Count active tags
                        if "presence" in check.lower():
                            tag_name = check.replace("_presence", "")
                            all_tags.add(tag_name)
                            tag_counts["active"] += 1
                
                # Extract performance metrics from analysis
                if "performance" in analysis:
                    perf = analysis["performance"]
                    performance_metrics["data_quality"] = max(performance_metrics["data_quality"], perf.get("data_quality", 0))
                    performance_metrics["tag_load_speed"] = max(performance_metrics["tag_load_speed"], perf.get("load_time", 0))
                    performance_metrics["error_rate"] = max(performance_metrics["error_rate"], perf.get("error_rate", 0))
        
        # Calculate overall health score
        total_checks = sum(len(log.full_analysis.get("findings", [])) for log in audit_logs if log.full_analysis)
        passed_checks = sum(
            sum(1 for f in log.full_analysis.get("findings", []) if f.get("status") == "PASS")
            for log in audit_logs if log.full_analysis
        )
        overall_health_score = (passed_checks / total_checks * 100) if total_checks > 0 else 0
        
        # Update tag counts
        tag_counts["total"] = len(all_tags)
        tag_counts["failed"] = max(0, tag_counts["total"] - tag_counts["active"])
        
        # Generate recommendations based on issues
        if issues_by_category.get("Analytics Code", 0) > 0:
            recommendations.append("Fix missing or duplicate analytics tracking codes")
        if issues_by_category.get("Form Tracking", 0) > 0:
            recommendations.append("Implement proper form submission tracking")
        if performance_metrics["tag_load_speed"] > 2.0:
            recommendations.append("Optimize tag loading performance")
        
        return {
            "overall_health_score": round(overall_health_score, 1),
            "issues_by_category": issues_by_category,
            "performance_metrics": {
                "data_quality": round(performance_metrics["data_quality"], 1),
                "tag_load_speed": round(performance_metrics["tag_load_speed"], 1),
                "error_rate": round(performance_metrics["error_rate"], 1)
            },
            "tag_integration_status": tag_counts,
            "analytics_configuration": {
                "analytics_tool": "Adobe Analytics",  # Could be extracted from audit
                "tracking_id": "UA-123456-1",  # Could be extracted from analysis
                "data_layer": "Configured",
                "custom_events": tag_counts["active"]
            },
            "tag_performance": self._calculate_tag_performance(audit_logs),
            "issues_found_summary": all_issues[:10],  # Top 10 issues
            "recommendations": recommendations,
            "page_coverage": {
                "total_pages_scanned": len(audit_logs),
                "pages_with_tags": len([log for log in audit_logs if log.tag_detected and log.tag_detected != "No tags detected"]),
                "coverage_rate": round(len([log for log in audit_logs if log.tag_detected and log.tag_detected != "No tags detected"]) / len(audit_logs) * 100, 1) if audit_logs else 0
            }
        }
    
    def _categorize_issue(self, check: str) -> str:
        """Categorize an issue based on the check name"""
        check_lower = check.lower()
        
        if "analytics" in check_lower or "ga" in check_lower or "gtm" in check_lower:
            return "Analytics Code"
        elif "form" in check_lower:
            return "Form Tracking"
        elif "calculator" in check_lower:
            return "Calculator Tracking"
        elif "login" in check_lower:
            return "Login Page"
        elif "banner" in check_lower or "link" in check_lower:
            return "Internal Banners/Links"
        elif "interaction" in check_lower or "click" in check_lower:
            return "Page Interaction"
        else:
            return "Technical Recommendation"
    
    def _calculate_tag_performance(self, audit_logs: List[AuditLogDB]) -> List[Dict[str, Any]]:
        """Calculate performance metrics for different tags"""
        tag_performance = {}
        
        for log in audit_logs:
            if log.full_analysis:
                findings = log.full_analysis.get("findings", [])
                for finding in findings:
                    check = finding.get("check", "")
                    if "presence" in check.lower():
                        tag_name = check.replace("_presence", "")
                        status = finding.get("status", "")
                        
                        if tag_name not in tag_performance:
                            tag_performance[tag_name] = {"pass": 0, "fail": 0}
                        
                        if status == "PASS":
                            tag_performance[tag_name]["pass"] += 1
                        else:
                            tag_performance[tag_name]["fail"] += 1
        
        # Convert to performance levels
        result = []
        for tag, counts in tag_performance.items():
            total = counts["pass"] + counts["fail"]
            if total > 0:
                success_rate = counts["pass"] / total
                if success_rate >= 0.9:
                    performance = "Excellent"
                elif success_rate >= 0.7:
                    performance = "Good"
                elif success_rate >= 0.5:
                    performance = "Fair"
                else:
                    performance = "Poor"
                
                result.append({
                    "tag": tag,
                    "performance": performance,
                    "success_rate": round(success_rate * 100, 1)
                })
        
        return result[:5]  # Top 5 tags
    
    async def get_audit_status(self, audit_id: int) -> Dict[str, Any]:
        """Get real-time audit status"""
        audit = self.db.get(AuditDB, audit_id)
        if not audit:
            raise Exception(f"Audit {audit_id} not found")
        
        status_info = {
            "audit_id": audit.id,
            "project_id": audit.project_id,
            "project_name": audit.project_name,
            "status": audit.status,
            "audit_type": audit.audit_type,
            "pages_crawled": audit.pages_crawled,
            "created_date": audit.created_date.isoformat(),
            "updated_date": audit.updated_date.isoformat() if audit.updated_date else None
        }
        
        # If it's a Celery task, get real-time status
        if audit.celery_task_id and self.celery_app:
            try:
                task_result = AsyncResult(audit.celery_task_id, app=self.celery_app)
                
                if task_result.state == "PENDING":
                    status_info["progress"] = "Waiting to start..."
                elif task_result.state == "PROGRESS":
                    status_info["progress"] = task_result.info.get("status", "In progress...")
                elif task_result.state == "SUCCESS":
                    status_info["progress"] = "Completed"
                    status_info["result"] = task_result.result
                elif task_result.state == "FAILURE":
                    status_info["progress"] = "Failed"
                    status_info["error"] = str(task_result.info)
                
                status_info["celery_state"] = task_result.state
                
            except Exception as e:
                status_info["celery_error"] = str(e)
        
        return status_info
    
    async def get_audit_results(self, audit_id: int) -> Dict[str, Any]:
        """Get detailed audit results with full analysis data for dashboard"""
        audit = self.db.get(AuditDB, audit_id)
        if not audit:
            raise Exception(f"Audit {audit_id} not found")
        
        # Get all audit logs for this audit
        statement = select(AuditLogDB).where(AuditLogDB.audit_id == audit_id)
        audit_logs = self.db.exec(statement).all()
        
        # Calculate dashboard-specific metrics
        dashboard_metrics = self._calculate_dashboard_metrics(audit_logs)
        
        return {
            "audit": {
                "id": audit.id,
                "project_id": audit.project_id,
                "project_name": audit.project_name,
                "status": audit.status,
                "audit_type": audit.audit_type,
                "tag_health": audit.tag_health,
                "pages_crawled": audit.pages_crawled,
                "analytics_tool": audit.analytics_tool,
                "platform": audit.platform,
                "audit_date": audit.audit_date.isoformat() if audit.audit_date else None,
                "created_date": audit.created_date.isoformat(),
                "updated_date": audit.updated_date.isoformat() if audit.updated_date else None
            },
            "audit_logs": [
                {
                    "id": log.id,
                    "url_analyzed": log.url_analyzed,
                    "page_title": log.page_title,
                    "tag_detected": log.tag_detected,
                    "issues_found": log.issues_found,
                    "score": log.score,
                    "analysis_duration": log.analysis_duration,
                    "proxy_used": log.proxy_used,
                    "errors_encountered": log.errors_encountered,
                    "full_analysis": log.full_analysis,  # Include full JSON analysis
                    "created_date": log.created_date.isoformat()
                }
                for log in audit_logs
            ],
            "dashboard_metrics": dashboard_metrics,
            "summary": {
                "total_pages": len(audit_logs),
                "average_score": sum(log.score for log in audit_logs if log.score) / len(audit_logs) if audit_logs else 0,
                "total_issues": sum(1 for log in audit_logs if log.issues_found and log.issues_found != "No issues found")
            }
        }
    
    async def cancel_audit(self, audit_id: int) -> Dict[str, Any]:
        """Cancel a running audit"""
        audit = self.db.get(AuditDB, audit_id)
        if not audit:
            raise Exception(f"Audit {audit_id} not found")
        
        if audit.status not in ["running", "crawling", "starting"]:
            raise Exception(f"Cannot cancel audit in status: {audit.status}")
        
        # Cancel Celery task if exists
        if audit.celery_task_id and self.celery_app:
            try:
                self.celery_app.control.revoke(audit.celery_task_id, terminate=True)
            except Exception as e:
                print(f"Error canceling Celery task: {e}")
        
        # Update audit status
        audit.status = "cancelled"
        audit.updated_date = datetime.now()
        self.db.add(audit)
        self.db.commit()
        
        return {
            "audit_id": audit_id,
            "status": "cancelled",
            "message": "Audit cancelled successfully"
        }
