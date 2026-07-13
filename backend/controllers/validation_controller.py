"""
Validation API Endpoints for XRapper Analytics
Contains all validation-related FastAPI endpoints
"""

import logging
import threading
from fastapi import APIRouter, Depends, HTTPException

logger = logging.getLogger(__name__)
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import requests
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
import pymysql
from dotenv import load_dotenv

# Ensure validation endpoints see backend/.env consistently (dev + prod)
_BACKEND_ROOT = Path(__file__).resolve().parent.parent
_ENV_PATH = _BACKEND_ROOT / ".env"
if _ENV_PATH.exists():
    load_dotenv(dotenv_path=_ENV_PATH)
else:
    # Fallback to default dotenv discovery (current working directory)
    load_dotenv()

try:
    # Reuse the same DB settings the backend uses everywhere else
    from db.engine import MYSQL_CONFIG, get_db
except Exception:
    MYSQL_CONFIG = None  # type: ignore[assignment]
    get_db = None  # type: ignore[assignment]

from middleware.jwt_auth import get_current_user, get_optional_current_user
from models import UserDB
from core.governance.deploy_authz import deny_viewer_write
from core.governance.activity_log import log_activity

_VALIDATION_REDIS_KEY = "xdr:validate_sync:lock"
_VALIDATION_REDIS_TTL_SEC = 7200
_redis_validation_lock_token: Optional[str] = None

# Single-flight: one validate-sync run per process (avoids overlapping jobs and shared log corruption)
_validation_run_lock = threading.Lock()
_validation_run_active = False
_validation_cancel_event = threading.Event()

_SINGLEFLIGHT_AUDIT_PATH = _BACKEND_ROOT / "logs" / "validation_singleflight.ndjson"


def _append_singleflight_audit(event: str, extra: Optional[Dict[str, Any]] = None) -> None:
    try:
        _SINGLEFLIGHT_AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "pid": os.getpid(),
            "data": extra or {},
        }
        with open(_SINGLEFLIGHT_AUDIT_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, default=str) + "\n")
    except Exception as exc:
        logger.debug("singleflight audit append failed: %s", exc)


def _redis_url_for_validation_lock() -> Optional[str]:
    for var in ("REDIS_URL", "CELERY_BROKER_URL", "BROKER_URL"):
        v = (os.environ.get(var) or "").strip()
        if v.startswith("redis://"):
            return v.split("?", 1)[0]
    return None


def _begin_redis_validation_lock() -> bool:
    global _redis_validation_lock_token
    url = _redis_url_for_validation_lock()
    if not url:
        return True
    try:
        import redis as redis_mod

        client = redis_mod.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=5,
        )
        token = f"{os.getpid()}:{uuid.uuid4().hex}"
        if client.set(_VALIDATION_REDIS_KEY, token, nx=True, ex=_VALIDATION_REDIS_TTL_SEC):
            _redis_validation_lock_token = token
            logger.info("validation Redis lock acquired")
            _append_singleflight_audit("redis_acquired")
            return True
        logger.warning("validation Redis lock denied second validate-sync")
        _append_singleflight_audit("rejected_redis")
        return False
    except Exception as exc:
        logger.warning("validation Redis lock skipped, using in-process only: %s", exc)
        return True


def _release_redis_validation_lock() -> None:
    global _redis_validation_lock_token
    token = _redis_validation_lock_token
    _redis_validation_lock_token = None
    if not token:
        return
    url = _redis_url_for_validation_lock()
    if not url:
        return
    try:
        import redis as redis_mod

        client = redis_mod.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=5,
        )
        lua = (
            "if redis.call('get', KEYS[1]) == ARGV[1] then "
            "return redis.call('del', KEYS[1]) else return 0 end"
        )
        client.eval(lua, 1, _VALIDATION_REDIS_KEY, token)
        logger.info("validation Redis lock released")
    except Exception as exc:
        logger.warning("validation Redis lock release failed: %s", exc)


def _begin_validation_run() -> bool:
    global _validation_run_active
    with _validation_run_lock:
        if _validation_run_active:
            logger.warning("validation single-flight: rejected second run")
            _append_singleflight_audit("rejected")
            return False
        _validation_run_active = True
    logger.info("validation single-flight: acquired")
    _append_singleflight_audit("acquired")
    return True


def _end_validation_run() -> None:
    global _validation_run_active
    with _validation_run_lock:
        _validation_run_active = False
    logger.info("validation single-flight: released")
    _append_singleflight_audit("released")


