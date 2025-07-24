"""
Validation API Endpoints for XRapper Analytics
Contains all validation-related FastAPI endpoints
"""

import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, validator
from typing import Optional, List
import requests
import json
import os
from datetime import datetime
import pymysql  # Assuming this is imported for DB connection

# Import core services
from core_services import (
    AsyncDataLayerService, 
    ExactValidationService, 
    log_capture
)


def normalize_website_url(url: str) -> str:
    """
    Normalize website URL to ensure it has proper protocol and format
    - Only allow HTTPS URLs for security
    """
    if not url:
        return url
    url = url.strip().rstrip('/')
    if url.startswith('http://'):
        raise ValueError("Insecure URL: Only HTTPS is allowed.")
    if not url.startswith('https://'):
        url = f"https://{url}"
    return url


# Create router
router = APIRouter(prefix="/api/validation", tags=["🔍 Analytics Validation"])


# Request/Response Models
class ValidationRequest(BaseModel):
    project_id: Optional[int] = None
    website_url: Optional[str] = None
    headless: Optional[bool] = True  # Default to True (headless), set False to see browser

    @validator('website_url')
    def check_https_url(cls, v):
        if v and not v.startswith("https://"):
            raise ValueError("Only HTTPS URLs are allowed.")
        return v


class ValidationResponse(BaseModel):
    status: str
    message: str
    total_pages: int
    scanned_pages: int
    failed_pages: int
    passed_pages: int
    execution_time: str
    results_files: List[str]


class LogsResponse(BaseModel):
    status: str
    total_logs: int
    logs: List[str]


@router.get("/health")
async def validation_health():
    """Health check for validation service"""
    return {
        "status": "healthy", 
        "service": "XRapper Analytics Validation",
        "timestamp": datetime.now().isoformat()
    }


