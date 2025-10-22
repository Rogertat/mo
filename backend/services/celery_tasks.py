"""
Celery Tasks for Quantix Analytics Audit System
"""

import asyncio
import json
import logging
import time
from typing import Dict, List, Any, Optional
from datetime import datetime

from celery import current_task
from sqlmodel import Session, create_engine

from celery_config import celery_app
from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB, ProjectDB
from services.advanced_analytics_audit_engine import AdvancedAnalyticsAuditEngine
from services.comprehensive_category_validator import ComprehensiveCategoryValidator
from services.audit_logger import AuditLogger

# Database connection - use environment variable or default
import os
from database import engine  # Use the shared engine from database.py for consistency

logger = logging.getLogger(__name__)

@celery_app.task(bind=True, name='services.celery_tasks.run_analytics_audit')
def run_analytics_audit(
    self,
    project_id: int,
    url: str,
    audit_depth: str = "single",
    user_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
):
    """
    Main Celery task for running analytics audit
    """
    task_id = self.request.id
    logger.info(f"Starting analytics audit task {task_id} for URL: {url}")
    
    try:
        # Update task status
        self.update_state(
            state='PROGRESS',
            meta={
                'status': 'Starting audit',
                'progress_percentage': 0,
                'current_activity': 'Initializing audit engine',
                'task_id': task_id
            }
        )
        
        # Update task status to RUNNING immediately
        self.update_state(
            state='PROGRESS',
            meta={
                'status': 'RUNNING',
                'progress_percentage': 5,
                'current_activity': 'Initializing audit engine...',
                'task_id': task_id,
                'audit_session_id': audit_session_id
            }
        )
        
        # Create database session with proper connection management
        from database import get_db_session
        
        with get_db_session() as db:
            # Create or reuse provided audit session id
            audit_session_id = audit_session_id or f"celery_{task_id}_{int(time.time())}"
            
            audit_record = AnalyticsPresenceAuditDB(
                project_id=project_id,
                url=url,
                audit_session_id=audit_session_id,
                status='RUNNING',
                audit_depth=audit_depth,
                created_by=user_id,
                created_date=datetime.utcnow()
            )
            db.add(audit_record)
            # Session will be committed and closed automatically by context manager
            
            # Initialize audit engine
            audit_engine = AdvancedAnalyticsAuditEngine(db)
            
            # Create audit logger with correct audit_session_id and project_id
            audit_logger = AuditLogger(
                audit_session_id=audit_session_id,
                project_id=project_id,
                task_id=task_id
            )
            # Ensure an audit session log row exists for WS auth and realtime updates
            audit_logger.start_audit(url, project_id)
            
            # Update progress - Database setup complete
            self.update_state(
                state='PROGRESS',
                meta={
                    'status': 'RUNNING',
                    'progress_percentage': 15,
                    'current_activity': 'Database setup complete, starting browser...',
                    'task_id': task_id,
                    'audit_session_id': audit_session_id
                }
            )
            
            # Run audit asynchronously
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                # Update progress - Starting audit
                self.update_state(
                    state='PROGRESS',
                    meta={
                        'status': 'RUNNING',
                        'progress_percentage': 25,
                        'current_activity': 'Starting comprehensive audit...',
                        'task_id': task_id,
                        'audit_session_id': audit_session_id
                    }
                )
                
                # Run comprehensive audit
                audit_results = loop.run_until_complete(
                    audit_engine.run_comprehensive_audit(
                        project_id=project_id,
                        url=url,
                        audit_logger=audit_logger,
                        audit_depth=audit_depth
                    )
                )
                
                # Update progress - Audit complete, saving results
                self.update_state(
                    state='PROGRESS',
                    meta={
                        'status': 'RUNNING',
                        'progress_percentage': 90,
                        'current_activity': 'Audit complete, saving results...',
                        'task_id': task_id,
                        'audit_session_id': audit_session_id
                    }
                )
                
                # Update audit record with results - only use fields that exist in the model
                audit_record.overall_status = audit_results.get('overall_status', 'COMPLETED')
                audit_record.health_score = audit_results.get('health_score', 0)
                audit_record.total_scenarios = audit_results.get('total_scenarios', 0)
                audit_record.passed_scenarios = audit_results.get('passed_scenarios', 0)
                audit_record.failed_scenarios = audit_results.get('failed_scenarios', 0)
                audit_record.warning_scenarios = audit_results.get('warning_scenarios', 0)
                audit_record.evidence_summary = audit_results.get('evidence_summary', {})
                audit_record.recommendations = audit_results.get('recommendations', [])
                
                # Store additional data in technical_details since these fields don't exist in the model
                technical_details = audit_results.get('technical_details', {})
                technical_details.update({
                    'scenario_results': audit_results.get('scenario_results', []),
                    'all_issues': audit_results.get('all_issues', []),
                    'category_validation': audit_results.get('category_validation', {}),
                    'validation_summary': audit_results.get('validation_summary', {}),
                    'status_label': audit_results.get('status_label', 'Unknown'),
                    'status_description': audit_results.get('status_description', ''),
                    'completed_date': datetime.utcnow().isoformat()
                })
                audit_record.technical_details = technical_details
                
                db.commit()
                
                # Delete existing scenarios for this audit to replace data instead of creating new entries
                db.query(AnalyticsPresenceScenarioDB).filter(
                    AnalyticsPresenceScenarioDB.audit_id == audit_record.id
                ).delete()
                db.commit()
                
                # Save individual scenarios with proper truncation
                for scenario_data in audit_results.get('scenario_results', []):
                    # Truncate fields to fit database constraints
                    details = scenario_data.get('details', '')
                    recommendation = scenario_data.get('recommendation', '')
                    evidence = scenario_data.get('evidence', [])
                    
                    # Truncate details and recommendation to 1000 characters
                    if len(details) > 1000:
                        details = details[:997] + "..."
                    if len(recommendation) > 1000:
                        recommendation = recommendation[:997] + "..."
                    
                    # Truncate evidence items if they're too long
                    truncated_evidence = []
                    for item in evidence:
                        if isinstance(item, str) and len(item) > 2000:
                            truncated_evidence.append(item[:1997] + "...")
                        else:
                            truncated_evidence.append(item)
                    
                    scenario_record = AnalyticsPresenceScenarioDB(
                        audit_id=audit_record.id,
                        scenario_id=scenario_data.get('scenario_id', ''),
                        scenario_title=scenario_data.get('scenario_title', ''),
                        status=scenario_data.get('status', 'UNKNOWN'),
                        details=details,
                        evidence=truncated_evidence,
                        recommendation=recommendation,
                        created_date=datetime.utcnow()
                    )
                    db.add(scenario_record)
                
                db.commit()
                
                # Update final status - Task completed
                self.update_state(
                    state='SUCCESS',
                    meta={
                        'status': 'COMPLETED',
                        'progress_percentage': 100,
                        'current_activity': 'Audit completed successfully',
                        'task_id': task_id,
                        'audit_session_id': audit_session_id,
                        'audit_id': audit_record.id,
                        'health_score': audit_record.health_score
                    }
                )
                
                logger.info(f"Audit task {task_id} completed successfully")
                
                return {
                    'status': 'SUCCESS',
                    'audit_id': audit_record.id,
                    'audit_session_id': audit_session_id,
                    'health_score': audit_record.health_score,
                    'overall_status': audit_record.status,
                    'total_scenarios': audit_record.total_scenarios,
                    'passed_scenarios': audit_record.passed_scenarios,
                    'failed_scenarios': audit_record.failed_scenarios,
                    'warning_scenarios': audit_record.warning_scenarios,
                    'task_id': task_id
                }
                
            finally:
                loop.close()
                
    except Exception as e:
        logger.error(f"Audit task {task_id} failed: {str(e)}")
        
        # Update audit record with error
        try:
            with Session(engine) as db:
                audit_record = db.query(AnalyticsPresenceAuditDB).filter(
                    AnalyticsPresenceAuditDB.audit_session_id == audit_session_id
                ).first()
                
                if audit_record:
                    audit_record.overall_status = 'FAILED'
                    # Note: error_message and completed_date fields don't exist in the model
                    # We'll store error info in technical_details instead
                    if not audit_record.technical_details:
                        audit_record.technical_details = {}
                    audit_record.technical_details['error_message'] = str(e)
                    audit_record.technical_details['error_timestamp'] = datetime.utcnow().isoformat()
                    db.commit()
        except Exception as db_error:
            logger.error(f"Failed to update audit record with error: {db_error}")
        
        # Re-raise the exception
        self.update_state(
            state='FAILURE',
            meta={
                'status': 'FAILED',
                'error': str(e),
                'task_id': task_id
            }
        )
        raise

