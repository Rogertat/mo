"""
Validation API Endpoints for XRapper Analytics
Contains all validation-related FastAPI endpoints
"""

import logging
from fastapi import APIRouter, HTTPException

logger = logging.getLogger(__name__)
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import requests
import json
import os
from datetime import datetime
import pymysql

# Import core services
from core_services import (
    AsyncDataLayerService, 
    ExactValidationService, 
    log_capture
)

# Compound domain suffixes for apex domain detection
_COMPOUND_SUFFIXES = {
    'co.uk', 'com.au', 'co.in', 'com.sg', 'com.hk', 'com.vn', 
    'com.kh', 'com.my', 'co.nz', 'com.ph', 'com.id'
}

def _is_apex_domain(host: str) -> bool:
    """Check if host is an apex domain that needs www prefix"""
    if not host or host.startswith('www.'):
        return False
    
    labels = host.split('.')
    if len(labels) == 2:
        return True
    
    if len(labels) == 3:
        compound = f"{labels[1]}.{labels[2]}"
        return compound in _COMPOUND_SUFFIXES
    
    return False

def _add_www_if_needed(host: str) -> str:
    """Add www prefix to apex domains"""
    if _is_apex_domain(host):
        return f'www.{host}'
    return host

def normalize_website_url(url: str) -> str:
    """
    Normalize website URL to ensure it has proper protocol and format
    - Only allow HTTPS URLs for security
    - Add 'www.' for apex domains for better crawl success
    """
    if not url:
        return url
    url = url.strip().rstrip('/')
    # Check for insecure HTTP protocol and reject it
    # if url.startswith('http://'):
    #     raise ValueError("Insecure URL: Only HTTPS is allowed.")

    from urllib.parse import urlsplit, urlunsplit

    # If URL already has HTTPS, still consider adding www for apex domains (incl. compound suffixes)
    if url.startswith('https://'):
        parts = urlsplit(url)
        host = parts.netloc.lower()
        host = _add_www_if_needed(host)
        return urlunsplit(('https', host, parts.path or '/', parts.query, ''))

    # Add HTTPS protocol if none is specified and add www for apex domains
    candidate = f"https://{url}"
    parts = urlsplit(candidate)
    host = parts.netloc.lower()
    host = _add_www_if_needed(host)
    return urlunsplit(('https', host, parts.path or '/', parts.query, ''))

# Constants
SERVICE_NAME = "XRapper Analytics Validation"
SUMMARY_REPORT_FILENAME = "summary_report.json"
ERROR_LOG_FILENAME = "final_Error_log1.json"

# Create router
router = APIRouter(prefix="/api/validation", tags=["🔍 Analytics Validation"])

