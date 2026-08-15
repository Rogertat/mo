"""Synchronous validation run — locks, helpers, ValidateOrchestrator (Phase 3.6)."""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import pymysql
import requests
from dotenv import load_dotenv
from fastapi import HTTPException

from core.jobs.audit_task_config import make_redis_client
from middleware.decorators import instrument
from core.governance.activity_log import log_activity
from core.validate.common import ValidationCancelledError
from core.validate.contract_checker import ContractChecker, log_capture
from core.validate.datalayer_checker import DataLayerChecker


LABEL_VALIDATION_CANCELLED_BY_USER = "Validation cancelled by user"

# Keep in sync with core.platform.gtm.data_layer (avoid circular import at load time).
GTM_PROBE_AGGREGATE_KEY = "__gtm_probe_aggregate__"

logger = logging.getLogger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
_ENV_PATH = _BACKEND_ROOT / ".env"
if _ENV_PATH.exists():
    load_dotenv(dotenv_path=_ENV_PATH)
else:
    load_dotenv()

try:
    from db.engine import MYSQL_CONFIG
except Exception:
    MYSQL_CONFIG = None  # type: ignore[assignment]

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
        client = make_redis_client(url, decode_responses=True, socket_connect_timeout=2)
        if client is None:
            return True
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
        client = make_redis_client(url, decode_responses=True, socket_connect_timeout=2)
        if client is None:
            return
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
        validation_service = ContractChecker(
            log_capture=log_capture,
            write_output_files=True,
        )
        return data_layer_service, validation_service
    except Exception as service_error:
        logger.error(f"Failed to initialize services: {str(service_error)}")
        raise HTTPException(status_code=500, detail=f"Service initialization failed: {str(service_error)}")

async def _initialize_gtm_validation_services(headless_mode: bool, cancel_event: threading.Event) -> tuple:
    """Initialize GTM validation services"""
    from core.platform.gtm.data_layer import GtmDataLayerReader
    from core.platform.gtm.proof_driver import GtmValidationService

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


class ValidateOrchestrator:
    """Orchestrates single-flight synchronous validation runs."""

    def __init__(self, db=None, actor=None) -> None:
        self.db = db
        self.actor = actor

    def request_cancel(self) -> bool:
        """Cooperative cancel; returns True if a run was active."""
        active = _is_validation_run_active()
        if active:
            _validation_cancel_event.set()
            log_capture.add_log(
                "INFO: Validation abort requested; stopping after current step completes."
            )
            logger.info("validation abort: cancel event set")
        else:
            logger.info("validation abort: no active run")
        return active

    def is_run_active(self) -> bool:
        return _is_validation_run_active()

    @instrument("validate.sync")
    async def run_synchronous(
        self,
        *,
        project_id: Optional[int] = None,
        website_url: Optional[str] = None,
        headless: Optional[bool] = False,
        validation_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Synchronous validation that replicates exact main.py / validate-sync behavior.
        Caller must enforce deny_viewer_write before invoking.
        """
        if not _begin_redis_validation_lock():
            logger.warning("validate-sync rejected: validation already in progress (Redis)")
            raise HTTPException(
                status_code=409,
                detail="A validation run is already in progress. Wait for it to finish before starting another.",
            )
        req_project_id = project_id
        req_website_url = website_url
        req_headless = headless
        req_validation_type = validation_type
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
            if not req_project_id and not req_website_url:
                project_id, url = await _fetch_configuration_from_api()
            else:
                project_id = req_project_id
                url = normalize_website_url(req_website_url)

            headless_mode = req_headless if req_headless is not None else False
            vt_raw = req_validation_type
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

            if self.actor is not None:
                log_activity(
                    self.db,
                    actor=self.actor,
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
            validation_started = self.actor is not None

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
                raise HTTPException(status_code=400, detail=LABEL_VALIDATION_CANCELLED_BY_USER)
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
            if self.actor is not None:
                log_activity(
                    self.db,
                    actor=self.actor,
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
            if validation_started and self.actor is not None:
                try:
                    log_activity(
                        self.db,
                        actor=self.actor,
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
            if validation_started and self.actor is not None:
                try:
                    log_activity(
                        self.db,
                        actor=self.actor,
                        category="validate",
                        action="VALIDATION_FAILED",
                        description=f"Validation cancelled for project {project_id or 'unknown'}",
                        details={
                            "project_id": project_id,
                            "website_url": url,
                            "validation_type": validation_type,
                            "error": LABEL_VALIDATION_CANCELLED_BY_USER,
                        },
                    )
                except Exception:
                    pass
            raise HTTPException(status_code=400, detail=LABEL_VALIDATION_CANCELLED_BY_USER)
        except Exception as e:
            logging.error(f"Validation failed: {str(e)}")
            if validation_started and self.actor is not None:
                try:
                    log_activity(
                        self.db,
                        actor=self.actor,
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