@router.post("/validate-sync", response_model=ValidationResponse)
async def validate_synchronous(request: ValidationRequest):
    """
    Synchronous validation that replicates exact main.py behavior
    """
    start_time = datetime.now()
    
    try:
        # Clear previous logs
        log_capture.clear_logs()
        
        # Get configuration
        if not request.project_id and not request.website_url:
            print("Fetching configuration from API...")
            try:
                response = requests.get("https://devxelera-api.xerago.com/api/xrapper", timeout=30)
                
                if response.status_code != 200:
                    raise HTTPException(status_code=400, detail=f"API returned status {response.status_code}")
                    
                xdr_res = response.json()
                
                # Check if the response has the required fields
                if not xdr_res or 'project_id' not in xdr_res or 'website_url' not in xdr_res:
                    raise HTTPException(status_code=400, detail="API response missing required fields")
                    
                project_id = xdr_res['project_id']
                url = normalize_website_url(xdr_res['website_url'])
                
                if not project_id or not url:
                    raise HTTPException(status_code=400, detail="Invalid project_id or website_url from API")
                    
                print(f"INFO: Project ID: {project_id}")
                print(f"INFO: Website URL: {url}")
                
            except requests.exceptions.RequestException as e:
                raise HTTPException(status_code=500, detail=f"Failed to fetch configuration: {str(e)}")
        else:
            project_id = request.project_id
            url = normalize_website_url(request.website_url)
        
        # Log headless mode
        headless_mode = getattr(request, 'headless', True)
        print(f"INFO: Running in {'headless' if headless_mode else 'visible'} mode")
            
        # Initialize services
        data_layer_service = AsyncDataLayerService(headless=headless_mode, log_capture=log_capture)
        validation_service = ExactValidationService(log_capture=log_capture)
        
        # Run data layer extraction
        print("\nRunning Script 1 (data_layer.py)...")
        total_pages, scanned_pages, web_data = await data_layer_service.extract_data_layers(url)


        # Add validation for the extracted data
        if web_data is None:
            web_data = {}
            
        print(f"INFO: Total pages: {total_pages}")
        print(f"INFO: Scanned pages: {scanned_pages}")
        print(f"INFO: Web data length: {len(str(web_data))} characters")
        
        # Run validation
        print("\nRunning Script 2 (jsonvalidation.py)...")
        validation_results = await validation_service.validate_data(
            total_pages, scanned_pages, str(web_data), project_id
        )
        
        if validation_results is None:
            raise HTTPException(status_code=500, detail="Validation service returned no results")
        
        print("SUCCESS: Script 2 completed successfully")
        
        # Calculate results
        end_time = datetime.now()
        execution_time = str(end_time - start_time)
        
        failed_pages = validation_results.get("failed_pages", 0)
        passed_pages = validation_results.get("passed_pages", 0)
        
        # Fetch the project to get structured data for the response
        try:
            connection = pymysql.connect(
                host=os.environ.get("DB_HOST"),
                user='francis',
                password=os.environ.get("DB_PASSWORD"),
                database='acc_xdr'
            )
            cursor = connection.cursor()
            
            # Get project data including title, project_name, project_domain_url, and datalayer_json
            sql_query = "SELECT title, datalayer_json, project_name, project_domain_url FROM acc_xdr.projects WHERE id=%s"
            cursor.execute(sql_query, (project_id,))
            project_row = cursor.fetchone()
            
            project_title = f"Project {project_id}"
            project_domain_url = None
            events_data = []
            
            if project_row:
                db_title = project_row[0]
                datalayer_json = project_row[1]
                project_name = project_row[2]
                project_domain_url = project_row[3]
                
                # Prioritize project_name over title, then title, then fallback
                if project_name:
                    project_title = project_name
                elif db_title:
                    project_title = db_title
                else:
                    project_title = f"Project {project_id}"
                
                print(f"INFO: Project data - title: {db_title}, name: {project_name}, domain: {project_domain_url}")
                
                # Parse the datalayer_json to get events
                if datalayer_json:
                    try:
                        parsed_data = json.loads(datalayer_json) if isinstance(datalayer_json, str) else datalayer_json
                        events_data = parsed_data.get("events", [])
                    except (json.JSONDecodeError, TypeError):
                        print(f"Warning: Could not parse datalayer_json for project {project_id}")
                        events_data = []
            
            connection.close()
            
        except Exception as db_error:
            print(f"Warning: Could not fetch project data: {str(db_error)}")
            project_title = f"Project {project_id}"
            project_domain_url = None
            events_data = []
        
        print("\nSUCCESS: Both scripts completed successfully!")
        print("INFO: Check the 'output' directory for results:")
        print("   - output/final_Error_log1.json")
        print("   - output/summary_report.json")
        
        # Return the response in the requested format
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
                "results_files": ["output/summary_report.json", "output/final_Error_log1.json"]
            }
        }
        
    except Exception as e:
        logging.error(f"Validation failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/results")
async def get_latest_results():
    """Get the latest validation results"""
    try:
        results = {}
        
        # Read summary report
        summary_path = "output/summary_report.json"
        if os.path.exists(summary_path):
            with open(summary_path, 'r', encoding='utf-8') as f:
                results["summary"] = json.load(f)
        
        # Read error log
        error_log_path = "output/final_Error_log1.json"
        if os.path.exists(error_log_path):
            with open(error_log_path, 'r', encoding='utf-8') as f:
                results["errors"] = json.load(f)
        else:
            results["errors"] = {}
        
        return {"status": "success", "results": results}
        
    except Exception as e:
        logging.error(f"Error reading results: {str(e)}")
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
        "service": "XRapper Analytics Validation",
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
        "output_files": ["output/summary_report.json", "output/final_Error_log1.json"],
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
    
    allowed_files = ["summary_report.json", "final_Error_log1.json"]
    
    if filename not in allowed_files:
        raise HTTPException(status_code=400, detail="File not allowed")
    
    file_path = f"output/{filename}"
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(
        path=file_path,
        filename=filename,
        media_type='application/json'
    )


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