def _is_validation_run_active() -> bool:
    with _validation_run_lock:
        return _validation_run_active


# Import core services (Step 2.8 preferred names; legacy names still exported from orchestrator)
from core.validate.orchestrator import (
    ContractChecker,
    DataLayerChecker,
    ValidationCancelledError,
    log_capture,
)
from core.platform.gtm.data_layer import GTM_PROBE_AGGREGATE_KEY, GtmDataLayerReader
from core.platform.gtm.proof_driver import GtmValidationService

def _raise_if_validation_cancelled() -> None:
    if _validation_cancel_event.is_set():
        raise ValidationCancelledError("Validation cancelled by user request")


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
            "timestamp": datetime.now().isoformat(),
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

async def _initialize_validation_services(headless_mode: bool, cancel_event: threading.Event) -> tuple:
    """Initialize Adobe validation services"""
    try:
        data_layer_service = DataLayerChecker(
            headless=headless_mode,
            log_capture=log_capture,
            cancel_event=cancel_event,
        )
        validation_service = ContractChecker(log_capture=log_capture)
        return data_layer_service, validation_service
    except Exception as service_error:
        logger.error(f"Failed to initialize services: {str(service_error)}")
        raise HTTPException(status_code=500, detail=f"Service initialization failed: {str(service_error)}")

async def _initialize_gtm_validation_services(headless_mode: bool, cancel_event: threading.Event) -> tuple:
    """Initialize GTM validation services"""
    try:
        data_layer_service = GtmDataLayerReader(
            headless=headless_mode,
            log_capture=log_capture,
            cancel_event=cancel_event,
        )
        validation_service = GtmValidationService(log_capture=log_capture)
        return data_layer_service, validation_service
    except Exception as service_error:
        logger.error(f"Failed to initialize GTM services: {str(service_error)}")
        raise HTTPException(status_code=500, detail=f"GTM service initialization failed: {str(service_error)}")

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


def _write_analytics_skip_outputs(
    total_pages: int,
    scanned_pages: int,
    analytics_msg: str,
    web_data: Dict[str, Any],
) -> None:
    """Persist failed summary/errors so results UI does not show stale all-passed files."""
    n = scanned_pages or total_pages or 0
    if n <= 0 and isinstance(web_data, dict):
        pl = web_data.get("pages")
        if isinstance(pl, list) and pl:
            n = len(pl)
        else:
            n = len(
                [k for k in web_data if k not in (GTM_PROBE_AGGREGATE_KEY, "pages")]
            )
    if n <= 0:
        n = 1
    out_dir = os.path.join(os.getcwd(), "output")
    os.makedirs(out_dir, exist_ok=True)
    summary_path = os.path.join(out_dir, SUMMARY_REPORT_FILENAME)
    error_path = os.path.join(out_dir, ERROR_LOG_FILENAME)
    summary = [{
        "Total Number of Page": str(n),
        "Failed Status (no. of pages)": str(n),
        "Passed Status (no. of pages)": "0",
    }]
    errors: Dict[str, Any] = {}
    if isinstance(web_data, dict) and web_data:
        pages_list = web_data.get("pages")
        if isinstance(pages_list, list) and pages_list:
            for p in pages_list:
                pu = (p.get("url") if isinstance(p, dict) else None) or ""
                if pu:
                    errors[str(pu)] = [{"issue": analytics_msg}]
        if not errors:
            for url_key in web_data:
                if url_key in (GTM_PROBE_AGGREGATE_KEY, "pages"):
                    continue
                if isinstance(web_data[url_key], dict):
                    errors[str(url_key)] = [{"issue": analytics_msg}]
    if not errors:
        errors["__global__"] = [{"issue": analytics_msg}]
    try:
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        with open(error_path, "w", encoding="utf-8") as f:
            json.dump(errors, f, indent=2, ensure_ascii=False)
        logger.info("analytics skip outputs written pages=%s", n)
    except OSError as exc:
        logger.warning("analytics skip outputs write failed: %s", exc)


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