# Request/Response Models
class ValidationRequest(BaseModel):
    project_id: Optional[int] = None
    website_url: Optional[str] = None
    headless: Optional[bool] = True  # Default to True (headless), set False to see browser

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
        # Test if core services can be imported
        from core_services import AsyncDataLayerService, ExactValidationService, log_capture
        
        # Test if log_capture is working
        log_capture.clear_logs()
        log_capture.add_log("Health check test log")
        logs = log_capture.get_logs()
        
        return {
            "status": "healthy", 
            "service": SERVICE_NAME,
            "timestamp": datetime.now().isoformat(),
            "services": {
                "AsyncDataLayerService": "available",
                "ExactValidationService": "available",
                "log_capture": "working"
            },
            "test_logs": len(logs)
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        return {
            "status": "unhealthy",
            "service": SERVICE_NAME, 
            "timestamp": datetime.now().isoformat(),
            "error": str(e)
        }

async def _fetch_configuration_from_api() -> tuple[int, str]:
    """Fetch project configuration from API"""
    print("Fetching configuration from API...")
    try:
        response = requests.get("/api/xrapper", timeout=30)
        
        if response.status_code != 200:
            raise HTTPException(status_code=400, detail=f"API returned status {response.status_code}")
            
        xdr_res = response.json()
        
        if not xdr_res or 'project_id' not in xdr_res or 'website_url' not in xdr_res:
            raise HTTPException(status_code=400, detail="API response missing required fields")
            
        project_id = xdr_res['project_id']
        url = normalize_website_url(xdr_res['website_url'])
        
        if not project_id or not url:
            raise HTTPException(status_code=400, detail="Invalid project_id or website_url from API")
            
        print(f"INFO: Website URL: {url}")
        return project_id, url
        
    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch configuration: {str(e)}")

async def _initialize_validation_services(headless_mode: bool) -> tuple:
    """Initialize validation services"""
    try:
        data_layer_service = AsyncDataLayerService(headless=headless_mode, log_capture=log_capture)
        validation_service = ExactValidationService(log_capture=log_capture)
        return data_layer_service, validation_service
    except Exception as service_error:
        logger.error(f"Failed to initialize services: {str(service_error)}")
        raise HTTPException(status_code=500, detail=f"Service initialization failed: {str(service_error)}")

async def _extract_data_layers(data_layer_service, url: str) -> tuple:
    """Extract data layers from website"""
    print("\nRunning Script 1 (data_layer.py)...")
    total_pages, scanned_pages, web_data = await data_layer_service.extract_data_layers(url)
    
    if web_data is None:
        web_data = {}
        
    print(f"INFO: Total pages: {total_pages}")
    print(f"INFO: Scanned pages: {scanned_pages}")
    print(f"INFO: Web data length: {len(str(web_data))} characters")
    return total_pages, scanned_pages, web_data

async def _run_validation_service(validation_service, total_pages: int, scanned_pages: int, web_data: str, project_id: int) -> Dict[str, Any]:
    """Run validation service"""
    print("\nRunning Script 2 (jsonvalidation.py)...")
    validation_results = await validation_service.validate_data(
        total_pages, scanned_pages, web_data, project_id
    )
    
    if validation_results is None:
        raise HTTPException(status_code=500, detail="Validation service returned no results")
    
    print("SUCCESS: Script 2 completed successfully")
    return validation_results

def _fetch_project_data_from_db(project_id: int) -> tuple[str, str, list]:
    """Fetch project data from database"""
    project_title = f"Project {project_id}"
    project_domain_url = None
    events_data = []
    
    try:
        db_host = os.environ.get("DB_HOST", "localhost")
        db_user = os.environ.get("DB_USER", "francis")
        db_password = os.environ.get("DB_PASSWORD", "")
        db_name = os.environ.get("DB_NAME", "acc_xdr")
        
        if not db_password:
            logger.warning("DB_PASSWORD environment variable not set, skipping database fetch")
            raise ValueError("Database password not configured")
        
        connection = pymysql.connect(
            host=db_host,
            user=db_user,
            password=db_password,
            database=db_name,
            connect_timeout=10
        )
        cursor = connection.cursor()
        
        sql_query = "SELECT title, datalayer_json, project_name, project_domain_url FROM acc_xdr.projects WHERE id=%s"
        cursor.execute(sql_query, (project_id,))
        project_row = cursor.fetchone()
        
        if project_row:
            db_title = project_row[0]
            datalayer_json = project_row[1]
            project_name = project_row[2]
            project_domain_url = project_row[3]
            
            if project_name:
                project_title = project_name
            elif db_title:
                project_title = db_title
            else:
                project_title = f"Project {project_id}"
            
            print(f"INFO: Project data - title: {db_title}, name: {project_name}, domain: {project_domain_url}")
            
            if datalayer_json:
                try:
                    parsed_data = json.loads(datalayer_json) if isinstance(datalayer_json, str) else datalayer_json
                    events_data = parsed_data.get("events", [])
                except (json.JSONDecodeError, TypeError) as parse_error:
                    logger.warning(f"Could not parse datalayer_json for project {project_id}: {str(parse_error)}")
                    events_data = []
        
        cursor.close()
        connection.close()
        
    except Exception as db_error:
        logger.warning(f"Could not fetch project data from database: {str(db_error)}")
    
    return project_title, project_domain_url, events_data

def _build_validation_response(
    events_data: list, 
    project_title: str, 
    project_domain_url: str,
    total_pages: int,
    scanned_pages: int,
    failed_pages: int,
    passed_pages: int,
    execution_time: str
) -> Dict[str, Any]:
    """Build validation response"""
    return {
        "events": events_data,
        "project_title": project_title,
        "project_domain_url": project_domain_url,
        "validation_summary": {
            "status": "completed",
            "message": "Validation completed successfully",
            "total_pages": total_pages,
            "scanned_pages": scanned_pages,
            "failed_pages": failed_pages,
            "passed_pages": passed_pages,
            "execution_time": execution_time,
            "results_files": [f"output/{SUMMARY_REPORT_FILENAME}", f"output/{ERROR_LOG_FILENAME}"]
        }
    }

@router.post("/validate-sync", response_model=ValidationResponse)
async def validate_synchronous(request: ValidationRequest):
    """
    Synchronous validation that replicates exact main.py behavior
    """
    start_time = datetime.now()
    
    try:
        log_capture.clear_logs()
        
        # Get configuration
        if not request.project_id and not request.website_url:
            project_id, url = await _fetch_configuration_from_api()
        else:
            project_id = request.project_id
            url = normalize_website_url(request.website_url)
        
        headless_mode = getattr(request, 'headless', True)
        print(f"INFO: Running in {'headless' if headless_mode else 'visible'} mode")
            
        # Initialize services
        data_layer_service, validation_service = await _initialize_validation_services(headless_mode)
        
        # Run data layer extraction
        try:
            total_pages, scanned_pages, web_data = await _extract_data_layers(data_layer_service, url)
        except Exception as extraction_error:
            logger.error(f"Data layer extraction failed: {str(extraction_error)}")
            raise HTTPException(status_code=500, detail=f"Data extraction failed: {str(extraction_error)}")
        
        # Run validation
        try:
            validation_results = await _run_validation_service(
                validation_service, total_pages, scanned_pages, str(web_data), project_id
            )
        except Exception as validation_error:
            logger.error(f"Validation failed: {str(validation_error)}")
            raise HTTPException(status_code=500, detail=f"Validation failed: {str(validation_error)}")
        
        # Calculate results
        end_time = datetime.now()
        execution_time = str(end_time - start_time)
        
        failed_pages = validation_results.get("failed_pages", 0)
        passed_pages = validation_results.get("passed_pages", 0)
        
        print(f"🔍 DEBUG [ENV]: Final validation results: failed_pages={failed_pages}, passed_pages={passed_pages}")
        print(f"🔍 DEBUG [ENV]: validation_results keys: {list(validation_results.keys())}")
        
        # Fetch project data
        project_title, project_domain_url, events_data = _fetch_project_data_from_db(project_id)
        
        print("\nSUCCESS: Both scripts completed successfully!")
        print("INFO: Check the 'output' directory for results:")
        print(f"   - output/{ERROR_LOG_FILENAME}")
        print(f"   - output/{SUMMARY_REPORT_FILENAME}")
        
        return _build_validation_response(
            events_data, project_title, project_domain_url,
            total_pages, scanned_pages, failed_pages, passed_pages, execution_time
        )
        
    except Exception as e:
        logging.error(f"Validation failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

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
        # Create validation request
        validation_request = ValidationRequest(
            project_id=project_id,
            website_url=website_url,
            headless=True
        )
        
        # Run validation
        await validate_synchronous(validation_request)
        print(" AUTO-VALIDATION: Validation completed successfully")
        
        # Add small delay to ensure files are fully written to disk
        import asyncio
        await asyncio.sleep(0.5)  # 500ms delay to ensure file I/O completion
        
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
    project_id: int = 1,
    website_url: str = "https://xerabank.xerago.com"
):
    """Get the latest validation results with optional auto-validation
    
    Updated: 2024-12-19 - Fixed race conditions and added auto-validation
    This ensures dev environment matches local behavior exactly
    """
    try:
        # Get the current working directory and construct absolute paths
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
        
        # Check if we need to run validation
        need_validation = auto_validate and (
            _is_file_empty_or_invalid(summary_path) or 
            _is_file_empty_or_invalid(error_log_path)
        )
        
        # Perform auto-validation if needed
        if need_validation:
            validation_error_response = await _perform_auto_validation(project_id, website_url, db_connected)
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
        "features": {
            "sync_validation": True,
            "headless_mode": True,
            "real_time_logs": True,
            "adobe_analytics": True,
            "form_validation": True,
            "button_interaction": True
        },
        "endpoints": {
            "validate": "/api/validation/validate-sync",
            "results": "/api/validation/results", 
            "logs": "/api/validation/logs",
            "status": "/api/validation/status"
        },
        "output_files": [f"output/{SUMMARY_REPORT_FILENAME}", f"output/{ERROR_LOG_FILENAME}"],
        "timestamp": datetime.now().isoformat()
    }

@router.post("/validate-custom")
async def validate_custom_config(
    project_id: int,
    website_url: str,
    headless: bool = True
):
    """
    Custom validation with specific parameters
    """
    request = ValidationRequest(
        project_id=project_id,
        website_url=normalize_website_url(website_url),
        headless=headless
    )
    
    return await validate_synchronous(request)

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
    headless: bool = True
):
    """
    Batch validation for multiple URLs
    """
    results = []
    
    for url in urls:
        try:
            request = ValidationRequest(
                project_id=project_id,
                website_url=normalize_website_url(url),
                headless=headless
            )
            
            result = await validate_synchronous(request)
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
        "batch_id": f"batch_{int(datetime.now().timestamp())}",
        "total_urls": len(urls),
        "results": results,
        "timestamp": datetime.now().isoformat()
    }

# Export the router for use in main app
__all__ = ["router"]