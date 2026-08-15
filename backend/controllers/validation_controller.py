"""
Validation API Endpoints for XRapper Analytics
Contains all validation-related FastAPI endpoints
"""

import logging
from fastapi import APIRouter, Depends, HTTPException

logger = logging.getLogger(__name__)
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import json
import os
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from models.base import utc_now

# Ensure validation endpoints see backend/.env consistently (dev + prod)
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
_ENV_PATH = _BACKEND_ROOT / ".env"
if _ENV_PATH.exists():
    load_dotenv(dotenv_path=_ENV_PATH)
else:
    # Fallback to default dotenv discovery (current working directory)
    load_dotenv()

try:
    from db.engine import get_db
except Exception:
    get_db = None  # type: ignore[assignment]

from middleware.jwt_auth import get_current_user
from models import UserDB
from core.governance.deploy_authz import deny_viewer_write
from core.validate.orchestrator import log_capture
from core.validate.sync_run import (
    ERROR_LOG_FILENAME,
    SERVICE_NAME,
    SUMMARY_REPORT_FILENAME,
    ValidateOrchestrator,
    _analytics_tool_to_validation_type,
    _fetch_project_analytics_tool,
    normalize_website_url,
)

# Create router
router = APIRouter(prefix="/api/validation", tags=["🔍 Analytics Validation"])

# Request/Response Models
class ValidationRequest(BaseModel):
    project_id: Optional[int] = None
    website_url: Optional[str] = None
    headless: Optional[bool] = False  # Default visible browser; set True for headless
    validation_type: Optional[str] = None  # "adobe" | "gtm" - default adobe for backward compat

class ValidationResponse(BaseModel):
    events: List[Dict[str, Any]]
    project_title: str
    project_domain_url: Optional[str]
    validation_summary: Dict[str, Any]

class LogsResponse(BaseModel):
    status: str
    total_logs: int
    logs: List[str]