def _has_analytics_presence(web_data: Dict[str, Any], validation_type: str) -> tuple[bool, str]:
    """Returns (has_analytics, error_message) before running Script 2."""
    vtype = (validation_type or "adobe").strip().lower()
    if not web_data or not isinstance(web_data, dict):
        return False, "No page data collected. Site may be unreachable or blocked."
    if vtype == "gtm":
        meta = web_data.get(GTM_PROBE_AGGREGATE_KEY)
        if isinstance(meta, dict):
            gtm_detected = bool(meta.get("gtm_detected"))
            total_data_layer_items = int(meta.get("total_data_layer_items") or 0)
            total_ga4_hits = int(meta.get("total_ga4_hits") or 0)
            page_count = int(meta.get("pages_scanned") or 0)
        else:
            gtm_detected = False
            total_data_layer_items = 0
            total_ga4_hits = 0
            page_count = 0
            pages = web_data.get("pages")
            if isinstance(pages, list):
                page_count = len(pages)
                for value in pages:
                    if not isinstance(value, dict):
                        continue
                    if value.get("detected") or value.get("gtm_container_detected"):
                        gtm_detected = True
                    dli = value.get("data_layer_items")
                    dl = value.get("data_layer") or []
                    if isinstance(dli, int) and dli >= 0:
                        total_data_layer_items += dli
                    elif isinstance(dl, list):
                        total_data_layer_items += len(dl)
                    ga4 = value.get("ga4_events")
                    if not isinstance(ga4, list):
                        ga4 = (
                            value.get("ga4_hits")
                            if isinstance(value.get("ga4_hits"), list)
                            else []
                        )
                    if isinstance(ga4, list):
                        total_ga4_hits += len(ga4)
            else:
                for _url, value in web_data.items():
                    if _url == GTM_PROBE_AGGREGATE_KEY:
                        continue
                    if not isinstance(value, dict):
                        continue
                    page_count += 1
                    if value.get("detected") or value.get("gtm_container_detected"):
                        gtm_detected = True
                    dl = value.get("data_layer") or []
                    ga4 = value.get("ga4_events") or value.get("ga4_hits") or []
                    if isinstance(dl, list):
                        total_data_layer_items += len(dl)
                    if isinstance(ga4, list):
                        total_ga4_hits += len(ga4)
        final_msg = (
            "FINAL ANALYTICS CHECK (gate) "
            f"gtm_detected={gtm_detected} "
            f"total_data_layer_items={total_data_layer_items} "
            f"total_ga4_hits={total_ga4_hits} "
            f"pages_scanned_in_web_data={page_count}"
        )
        logger.info(final_msg)
        log_capture.add_log(f"INFO: {final_msg}")
        analytics_detected = (
            gtm_detected or total_data_layer_items > 0 or total_ga4_hits > 0
        )
        if analytics_detected:
            return True, ""
        return False, "Analytics not integrated. Please implement GTM/GA4 before validation."
    for url, value in web_data.items():
        if not isinstance(value, dict):
            continue
        console_data = value.get("console_data") or []
        evt = value.get("event_name_tracking")
        events = evt.get("event", []) if isinstance(evt, dict) else (evt if isinstance(evt, list) else [])
        if isinstance(console_data, list) and len(console_data) > 0:
            return True, ""
        if isinstance(events, list) and len(events) > 0:
            return True, ""
    analytics_name = "Adobe Analytics"
    return False, f"Analytics not integrated. Please implement {analytics_name} before validation."

def _fetch_project_data_from_db(project_id: int) -> tuple[str, str, list]:
    """Fetch project data from database"""
    project_title = f"Project {project_id}"
    project_domain_url = None
    events_data = []
    
    try:
        # Prefer the shared backend DB config (database.py loads dotenv too).
        # This avoids validation accidentally falling back to hardcoded defaults.
        if MYSQL_CONFIG:
            db_host = (MYSQL_CONFIG.get("host") or "").strip()
            db_user = (MYSQL_CONFIG.get("user") or "").strip()
            db_password = (MYSQL_CONFIG.get("password") or "")
            db_name = (MYSQL_CONFIG.get("database") or "").strip()
        else:
            db_host = (os.environ.get("DB_HOST") or "").strip()
            db_user = (os.environ.get("DB_USER") or "").strip()
            db_password = os.environ.get("DB_PASSWORD") or ""
            db_name = (os.environ.get("DB_NAME") or "acc_xdr").strip()

        # Normalize quoted passwords (e.g. DB_PASSWORD='pass' in .env)
        if isinstance(db_password, str):
            db_password = db_password.strip().strip('"').strip("'")
        
        if not db_host or not db_user or not db_password:
            logger.warning(
                "Database env not configured for validation fetch (DB_HOST/DB_USER/DB_PASSWORD)."
            )
            raise ValueError("Database credentials not configured")
        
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