@celery_app.task(bind=True, name='services.celery_tasks.run_comprehensive_audit')
def run_comprehensive_audit(self, audit_id: int, url: str, audit_depth: str = "single"):
    """
    Celery task for running comprehensive audit with detailed analysis
    """
    task_id = self.request.id
    logger.info(f"Starting comprehensive audit task {task_id} for audit ID: {audit_id}")
    
    try:
        with Session(engine) as db:
            # Get audit record
            audit_record = db.query(AnalyticsPresenceAuditDB).filter(
                AnalyticsPresenceAuditDB.id == audit_id
            ).first()
            
            if not audit_record:
                raise ValueError(f"Audit record with ID {audit_id} not found")
            
            # Update status
            audit_record.status = 'RUNNING'
            db.commit()
            
            # Initialize audit engine
            audit_engine = AdvancedAnalyticsAuditEngine(db)
            
            # Create audit logger with the existing audit session and project
            audit_logger = AuditLogger(
                audit_session_id=audit_record.audit_session_id,
                project_id=audit_record.project_id,
                task_id=task_id
            )
            # Ensure an audit session log row exists for WS auth and realtime updates
            audit_logger.start_audit(url, audit_record.project_id)
            
            # Run audit asynchronously
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                audit_results = loop.run_until_complete(
                    audit_engine.run_comprehensive_audit(
                        project_id=audit_record.project_id,
                        url=url,
                        audit_logger=audit_logger,
                        audit_depth=audit_depth
                    )
                )
                
                # Update audit record
                audit_record.status = audit_results.get('overall_status', 'COMPLETED')
                audit_record.health_score = audit_results.get('health_score', 0)
                audit_record.evidence_summary = audit_results.get('evidence_summary', {})
                audit_record.completed_date = datetime.utcnow()
                
                db.commit()
                
                return {
                    'status': 'SUCCESS',
                    'audit_id': audit_id,
                    'health_score': audit_record.health_score,
                    'overall_status': audit_record.status
                }
                
            finally:
                loop.close()
                
    except Exception as e:
        logger.error(f"Comprehensive audit task {task_id} failed: {str(e)}")
        raise

