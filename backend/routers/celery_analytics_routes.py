"""
Celery-based Analytics Audit Routes
FastAPI routes that use Celery for asynchronous audit processing
"""

from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from sqlmodel import Session, select
from typing import Dict, List, Any, Optional
from pydantic import BaseModel
import uuid
import logging
import time

from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB, ProjectDB, get_db
from services.celery_tasks import (
    run_analytics_audit,
    run_comprehensive_audit,
    run_page_analysis,
    run_scenario_validation,
    batch_audit,
    get_task_status
)
from celery_config import celery_app

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/api/celery-analytics", tags=["Celery Analytics"])

# Request/Response models
class CeleryAuditRequest(BaseModel):
    project_id: int
    url: str
    audit_depth: str = "single"
    user_id: Optional[int] = None

class CeleryBatchAuditRequest(BaseModel):
    project_id: int
    urls: List[str]
    audit_depth: str = "single"
    user_id: Optional[int] = None

class CeleryPageAnalysisRequest(BaseModel):
    url: str
    analysis_type: str = "full"

class CeleryScenarioValidationRequest(BaseModel):
    audit_id: int
    scenarios: List[Dict[str, Any]]

class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    progress_percentage: int
    current_activity: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

# Celery-based audit endpoints
@router.post("/audit/run")
async def run_celery_audit(
    request: CeleryAuditRequest,
    db: Session = Depends(get_db)
):
    """
    Start an analytics audit using Celery for asynchronous processing
    """
    try:
        # Verify project exists
        project = db.get(ProjectDB, request.project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {request.project_id} not found")
        
        # Generate stable audit session id for this run
        audit_session_id = f"audit_{uuid.uuid4()}"
        
        # Start Celery task with explicit audit_session_id
        task = run_analytics_audit.delay(
            project_id=request.project_id,
            url=request.url,
            audit_depth=request.audit_depth,
            user_id=request.user_id,
            audit_session_id=audit_session_id,
        )
        
        logger.info(f"Started Celery audit task {task.id} for URL: {request.url}")
        
        return {
            "status": "success",
            "message": "Audit started successfully",
            "task_id": task.id,
            "audit_session_id": audit_session_id,
            "estimated_completion_time": "2-5 minutes"
        }
        
    except Exception as e:
        logger.error(f"Error starting Celery audit: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to start audit: {str(e)}")

@router.post("/audit/batch")
async def run_celery_batch_audit(
    request: CeleryBatchAuditRequest,
    db: Session = Depends(get_db)
):
    """
    Start batch audits for multiple URLs using Celery
    """
    try:
        # Verify project exists
        project = db.get(ProjectDB, request.project_id)
        if not project:
            raise HTTPException(status_code=404, detail=f"Project with ID {request.project_id} not found")
        
        if len(request.urls) > 10:
            raise HTTPException(status_code=400, detail="Maximum 10 URLs allowed per batch")
        
        # Start Celery batch task
        task = batch_audit.delay(
            project_id=request.project_id,
            urls=request.urls,
            audit_depth=request.audit_depth
        )
        
        logger.info(f"Started Celery batch audit task {task.id} for {len(request.urls)} URLs")
        
        return {
            "status": "success",
            "message": f"Batch audit started for {len(request.urls)} URLs",
            "task_id": task.id,
            "total_urls": len(request.urls),
            "estimated_completion_time": f"{len(request.urls) * 2}-{len(request.urls) * 5} minutes"
        }
        
    except Exception as e:
        logger.error(f"Error starting Celery batch audit: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to start batch audit: {str(e)}")

@router.post("/analysis/page")
async def run_celery_page_analysis(
    request: CeleryPageAnalysisRequest
):
    """
    Start page analysis using Celery
    """
    try:
        # Start Celery task
        task = run_page_analysis.delay(
            url=request.url,
            analysis_type=request.analysis_type
        )
        
        logger.info(f"Started Celery page analysis task {task.id} for URL: {request.url}")
        
        return {
            "status": "success",
            "message": "Page analysis started successfully",
            "task_id": task.id,
            "estimated_completion_time": "1-2 minutes"
        }
        
    except Exception as e:
        logger.error(f"Error starting Celery page analysis: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to start page analysis: {str(e)}")

@router.post("/validation/scenarios")
async def run_celery_scenario_validation(
    request: CeleryScenarioValidationRequest,
    db: Session = Depends(get_db)
):
    """
    Start scenario validation using Celery
    """
    try:
        # Verify audit exists
        audit = db.get(AnalyticsPresenceAuditDB, request.audit_id)
        if not audit:
            raise HTTPException(status_code=404, detail=f"Audit with ID {request.audit_id} not found")
        
        # Start Celery task
        task = run_scenario_validation.delay(
            audit_id=request.audit_id,
            scenarios=request.scenarios
        )
        
        logger.info(f"Started Celery scenario validation task {task.id} for audit {request.audit_id}")
        
        return {
            "status": "success",
            "message": "Scenario validation started successfully",
            "task_id": task.id,
            "estimated_completion_time": "1-3 minutes"
        }
        
    except Exception as e:
        logger.error(f"Error starting Celery scenario validation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to start scenario validation: {str(e)}")

@router.get("/task/{task_id}/status")
async def get_celery_task_status(task_id: str):
    """
    Get the status of a Celery task
    """
    try:
        status = get_task_status.delay(task_id).get(timeout=5)
        
        return TaskStatusResponse(
            task_id=task_id,
            status=status.get('status', 'UNKNOWN'),
            progress_percentage=status.get('progress_percentage', 0),
            current_activity=status.get('current_activity', 'Processing'),
            result=status.get('result'),
            error=status.get('error')
        )
        
    except Exception as e:
        logger.error(f"Error getting task status for {task_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get task status: {str(e)}")

@router.get("/task/{task_id}/result")
async def get_celery_task_result(task_id: str):
    """
    Get the result of a completed Celery task
    """
    try:
        task = celery_app.AsyncResult(task_id)
        
        if task.state == 'PENDING':
            raise HTTPException(status_code=202, detail="Task is still pending")
        elif task.state == 'PROGRESS':
            raise HTTPException(status_code=202, detail="Task is still in progress")
        elif task.state == 'SUCCESS':
            return {
                "status": "success",
                "task_id": task_id,
                "result": task.result
            }
        elif task.state == 'FAILURE':
            return {
                "status": "failed",
                "task_id": task_id,
                "error": str(task.info)
            }
        else:
            raise HTTPException(status_code=500, detail=f"Unknown task state: {task.state}")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting task result for {task_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get task result: {str(e)}")

@router.get("/audit/{audit_session_id}")
async def get_celery_audit_by_session(
    audit_session_id: str,
    db: Session = Depends(get_db)
):
    """
    Get audit results by session ID (works with Celery-generated session IDs)
    """
    try:
        # Query audit by session ID
        statement = select(AnalyticsPresenceAuditDB).where(
            AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
        )
        audit = db.exec(statement).first()
        
        if not audit:
            raise HTTPException(status_code=404, detail=f"Audit with session ID {audit_session_id} not found")
        
        # Get scenarios
        scenarios_statement = select(AnalyticsPresenceScenarioDB).where(
            AnalyticsPresenceScenarioDB.audit_id == audit.id
        )
        scenarios = db.exec(scenarios_statement).all()
        
        return {
            "id": audit.id,
            "project_id": audit.project_id,
            "url": audit.url,
            "audit_session_id": audit.audit_session_id,
            "status": audit.status,
            "health_score": audit.health_score,
            "total_scenarios": audit.total_scenarios,
            "passed_scenarios": audit.passed_scenarios,
            "failed_scenarios": audit.failed_scenarios,
            "warning_scenarios": audit.warning_scenarios,
            "evidence_summary": audit.evidence_summary,
            "recommendations": audit.recommendations,
            "technical_details": audit.technical_details,
            "all_issues": audit.all_issues,
            "category_validation": audit.category_validation,
            "validation_summary": audit.validation_summary,
            "status_label": audit.status_label,
            "status_description": audit.status_description,
            "created_date": audit.created_date,
            "completed_date": audit.completed_date,
            "scenarios": [
                {
                    "id": scenario.id,
                    "scenario_id": scenario.scenario_id,
                    "scenario_title": scenario.scenario_title,
                    "status": scenario.status,
                    "details": scenario.details,
                    "evidence": scenario.evidence,
                    "recommendation": scenario.recommendation,
                    "created_date": scenario.created_date
                }
                for scenario in scenarios
            ]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting audit by session ID {audit_session_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get audit: {str(e)}")

@router.get("/audit/{audit_id}/scenarios")
async def get_celery_audit_scenarios(
    audit_id: int,
    db: Session = Depends(get_db)
):
    """
    Get scenarios for a specific audit
    """
    try:
        # Verify audit exists
        audit = db.get(AnalyticsPresenceAuditDB, audit_id)
        if not audit:
            raise HTTPException(status_code=404, detail=f"Audit with ID {audit_id} not found")
        
        # Get scenarios
        scenarios_statement = select(AnalyticsPresenceScenarioDB).where(
            AnalyticsPresenceScenarioDB.audit_id == audit_id
        )
        scenarios = db.exec(scenarios_statement).all()
        
        return [
            {
                "id": scenario.id,
                "scenario_id": scenario.scenario_id,
                "scenario_title": scenario.scenario_title,
                "status": scenario.status,
                "details": scenario.details,
                "evidence": scenario.evidence,
                "recommendation": scenario.recommendation,
                "created_date": scenario.created_date
            }
            for scenario in scenarios
        ]
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting scenarios for audit {audit_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get scenarios: {str(e)}")

@router.get("/worker/status")
async def get_celery_worker_status():
    """
    Get Celery worker status and statistics
    """
    try:
        # Get active tasks
        active_tasks = celery_app.control.inspect().active()
        
        # Get scheduled tasks
        scheduled_tasks = celery_app.control.inspect().scheduled()
        
        # Get worker stats
        stats = celery_app.control.inspect().stats()
        
        return {
            "status": "success",
            "active_tasks": active_tasks,
            "scheduled_tasks": scheduled_tasks,
            "worker_stats": stats,
            "total_workers": len(stats) if stats else 0
        }
        
    except Exception as e:
        logger.error(f"Error getting Celery worker status: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get worker status: {str(e)}")

@router.post("/worker/purge")
async def purge_celery_tasks():
    """
    Purge all pending Celery tasks
    """
    try:
        # Purge all queues
        celery_app.control.purge()
        
        return {
            "status": "success",
            "message": "All pending tasks have been purged"
        }
        
    except Exception as e:
        logger.error(f"Error purging Celery tasks: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to purge tasks: {str(e)}")