def _analytics_tool_to_validation_type(tool: Optional[str]) -> str:
    """Map DB project_analytics_tool to validation_type used by validate-sync."""
    t = (tool or "").strip().lower()
    if not t:
        return "adobe"
    if "google tag manager" in t or t == "gtm" or t.startswith("gtm "):
        return "gtm"
    return "adobe"


def _fetch_project_analytics_tool(project_id: int) -> Optional[str]:
    """Load project_analytics_tool for a project id; None if missing or DB error."""
    try:
        if MYSQL_CONFIG:
            db_host = (MYSQL_CONFIG.get("host") or "").strip()
            db_user = (MYSQL_CONFIG.get("user") or "").strip()
            db_password = (MYSQL_CONFIG.get("password") or "")
            db_name = (MYSQL_CONFIG.get("database") or "").strip()
        else:
            db_host = (os.environ.get("DB_HOST") or "").strip()
            db_user = (os.environ.get("DB_USER") or "").strip()
            db_password = os.environ.get("DB_PASSWORD") or ""
            db_name = (os.environ.get("DB_NAME") or "acc_xdr").strip()
        if isinstance(db_password, str):
            db_password = db_password.strip().strip('"').strip("'")
        if not db_host or not db_user or not db_password:
            logger.warning("analytics_tool fetch skipped: DB credentials not configured")
            return None
        connection = pymysql.connect(
            host=db_host,
            user=db_user,
            password=db_password,
            database=db_name,
            connect_timeout=10,
        )
        cursor = connection.cursor()
        cursor.execute(
            "SELECT project_analytics_tool FROM acc_xdr.projects WHERE id=%s",
            (project_id,),
        )
        row = cursor.fetchone()
        cursor.close()
        connection.close()
        if row and row[0] is not None:
            return str(row[0]).strip() or None
    except Exception as exc:
        logger.warning("Could not fetch project_analytics_tool for project %s: %s", project_id, exc)
    return None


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