@celery_app.task(bind=True, name='services.celery_tasks.run_page_analysis')
def run_page_analysis(self, url: str, analysis_type: str = "full"):
    """
    Celery task for running page analysis
    """
    task_id = self.request.id
    logger.info(f"Starting page analysis task {task_id} for URL: {url}")
    
    try:
        # This can be used for parallel page analysis
        # Implementation depends on specific analysis requirements
        
        self.update_state(
            state='PROGRESS',
            meta={
                'status': 'Analyzing page',
                'progress_percentage': 50,
                'current_activity': f'Running {analysis_type} analysis'
            }
        )
        
        # Simulate analysis work
        time.sleep(2)
        
        return {
            'status': 'SUCCESS',
            'url': url,
            'analysis_type': analysis_type,
            'results': {'analysis_completed': True}
        }
        
    except Exception as e:
        logger.error(f"Page analysis task {task_id} failed: {str(e)}")
        raise

@celery_app.task(bind=True, name='services.celery_tasks.run_scenario_validation')
def run_scenario_validation(self, audit_id: int, scenarios: List[Dict]):
    """
    Celery task for running scenario validation
    """
    task_id = self.request.id
    logger.info(f"Starting scenario validation task {task_id} for audit ID: {audit_id}")
    
    try:
        with Session(engine) as db:
            # Get audit record
            audit_record = db.query(AnalyticsPresenceAuditDB).filter(
                AnalyticsPresenceAuditDB.id == audit_id
            ).first()
            
            if not audit_record:
                raise ValueError(f"Audit record with ID {audit_id} not found")
            
            # Initialize validator
            validator = ComprehensiveCategoryValidator()
            
            # Run validation for each scenario
            validation_results = []
            for i, scenario in enumerate(scenarios):
                self.update_state(
                    state='PROGRESS',
                    meta={
                        'status': 'Validating scenarios',
                        'progress_percentage': int((i / len(scenarios)) * 100),
                        'current_activity': f'Validating scenario {i+1}/{len(scenarios)}'
                    }
                )
                
                # Run validation
                result = validator.validate_scenario(scenario)
                validation_results.append(result)
            
            return {
                'status': 'SUCCESS',
                'audit_id': audit_id,
                'validation_results': validation_results
            }
            
    except Exception as e:
        logger.error(f"Scenario validation task {task_id} failed: {str(e)}")
        raise