@router.get("/health")
async def validation_health():
    """Health check for validation service"""
    try:
        # Test if core services can be imported (preferred + legacy names)
        from core.validate.orchestrator import (
            AsyncDataLayerService,
            ContractChecker,
            DataLayerChecker,
            ExactValidationService,
            log_capture,
        )
        from core.platform.gtm.data_layer import GtmDataLayerReader, GtmDataLayerService
        from core.platform.gtm.proof_driver import GtmValidationService

        assert ContractChecker is ExactValidationService
        assert DataLayerChecker is AsyncDataLayerService
        assert GtmDataLayerReader is GtmDataLayerService

        # Read-only: health runs while validate-sync may be active; never clear the live buffer.
        log_line_count = len(log_capture.get_logs())
        logger.debug("validation health ok, log buffer lines=%s", log_line_count)

        return {
            "status": "healthy",
            "service": SERVICE_NAME,
            "timestamp": utc_now().isoformat(),
            "services": {
                "AsyncDataLayerService": "available",
                "ExactValidationService": "available",
                "ContractChecker": "available",
                "DataLayerChecker": "available",
                "GtmDataLayerService": "available",
                "GtmDataLayerReader": "available",
                "GtmValidationService": "available",
                "log_capture": "working"
            },
            "log_buffer_lines": log_line_count,
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        return {
            "status": "unhealthy",
            "service": SERVICE_NAME, 
            "timestamp": utc_now().isoformat(),
            "error": str(e)
        }


@router.post("/abort")
async def validation_abort_request(
    current_user: UserDB = Depends(get_current_user),
):
    """Cooperative cancel: active validate-sync stops between Playwright pages or after link crawl."""
    deny_viewer_write(current_user)
    active = ValidateOrchestrator().request_cancel()
    return {"status": "abort_requested" if active else "idle", "run_active": active}


@router.post("/validate-sync", response_model=ValidationResponse)
async def validate_synchronous(
    request: ValidationRequest,
    db=Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Synchronous validation that replicates exact main.py behavior
    """
    # Read-only viewers must not launch live browser runs or take the
    # single-flight validation lock (all validate-* endpoints funnel here).
    deny_viewer_write(current_user)
    return await ValidateOrchestrator(db=db, actor=current_user).run_synchronous(
        project_id=request.project_id,
        website_url=request.website_url,
        headless=request.headless,
        validation_type=request.validation_type,
    )


# Helper functions to reduce cognitive complexity
def _is_file_empty_or_invalid(file_path):
    """Check if file is empty or contains invalid data"""
    if not os.path.exists(file_path):
        return True
    if os.path.getsize(file_path) == 0:
        return True
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read().strip()
            if not content:
                return True
            data = json.loads(content)
            # Check if it's an empty object or array
            if isinstance(data, dict) and not data:
                return True
            if isinstance(data, list) and not data:
                return True
            return False
    except (json.JSONDecodeError, IOError, OSError):
        return True

def _check_database_connectivity():
    """Check database connectivity and return status"""
    db_host = os.environ.get("DB_HOST")
    db_password = os.environ.get("DB_PASSWORD")
    db_connected = bool(db_host and db_password)
    
    print(f"DEBUG: DB_HOST = {db_host}")
    print(f"DEBUG: DB_PASSWORD = {'***' if db_password else 'None'}")
    print(f"DEBUG: Database connected: {db_connected}")
    
    return db_connected

def _read_validation_file(file_path, file_type):
    """Read and parse a validation result file"""
    if os.path.exists(file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                print(f"DEBUG: Raw {file_type} file content: {content}")
                data = json.loads(content)
            print(f"DEBUG: Successfully loaded {file_type} data: {data}")
            return data
        except Exception as error:
            print(f"DEBUG: Error reading {file_type} file: {str(error)}")
            return {} if file_type == "error" else []
    else:
        print(f"DEBUG: No {file_type} file found - no validation has been run yet")
        return {} if file_type == "error" else []

def _debug_output_directory(output_dir):
    """Debug output directory contents"""
    if os.path.exists(output_dir):
        files_in_output = os.listdir(output_dir)
        print(f"DEBUG: Files in output directory: {files_in_output}")
        
        # Show file sizes and modification times
        for file in files_in_output:
            file_path = os.path.join(output_dir, file)
            if os.path.isfile(file_path):
                file_size = os.path.getsize(file_path)
                mod_time = os.path.getmtime(file_path)
                from datetime import datetime
                mod_time_str = datetime.fromtimestamp(mod_time).strftime('%Y-%m-%d %H:%M:%S')
                print(f"DEBUG: File {file}: {file_size} bytes, modified: {mod_time_str}")
    else:
        print(f"DEBUG: Output directory does not exist: {output_dir}")

async def _perform_auto_validation(project_id, website_url, db_connected):
    """Perform auto-validation if needed"""
    print("🚀 AUTO-VALIDATION: No results found, running validation automatically...")
    
    try:
        tool = _fetch_project_analytics_tool(project_id)
        vtype = _analytics_tool_to_validation_type(tool)
        logger.info(
            "AUTO-VALIDATION project_id=%s inferred validation_type=%s from analytics_tool=%r",
            project_id,
            vtype,
            tool,
        )
        validation_request = ValidationRequest(
            project_id=project_id,
            website_url=website_url,
            headless=False,
            validation_type=vtype,
        )

        from db.engine import get_db_session

        with get_db_session() as auto_db:
            await validate_synchronous(validation_request, auto_db, None)
        logger.info("AUTO-VALIDATION: Validation completed successfully")
        
        # Add small delay to ensure files are fully written to disk
        import asyncio
        await asyncio.sleep(0.5)  # 500ms delay to ensure file I/O completion
        
    except HTTPException as he:
        if he.status_code == 409:
            logger.info("AUTO-VALIDATION: Skipped, validation already in progress")
            return None
        raise
    except Exception as validation_error:
        print(f"❌ AUTO-VALIDATION: Validation failed: {validation_error}")
        return {
            "status": "validation_failed",
            "message": f"Auto-validation failed: {str(validation_error)}",
            "results": {
                "summary": [],
                "errors": {}
            },
            "database_connected": db_connected,
            "auto_validation_attempted": True
        }
    return None

@router.get("/results")
async def get_latest_results(
    auto_validate: bool = True,
    project_id: Optional[int] = None,
    website_url: Optional[str] = None
):
    """Get the latest validation results with optional auto-validation.
    
    Pass project_id and website_url from the current validation context
    so auto-validation uses the correct URL (avoids wrong-domain validation).
    """
    _project_id = project_id if project_id is not None else 1
    _website_url = (website_url or "").strip() or "https://xerabank.xerago.com"
    _is_default_url = (
        not website_url or not str(website_url).strip() or
        "xerabank.xerago.com" in (_website_url or "").lower()
    )
    try:
        current_dir = os.getcwd()
        print(f"DEBUG: Current working directory: {current_dir}")
        
        # Check database connectivity
        db_connected = _check_database_connectivity()
        
        # Set up file paths
        summary_path = os.path.join(current_dir, "output", SUMMARY_REPORT_FILENAME)
        error_log_path = os.path.join(current_dir, "output", ERROR_LOG_FILENAME)
        
        print(f"DEBUG: Looking for summary file at: {summary_path}")
        print(f"DEBUG: Summary file exists: {os.path.exists(summary_path)}")
        print(f"DEBUG: Error log file exists: {os.path.exists(error_log_path)}")
        
        need_validation = auto_validate and (
            _is_file_empty_or_invalid(summary_path) or 
            _is_file_empty_or_invalid(error_log_path)
        )
        if need_validation and _is_default_url:
            logger.info("Skipping auto-validation: no explicit website_url from client")
            need_validation = False
        if need_validation:
            validation_error_response = await _perform_auto_validation(
                _project_id, _website_url, db_connected
            )
            if validation_error_response:
                return validation_error_response
        
        # Read the results
        results = {
            "summary": _read_validation_file(summary_path, "summary"),
            "errors": _read_validation_file(error_log_path, "error")
        }
        
        # Debug output directory
        output_dir = os.path.join(current_dir, "output")
        _debug_output_directory(output_dir)
        
        # Check if we have any results
        has_summary = bool(results.get("summary"))
        has_errors = bool(results.get("errors"))
        
        if not has_summary and not has_errors:
            return {
                "summary": [],
                "errors": {}
            }
        
        # Determine status and message
        if not db_connected and (has_summary or has_errors):
            status = "success_with_warning"
            message = "Results loaded from previous validation. Database connection not available for new validations."
        else:
            status = "success"
            message = "Results loaded successfully."
        
        if need_validation:
            message += " (Auto-validation was performed)"
        
        print(f"DEBUG: Final results being returned: {results}")
        
        # Return raw file contents directly without API wrapper
        return {
            "summary": results.get("summary", []),
            "errors": results.get("errors", {})
        }
        
    except Exception as e:
        logging.error(f"Error reading results: {str(e)}")
        print(f"DEBUG: Exception in get_latest_results: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error reading results: {str(e)}")

@router.get("/logs", response_model=LogsResponse)
async def get_logs():
    """Get real-time logs from the validation process"""
    logs = log_capture.get_logs()
    return LogsResponse(
        status="success",
        total_logs=len(logs),
        logs=logs
    )

@router.delete("/logs")
async def clear_logs():
    """Clear all logs"""
    log_capture.clear_logs()
    return {"status": "success", "message": "Logs cleared successfully"}

@router.get("/status")
async def get_validation_status():
    """Get current validation service status"""
    return {
        "service": SERVICE_NAME,
        "status": "active",
        "validation_in_progress": ValidateOrchestrator().is_run_active(),
        "features": {
            "sync_validation": True,
            "headless_mode": True,
            "real_time_logs": True,
            "adobe_analytics": True,
            "gtm_analytics": True,
            "form_validation": True,
            "button_interaction": True
        },
        "endpoints": {
            "validate": "/api/validation/validate-sync",
            "abort": "/api/validation/abort",
            "results": "/api/validation/results",
            "logs": "/api/validation/logs",
            "status": "/api/validation/status",
        },
        "output_files": [f"output/{SUMMARY_REPORT_FILENAME}", f"output/{ERROR_LOG_FILENAME}"],
        "timestamp": utc_now().isoformat()
    }

@router.post("/validate-custom")
async def validate_custom_config(
    project_id: int,
    website_url: str,
    headless: bool = False,
    validation_type: str = "adobe",
    db=Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Custom validation with specific parameters.
    validation_type: "adobe" | "gtm"
    """
    request = ValidationRequest(
        project_id=project_id,
        website_url=normalize_website_url(website_url),
        headless=headless,
        validation_type=validation_type.strip().lower()
    )
    return await validate_synchronous(request, db, current_user)


@router.post("/validate-gtm")
async def validate_gtm(
    request: ValidationRequest,
    db=Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """GTM/GA4 validation; same JSON body as validate-sync (client sends POST body, not query)."""
    url = normalize_website_url(request.website_url) if request.website_url else None
    merged = ValidationRequest(
        project_id=request.project_id,
        website_url=url,
        headless=request.headless if request.headless is not None else False,
        validation_type="gtm",
    )
    logger.info("validate-gtm: project_id=%s website_url=%s", merged.project_id, merged.website_url)
    return await validate_synchronous(merged, db, current_user)

@router.get("/download/{filename}")
async def download_file(filename: str):
    """Download result files"""
    from fastapi.responses import FileResponse
    import os
    
    allowed_files = [SUMMARY_REPORT_FILENAME, ERROR_LOG_FILENAME]
    
    if filename not in allowed_files:
        raise HTTPException(status_code=400, detail="File not allowed")
    
    # Use absolute path
    current_dir = os.getcwd()
    file_path = os.path.join(current_dir, "output", filename)
    
    print(f"DEBUG: Download request for: {filename}")
    print(f"DEBUG: Looking for file at: {file_path}")
    print(f"DEBUG: File exists: {os.path.exists(file_path)}")
    
    if not os.path.exists(file_path):
        # List directory contents for debugging
        output_dir = os.path.join(current_dir, "output")
        if os.path.exists(output_dir):
            files_in_output = os.listdir(output_dir)
            print(f"DEBUG: Files in output directory: {files_in_output}")
        else:
            print(f"DEBUG: Output directory does not exist: {output_dir}")
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(
        path=file_path,
        filename=filename,
        media_type='application/json'
    )

@router.get("/raw/{filename}")
async def get_raw_file_content(filename: str):
    """Get raw file content as JSON response for debugging"""
    import os
    import json
    
    allowed_files = [SUMMARY_REPORT_FILENAME, ERROR_LOG_FILENAME]
    
    if filename not in allowed_files:
        raise HTTPException(status_code=400, detail="File not allowed")
    
    # Use absolute path
    current_dir = os.getcwd()
    file_path = os.path.join(current_dir, "output", filename)
    
    print(f"DEBUG: Raw file request for: {filename}")
    print(f"DEBUG: Looking for file at: {file_path}")
    print(f"DEBUG: File exists: {os.path.exists(file_path)}")
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            raw_content = f.read()
            print(f"DEBUG: Raw file content: {raw_content}")
            
            # Parse and return as JSON
            parsed_data = json.loads(raw_content)
            
            return {
                "filename": filename,
                "raw_content": raw_content,
                "parsed_data": parsed_data,
                "file_size": len(raw_content),
                "content_type": "application/json"
            }
    except Exception as e:
        print(f"DEBUG: Error reading raw file: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error reading file: {str(e)}")

@router.post("/validate-batch")
async def validate_batch(
    urls: List[str],
    project_id: int,
    headless: bool = False,
    validation_type: str = "adobe",
    db=Depends(get_db),
    current_user: UserDB = Depends(get_current_user),
):
    """
    Batch validation for multiple URLs.
    validation_type: "adobe" | "gtm"
    """
    results = []
    vtype = (validation_type or "adobe").strip().lower()
    for url in urls:
        try:
            request = ValidationRequest(
                project_id=project_id,
                website_url=normalize_website_url(url),
                headless=headless,
                validation_type=vtype
            )
            
            result = await validate_synchronous(request, db, current_user)
            results.append({
                "url": url,
                "status": "success",
                "result": result
            })
            
        except Exception as e:
            results.append({
                "url": url,
                "status": "failed",
                "error": str(e)
            })
    
    return {
        "batch_id": f"batch_{int(utc_now().timestamp())}",
        "total_urls": len(urls),
        "results": results,
        "timestamp": utc_now().isoformat()
    }

# Export the router for use in main app
__all__ = ["router"]