@router.post("/abort")
async def validation_abort_request(
    current_user: UserDB = Depends(get_current_user),
):
    """Cooperative cancel: active validate-sync stops between Playwright pages or after link crawl."""
    deny_viewer_write(current_user)
    active = _is_validation_run_active()
    if active:
        _validation_cancel_event.set()
        log_capture.add_log("INFO: Validation abort requested; stopping after current step completes.")
        logger.info("validation abort: cancel event set")
    else:
        logger.info("validation abort: no active run")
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
    if not _begin_redis_validation_lock():
        logger.warning("validate-sync rejected: validation already in progress (Redis)")
        raise HTTPException(
            status_code=409,
            detail="A validation run is already in progress. Wait for it to finish before starting another.",
        )
    local_acquired = False
    validation_started = False
    project_id = None
    url = None
    validation_type = "adobe"
    try:
        if not _begin_validation_run():
            logger.warning("validate-sync rejected: validation already in progress")
            raise HTTPException(
                status_code=409,
                detail="A validation run is already in progress. Wait for it to finish before starting another.",
            )
        local_acquired = True
        start_time = datetime.now()
        _validation_cancel_event.clear()
        log_capture.clear_logs()

        # Get configuration
        if not request.project_id and not request.website_url:
            project_id, url = await _fetch_configuration_from_api()
        else:
            project_id = request.project_id
            url = normalize_website_url(request.website_url)

        headless_mode = request.headless if request.headless is not None else False
        vt_raw = getattr(request, "validation_type", None)
        vt_str = (str(vt_raw).strip() if vt_raw is not None else "")
        if project_id and not vt_str:
            tool = _fetch_project_analytics_tool(project_id)
            validation_type = _analytics_tool_to_validation_type(tool)
            logger.info(
                "validation_type inferred from DB project_id=%s analytics_tool=%r -> %s",
                project_id,
                tool,
                validation_type,
            )
        else:
            validation_type = (vt_str or "adobe").strip().lower()
        print(f"INFO: Running in {'headless' if headless_mode else 'visible'} mode")
        print(f"INFO: Validation type: {validation_type}")

        if current_user is not None:
            log_activity(
                db,
                actor=current_user,
                category="validate",
                action="VALIDATION_START",
            description=f"Started validation for project {project_id or 'unknown'}",
            details={
                "project_id": project_id,
                "website_url": url,
                "validation_type": validation_type,
                "headless": headless_mode,
            },
            )
        validation_started = current_user is not None

        # Initialize services based on validation_type
        if validation_type == "gtm":
            data_layer_service, validation_service = await _initialize_gtm_validation_services(
                headless_mode, _validation_cancel_event
            )
            print("\nRunning GTM data layer extraction...")
        else:
            data_layer_service, validation_service = await _initialize_validation_services(
                headless_mode, _validation_cancel_event
            )

        # Run data layer extraction
        try:
            total_pages, scanned_pages, web_data = await _extract_data_layers(data_layer_service, url)
        except ValidationCancelledError:
            logger.info("validate-sync: extraction cancelled by user")
            log_capture.add_log("INFO: Validation stopped by user (abort).")
            raise HTTPException(status_code=400, detail="Validation cancelled by user")
        except Exception as extraction_error:
            logger.error(f"Data layer extraction failed: {str(extraction_error)}")
            raise HTTPException(status_code=500, detail=f"Data extraction failed: {str(extraction_error)}")

        _raise_if_validation_cancelled()

        # Early exit: skip validation when analytics not integrated
        has_analytics, analytics_msg = _has_analytics_presence(web_data, validation_type)
        if not has_analytics:
            log_capture.add_log(f"INFO: Analytics not detected. Skipping validation: {analytics_msg}")
            logger.info(f"Analytics not detected. Skipping validation: {analytics_msg}")
            _write_analytics_skip_outputs(total_pages, scanned_pages, analytics_msg, web_data)
            raise HTTPException(status_code=400, detail=analytics_msg)

        _raise_if_validation_cancelled()

        # Run validation - use json.dumps for dict (GTM/Adobe both return dict)
        try:
            logger.info("VALIDATION PAYLOAD: %s", web_data)
            web_data_str = (
                json.dumps(web_data, default=str, ensure_ascii=False)
                if isinstance(web_data, dict)
                else str(web_data)
            )
            validation_results = await _run_validation_service(
                validation_service, total_pages, scanned_pages, web_data_str, project_id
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

        response = _build_validation_response(
            events_data, project_title, project_domain_url,
            total_pages, scanned_pages, failed_pages, passed_pages, execution_time
        )
        if current_user is not None:
            log_activity(
                db,
                actor=current_user,
                category="validate",
                action="VALIDATION_COMPLETE",
            description=f"Completed validation for project {project_id or 'unknown'}",
            details={
                "project_id": project_id,
                "website_url": url,
                "validation_type": validation_type,
                "total_pages": total_pages,
                "scanned_pages": scanned_pages,
                "failed_pages": failed_pages,
                "passed_pages": passed_pages,
                "execution_time": execution_time,
            },
            )
        return response
    except HTTPException as http_exc:
        if validation_started and current_user is not None:
            try:
                log_activity(
                    db,
                    actor=current_user,
                    category="validate",
                    action="VALIDATION_FAILED",
                    description=f"Validation failed for project {project_id or 'unknown'}",
                    details={
                        "project_id": project_id,
                        "website_url": url,
                        "validation_type": validation_type,
                        "error": str(getattr(http_exc, "detail", http_exc)),
                    },
                )
            except Exception:
                pass
        raise
    except ValidationCancelledError:
        logger.info("validate-sync: cancelled by user")
        log_capture.add_log("INFO: Validation stopped by user (abort).")
        if validation_started and current_user is not None:
            try:
                log_activity(
                    db,
                    actor=current_user,
                    category="validate",
                    action="VALIDATION_FAILED",
                    description=f"Validation cancelled for project {project_id or 'unknown'}",
                    details={
                        "project_id": project_id,
                        "website_url": url,
                        "validation_type": validation_type,
                        "error": "Validation cancelled by user",
                    },
                )
            except Exception:
                pass
        raise HTTPException(status_code=400, detail="Validation cancelled by user")
    except Exception as e:
        logging.error(f"Validation failed: {str(e)}")
        if validation_started and current_user is not None:
            try:
                log_activity(
                    db,
                    actor=current_user,
                    category="validate",
                    action="VALIDATION_FAILED",
                    description=f"Validation failed for project {project_id or 'unknown'}",
                    details={
                        "project_id": project_id,
                        "website_url": url,
                        "validation_type": validation_type,
                        "error": str(e),
                    },
                )
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if local_acquired:
            _end_validation_run()
        _release_redis_validation_lock()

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
        "validation_in_progress": _is_validation_run_active(),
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
        "timestamp": datetime.now().isoformat()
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
        "batch_id": f"batch_{int(datetime.now().timestamp())}",
        "total_urls": len(urls),
        "results": results,
        "timestamp": datetime.now().isoformat()
    }

# Export the router for use in main app
__all__ = ["router"]