@celery_app.task(bind=True, name='services.celery_tasks.batch_audit')
def batch_audit(self, project_id: int, urls: List[str], audit_depth: str = "single"):
    """
    Celery task for running batch audits on multiple URLs
    """
    task_id = self.request.id
    logger.info(f"Starting batch audit task {task_id} for {len(urls)} URLs")
    
    try:
        results = []
        
        for i, url in enumerate(urls):
            self.update_state(
                state='PROGRESS',
                meta={
                    'status': 'Running batch audit',
                    'progress_percentage': int((i / len(urls)) * 100),
                    'current_activity': f'Processing URL {i+1}/{len(urls)}: {url}'
                }
            )
            
            # Run individual audit
            audit_task = run_analytics_audit.delay(project_id, url, audit_depth)
            results.append({
                'url': url,
                'task_id': audit_task.id,
                'status': 'PENDING'
            })
        
        return {
            'status': 'SUCCESS',
            'batch_task_id': task_id,
            'total_urls': len(urls),
            'results': results
        }
        
    except Exception as e:
        logger.error(f"Batch audit task {task_id} failed: {str(e)}")
        raise

# Task status monitoring
@celery_app.task
def get_task_status(task_id: str):
    """
    Get the status of a Celery task
    """
    try:
        task = celery_app.AsyncResult(task_id)
        
        if task.state == 'PENDING':
            return {
                'status': 'PENDING',
                'progress_percentage': 0,
                'current_activity': 'Task queued'
            }
        elif task.state == 'PROGRESS':
            return {
                'status': 'RUNNING',
                'progress_percentage': task.info.get('progress_percentage', 0),
                'current_activity': task.info.get('current_activity', 'Processing'),
                'meta': task.info
            }
        elif task.state == 'SUCCESS':
            return {
                'status': 'COMPLETED',
                'progress_percentage': 100,
                'current_activity': 'Task completed',
                'result': task.result
            }
        elif task.state == 'FAILURE':
            return {
                'status': 'FAILED',
                'progress_percentage': 0,
                'current_activity': 'Task failed',
                'error': str(task.info)
            }
        else:
            return {
                'status': task.state,
                'progress_percentage': 0,
                'current_activity': f'Task state: {task.state}'
            }
            
    except Exception as e:
        logger.error(f"Error getting task status for {task_id}: {str(e)}")
        return {
            'status': 'ERROR',
            'error': str(e)
        }
