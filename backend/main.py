import sys
import platform
import asyncio

# CRITICAL: Windows - ProactorEventLoop required for asyncio subprocess (e.g. Playwright).
# Must run before any other asyncio/import usage so Playwright's create_subprocess_exec works.
if platform.system() == "Windows" and sys.version_info >= (3, 8):
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except AttributeError:
        pass

import logging

logger = logging.getLogger(__name__)

try:
    from core.audit.scheduler import scheduler_loop
    audit_scheduler_available = True
except Exception as e:
    audit_scheduler_available = False
    logger.warning(f"Audit scheduler import failed: {e}")

# region agent log
# NDJSON debug logger (Cursor debug mode)
def _agent_dbg(hypothesisId: str, location: str, message: str, data: dict | None = None, runId: str = "pre-fix"):
    try:
        import json as _json
        import os as _os
        import time as _time
        payload = {
            "id": f"dbg_{int(_time.time()*1000)}_{_os.getpid()}",
            "timestamp": int(_time.time() * 1000),
            "runId": runId,
            "hypothesisId": hypothesisId,
            "location": location,
            "message": message,
            "data": data or {},
        }
        log_path = r"c:\Users\gangesh\Documents\Mediaoptimizer docs\accelerator.xdr\.cursor\debug.log"
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(_json.dumps(payload, ensure_ascii=False) + "\n")
    except Exception:
        pass
# endregion

# Apply Pydantic V2 compatibility patch
try:
    import warnings
    warnings.filterwarnings("ignore", message=".*schema_extra.*")
    warnings.filterwarnings("ignore", message=".*Valid config keys have changed.*")
    warnings.filterwarnings("ignore", category=UserWarning, module="pydantic")
except Exception as e:
    logger.warning(f"Could not apply compatibility patch: {e}")

#!/usr/bin/env python3
"""
Complete main.py with validation fix integration, comprehensive debugging, Linux command integration,
and XRapper Analytics Validation Integration
"""

import sys
import platform
import os
import subprocess
import signal
import atexit
import time
import uuid
import json
import socket
from typing import Dict, List, Optional, Any

from util.utc_time import ensure_process_utc

ensure_process_utc()

# Set display for GUI applications (critical for server environment)
if not os.getenv("DISPLAY"):
    os.environ["DISPLAY"] = ":99"

# Set environment
if not os.getenv("ENVIRONMENT"):
    os.environ["ENVIRONMENT"] = "development"

from fastapi import FastAPI, BackgroundTasks, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel

from middleware.jwt_auth import _jwt_secret
from middleware.exception_handlers import register_exception_handlers
from monitoring.logging_config import setup_application_logging

setup_application_logging()

# Import database and routers with error handling
try:
    from database import get_db, engine, create_db_and_tables
    database_available = True
except ImportError as e:
    print("Database import failed: %s" % e)
    database_available = False
    _agent_dbg(
        "H1",
        "backend/main.py:database_import",
        "Database import failed",
        {"error": str(e), "sys_executable": sys.executable, "pid": os.getpid()},
    )
else:
    _agent_dbg(
        "H1",
        "backend/main.py:database_import",
        "Database import ok",
        {"database_available": True, "sys_executable": sys.executable, "pid": os.getpid()},
    )

import importlib

BACKEND_MAIN_PY_ROUTERS_IMPORT = "backend/main.py:routers_import"


def _import_controller(module_name: str):
    try:
        return importlib.import_module(f"controllers.{module_name}")
    except Exception as e:
        print("Routers import failed (%s): %s" % (module_name, e))
        logger.error(
            "Failed to import controllers.%s: %s",
            module_name,
            e,
            exc_info=True,
        )
        _agent_dbg(
            "H1",
            BACKEND_MAIN_PY_ROUTERS_IMPORT,
            "Controller import failed",
            {"module": module_name, "error": str(e), "sys_executable": sys.executable, "pid": os.getpid()},
        )
        return None


adobe_aep_routes = _import_controller("adobe_aep_controller")
app_integration_routes = _import_controller("app_integration_controller")
white_label_routes = _import_controller("white_label_controller")
audit_interaction_filter_routes = _import_controller("audit_interaction_filter_controller")
interaction_management_routes = _import_controller("interaction_management_controller")
autotag_routes = _import_controller("autotag_controller")
base_routes = _import_controller("base_controller")
deploy_credentials_routes = _import_controller("deploy_credentials_controller")
deploy_request_routes = _import_controller("deploy_request_controller")
diagnosis_routes = _import_controller("diagnosis_controller")
heal_interaction_routes = _import_controller("heal_interaction_controller")
heal_history_routes = _import_controller("heal_history_controller")
mapping_routes = _import_controller("mapping_controller")
ops_dashboard_routes = _import_controller("ops_dashboard_controller")
quick_scan_routes = _import_controller("quick_scan_controller")
tracking_blueprint_routes = _import_controller("tracking_blueprint_controller")

routers_available = base_routes is not None
if routers_available:
    _agent_dbg(
        "H1",
        BACKEND_MAIN_PY_ROUTERS_IMPORT,
        "Routers import ok",
        {"routers_available": True, "sys_executable": sys.executable, "pid": os.getpid()},
    )
else:
    _agent_dbg(
        "H1",
        BACKEND_MAIN_PY_ROUTERS_IMPORT,
        "Routers import failed",
        {"error": "base_controller unavailable", "sys_executable": sys.executable, "pid": os.getpid()},
    )

# Try to import adobe_aep_routes
try:
    if adobe_aep_routes is None:
        adobe_aep_routes = _import_controller("adobe_aep_controller")
    adobe_router_available = adobe_aep_routes is not None
except Exception:
    adobe_router_available = False

try:
    # Prefer package-relative import when running as `backend.main` (robust vs CWD/PYTHONPATH differences)
    try:
        from .core.governance.admin import setup_admin  # type: ignore
    except Exception:
        # Fallback for running `uvicorn main:app` from within the backend directory
        from core.governance.admin import setup_admin  # type: ignore

    admin_available = True
    logger.info("SQLAdmin admin module imported successfully")
except ImportError as e:
    admin_available = False
    logger.warning(
        "⚠️ Admin panel import failed (ImportError). "
        "This usually means the current Python env is missing SQLAdmin or a dependency. "
        f"error={e!s} sys_executable={sys.executable}"
    )
except Exception as e:
    admin_available = False
    logger.error(
        "❌ Admin panel import failed (unexpected error). "
        f"error={e!s} sys_executable={sys.executable}",
        exc_info=True,
    )

try:
    from models import *
    from models import AutotagDB
    models_available = True
except ImportError:
    models_available = False

# Import XRapper Analytics Validation
try:
    from controllers.validation_controller import router as validation_router
    validation_available = True
    logger.info("XRapper Analytics Validation module imported successfully")
except ImportError as e:
    validation_available = False
    logger.warning(f"XRapper Analytics Validation import failed: {e}")

# Server-specific configuration
SERVER_IP = os.getenv('SERVER_IP')
NOVNC_PORT = int(os.getenv('NOVNC_PORT', '6080'))
VNC_PORT = int(os.getenv('VNC_PORT', '5900'))
NOVNC_PROTOCOL = os.getenv('NOVNC_PROTOCOL', 'https')
NOVNC_URL = os.getenv('NOVNC_URL', f"{NOVNC_PROTOCOL}://{SERVER_IP}:{NOVNC_PORT}/vnc.html")

# Global variables for process management
novnc_processes = []
vnc_server_running = False
_novnc_path_cache = None
_novnc_path_cache_time = 0

def cleanup_processes():
    """
    Enhanced cleanup function using platform-specific commands.
    
    Note: On Windows, noVNC processes don't exist, so cleanup is skipped silently.
    This function is primarily for Linux environments where these processes may run.
    """
    # Skip cleanup on Windows - these processes don't exist there
    if platform.system() == "Windows":
        # Just clear tracked processes if any
        for process in novnc_processes:
            try:
                if process and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
            except Exception:
                pass  # Silently ignore errors
        novnc_processes.clear()
        return  # Early return - no need to run cleanup commands on Windows
    
    # Linux cleanup - only run on Linux systems
    logger.info("Cleaning up noVNC processes...")
    
    cleanup_commands = [
        "pkill -f Xvfb",
        "pkill -f x11vnc",
        "pkill -f fluxbox", 
        "pkill -f novnc_proxy",
        "pkill -f websockify"
    ]
    
    for cmd in cleanup_commands:
        try:
            # Use split() for Linux commands, redirect stderr to /dev/null
            result = subprocess.run(
                cmd.split(), 
                check=False, 
                timeout=10, 
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            # Only log successful executions
            if result.returncode == 0:
                logger.debug(f"Executed: {cmd}")
        except subprocess.TimeoutExpired:
            logger.warning(f"Timeout executing: {cmd}")
        except Exception as e:
            logger.error(f"Failed to execute {cmd}: {e}")
    
    # Also terminate tracked processes
    for process in novnc_processes:
        try:
            if process and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
        except Exception as e:
            logger.error(f"Error terminating process: {e}")
    
    # Clear the process list
    novnc_processes.clear()
    logger.info("Cleanup completed")

def find_novnc_path():
    """Find noVNC installation path on the server with caching to prevent excessive logging"""
    global _novnc_path_cache, _novnc_path_cache_time
    
    # Cache the result for 5 minutes to prevent excessive logging
    current_time = time.time()
    if _novnc_path_cache is not None and (current_time - _novnc_path_cache_time) < 300:
        return _novnc_path_cache
    
    possible_paths = [
        # Standard system installation paths
        "/usr/share/novnc",
        "/usr/local/share/novnc",
        "/opt/novnc", 
        "/opt/noVNC",
        "/app/noVNC",
        
        # Home directory (current user)
        os.path.expanduser("~/noVNC"),
        os.path.expanduser("~/novnc"),
        
        # Current directory
        "./noVNC",
        "./novnc",
        
        # Root user installations
        "/root/noVNC",
        "/root/novnc",
        
        # Service-based installations
        "/var/lib/novnc",
        "/srv/novnc",
        "/etc/novnc",
        
        # Container/Docker paths
        "/usr/lib/novnc",
        "/var/www/novnc",
        "/var/www/noVNC",
    ]
    
    logger.info("🔍 Searching for noVNC installation...")
    
    for path in possible_paths:
        expanded_path = os.path.expanduser(path) if path.startswith("~") else path
        
        if os.path.exists(expanded_path):
            logger.debug(f"Checking: {expanded_path}")
            
            # Check for noVNC files
            vnc_html = os.path.join(expanded_path, "vnc.html")
            novnc_proxy = os.path.join(expanded_path, "utils", "novnc_proxy")
            websockify = os.path.join(expanded_path, "utils", "websockify")
            launch_sh = os.path.join(expanded_path, "utils", "launch.sh")
            
            if (os.path.exists(vnc_html) or 
                os.path.exists(novnc_proxy) or 
                os.path.exists(websockify) or 
                os.path.exists(launch_sh)):
                
                logger.info(f"Found noVNC at: {expanded_path}")
                _novnc_path_cache = expanded_path
                _novnc_path_cache_time = current_time
                return expanded_path
    
    # Check if noVNC is running as a service
    logger.debug("Checking if noVNC is running as a service...")
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        result = sock.connect_ex(('localhost', NOVNC_PORT))
        sock.close()
        
        if result == 0:
            logger.info("noVNC web interface is accessible - running as system service")
            _novnc_path_cache = "system_service"
            _novnc_path_cache_time = current_time
            return "system_service"
    except Exception as e:
        logger.warning(f"Service check failed: {e}")
    
    logger.error("noVNC installation not found")
    _novnc_path_cache = None
    _novnc_path_cache_time = current_time
    return None

def execute_bash_commands() -> bool:
    """Execute platform-specific commands for noVNC setup"""
    logger.info("Executing commands for noVNC setup...")
    
    # Get current directory for the script execution
    current_dir = os.getcwd()
    
    # Find noVNC path
    novnc_path = find_novnc_path()
    if novnc_path and novnc_path != "system_service":
        novnc_dir = novnc_path
    else:
        # Default fallback paths
        novnc_dir = os.path.expanduser("~/noVNC")
        if not os.path.exists(novnc_dir):
            novnc_dir = "/usr/share/novnc"
    
    # Platform-specific cleanup
    if platform.system() == "Windows":
        cleanup_commands = [
            "taskkill /F /IM Xvfb.exe /T 2>NUL",
            "taskkill /F /IM x11vnc.exe /T 2>NUL",
            "taskkill /F /IM fluxbox.exe /T 2>NUL",
            "taskkill /F /IM novnc_proxy.exe /T 2>NUL",
            "taskkill /F /IM websockify.exe /T 2>NUL"
        ]
        for cmd in cleanup_commands:
            try:
                subprocess.run(cmd, shell=True, check=False)
            except Exception:
                pass
    else:
        # Linux cleanup
        cleanup_commands = [
            "pkill -f Xvfb 2>/dev/null || true",
            "pkill -f x11vnc 2>/dev/null || true",
            "pkill -f fluxbox 2>/dev/null || true",
            "pkill -f novnc_proxy 2>/dev/null || true",
            "pkill -f websockify 2>/dev/null || true"
        ]
        for cmd in cleanup_commands:
            try:
                subprocess.run(cmd, shell=True, check=False)
            except Exception:
                pass
    
    # Wait for processes to terminate
    time.sleep(2)

def setup_novnc() -> bool:
    """Enhanced noVNC setup using Linux commands (as requested)"""
    global novnc_processes, vnc_server_running
    
    if platform.system() == "Windows":
        logger.warning("noVNC setup skipped on Windows")
        return False
    
    try:
        logger.info(f"Setting up noVNC environment for server {SERVER_IP} using Linux commands...")
        
        # Step 1: Clean up existing processes
        logger.info("Cleaning up existing processes...")
        cleanup_processes()
        time.sleep(2)
        
        # Step 2: Execute the bash commands
        logger.info("Executing Linux commands...")
        bash_success = execute_bash_commands()
        
        if not bash_success:
            logger.error("Bash command execution failed, trying Python approach...")
            return setup_novnc_python_fallback()
        
        # Step 3: Verify the setup
        logger.info("Verifying noVNC setup...")
        time.sleep(5)  # Give services time to start
        
        # Check if display is available
        try:
            result = subprocess.run(["xdpyinfo", "-display", ":99"], 
                                  capture_output=True, timeout=10)
            if result.returncode == 0:
                logger.info("Virtual display :99 is available")
            else:
                logger.error("Virtual display :99 is not responding")
                return False
        except Exception as e:
            logger.warning(f"Could not verify display: {e}")
        
        # Check VNC server
        vnc_accessible = check_port_accessible('localhost', VNC_PORT)
        if vnc_accessible:
            logger.info(f"VNC server accessible on port {VNC_PORT}")
            vnc_server_running = True
        else:
            logger.error(f"VNC server not accessible on port {VNC_PORT}")
        
        # Check noVNC web interface
        novnc_accessible = check_port_accessible('localhost', NOVNC_PORT)
        if novnc_accessible:
            logger.info(f"noVNC web interface accessible on port {NOVNC_PORT}")
            logger.info(f"Access via: {NOVNC_URL}")
        else:
            logger.error(f"noVNC web interface not accessible on port {NOVNC_PORT}")
        
        # Final status
        success = vnc_accessible  # At minimum, VNC should be accessible
        if success:
            logger.info("noVNC environment setup completed successfully!")
            logger.info(f"VNC Server: {SERVER_IP}:{VNC_PORT}")
            logger.info(f"noVNC Interface: {NOVNC_URL}")
        else:
            logger.error("noVNC environment setup failed")
        
        return success
        
    except Exception as e:
        logger.error(f"Failed to setup noVNC: {str(e)}")
        return False

def setup_novnc_python_fallback():
    """Fallback Python implementation for noVNC setup"""
    global novnc_processes, vnc_server_running
    
    logger.info("🔄 Using Python fallback for noVNC setup...")
    
    try:
        # Start Xvfb
        logger.info("Starting Xvfb...")
        xvfb_process = subprocess.Popen([
            "Xvfb", ":99", 
            "-screen", "0", "1366x768x24",
            "-ac", "+extension", "GLX", "+render", "-noreset"
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid)
        novnc_processes.append(xvfb_process)
        time.sleep(3)
        
        # Set display
        os.environ["DISPLAY"] = ":99"
        logger.info(f"🖥️ DISPLAY set to: {os.environ['DISPLAY']}")
        
        # Start Fluxbox
        logger.info("🪟 Starting Fluxbox...")
        fluxbox_env = os.environ.copy()
        fluxbox_env["DISPLAY"] = ":99"
        fluxbox_process = subprocess.Popen(
            ["fluxbox"], env=fluxbox_env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid
        )
        novnc_processes.append(fluxbox_process)
        time.sleep(2)
        
        # Start x11vnc
        logger.info("Starting x11vnc server...")
        vnc_process = subprocess.Popen([
            "x11vnc", "-display", ":99", "-nopw", "-forever", 
            "-shared", "-xdamage", "-quiet"
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid)
        novnc_processes.append(vnc_process)
        vnc_server_running = True
        time.sleep(3)
        
        # Try to start noVNC proxy
        novnc_path = find_novnc_path()
        if novnc_path and novnc_path != "system_service":
            logger.info("Starting noVNC proxy...")
            novnc_proxy_path = os.path.join(novnc_path, "utils", "novnc_proxy")
            if os.path.exists(novnc_proxy_path):
                novnc_process = subprocess.Popen([
                    novnc_proxy_path, "--vnc", f"localhost:{VNC_PORT}", "--listen", str(NOVNC_PORT)
                ], cwd=novnc_path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid)
                novnc_processes.append(novnc_process)
        
        active_processes = len([p for p in novnc_processes if p and p.poll() is None])
        logger.info(f"🐍 Python fallback setup complete! ({active_processes} processes running)")
        return active_processes > 0
        
    except Exception as e:
        logger.error(f"❌ Python fallback failed: {e}")
        return False

def check_port_accessible(host: str, port: int) -> bool:
    """Check if a port is accessible"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        result = sock.connect_ex((host, port))
        sock.close()
        return result == 0
    except Exception:
        return False

def get_novnc_status() -> Dict[str, Any]:
    """Get current status of noVNC environment"""
    active_processes = len([p for p in novnc_processes if p and p.poll() is None])
    
    # Test port accessibility
    vnc_accessible = check_port_accessible('localhost', VNC_PORT)
    novnc_accessible = check_port_accessible('localhost', NOVNC_PORT)
    
    status = {
        "active": active_processes > 0 or vnc_accessible,
        "processes_running": active_processes,
        "total_processes": len(novnc_processes),
        "vnc_server": vnc_server_running,
        "display": os.getenv("DISPLAY"),
        "server_ip": SERVER_IP,
        "ports": {
            f"vnc_{VNC_PORT}": vnc_accessible,
            f"novnc_{NOVNC_PORT}": novnc_accessible
        },
        "urls": {
            "vnc_direct": f"vnc://{SERVER_IP}:{VNC_PORT}",
            "novnc_web": NOVNC_URL
        },
        "novnc_path": _novnc_path_cache,  # Use cached value instead of calling find_novnc_path()
        "bash_commands_used": True
    }
    
    return status


def _novnc_linux_supported() -> bool:
    return platform.system() != "Windows"


def _novnc_unavailable_status() -> Dict[str, Any]:
    """Stable noVNC status payload when the service is not available on this host."""
    return {
        "active": False,
        "available": False,
        "platform": platform.system().lower(),
        "reason": "noVNC remote desktop is only supported on Linux hosts",
        "processes_running": 0,
        "total_processes": 0,
        "vnc_server": False,
        "display": os.getenv("DISPLAY"),
        "server_ip": SERVER_IP,
        "ports": {
            f"vnc_{VNC_PORT}": False,
            f"novnc_{NOVNC_PORT}": False,
        },
        "urls": {
            "vnc_direct": f"vnc://{SERVER_IP}:{VNC_PORT}",
            "novnc_web": NOVNC_URL,
        },
        "novnc_path": None,
        "bash_commands_used": False,
    }


# Register cleanup on exit
atexit.register(cleanup_processes)
if platform.system() != "Windows":
    signal.signal(signal.SIGTERM, lambda signum, frame: cleanup_processes())
    signal.signal(signal.SIGINT, lambda signum, frame: cleanup_processes())

# Import enhanced analytics service with validation fix
analytics_available = False
analytics_error = None

try:
    # Try to import the updated analytics service first
    from core.audit.analytics_service import (
        AnalyticsTestRequest, start_analytics_test, get_job_status, 
        get_job_results, download_results, cleanup_job, 
        get_job_logs, stream_job_logs, job_status, job_results, job_logs
    )
    
    # Try to import enhanced features if available
    try:
        from core.audit.analytics_service import (
            EnhancedAnalyticsTestRequest,
            enhanced_analytics_test_with_validation_fix
        )
        enhanced_features_available = True
        logger.info("Enhanced Analytics service with validation fix imported successfully")
    except ImportError:
        # Define enhanced request model for compatibility
        class EnhancedAnalyticsTestRequest(BaseModel):
            url: str
            test_type: str = "full_test"
            headless: bool = True
            debug_mode: bool = False
            enable_screenshots: bool = False
            force_gui: bool = False
            timeout: int = 30
            enhanced_validation: bool = True
        
        enhanced_features_available = False
        logger.info("Analytics service imported successfully (enhanced features not available)")
    
    analytics_available = True
    
except ImportError as e:
    analytics_available = False
    enhanced_features_available = False
    analytics_error = str(e)
    logger.warning(f"⚠️ Analytics service import failed: {e}")
    
    # Define minimal models for compatibility
    class AnalyticsTestRequest(BaseModel):
        base_url: str = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/"
        entry_url: str = "https://xerabank.xerago.com/"
        headless: Optional[bool] = None
    
    class EnhancedAnalyticsTestRequest(BaseModel):
        url: str
        test_type: str = "full_test"
        headless: bool = True
        debug_mode: bool = False
        enable_screenshots: bool = False
        force_gui: bool = False
        timeout: int = 30
        enhanced_validation: bool = True

# Create FastAPI app
app = FastAPI(
    title="Project Management API with Adobe AEP Integration + Enhanced noVNC + XRapper Analytics",
    description="A comprehensive project management system with KPI tracking, Adobe AEP integration, enhanced noVNC support, XRapper Analytics Validation, and analytics testing with validation fix",
    version="1.4.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

register_exception_handlers(app)


@app.on_event("startup")
async def startup_scheduler_event():
    """Start server-side audit scheduler loop."""
    from core.jobs.audit_runtime_mode import PROCESS_FASTAPI, log_audit_runtime_mode
    from core.jobs.audit_task_config import durable_orchestration_enabled
    from core.realtime.audit_progress_bridge import AuditProgressBridge
    from core.realtime.websocket_manager import websocket_manager

    try:
        log_audit_runtime_mode(process=PROCESS_FASTAPI)
    except Exception as runtime_exc:
        logger.warning("AUDIT_RUNTIME_MODE log failed: %s", runtime_exc)

    websocket_manager.register_main_loop(asyncio.get_running_loop())

    if database_available:
        try:
            # Always run schema bootstrap on service startup (including additive column fixes).
            create_db_and_tables()
            from db.migration.add_deploy_request_governance_columns import (
                ensure_deploy_request_governance_columns,
            )

            ensure_deploy_request_governance_columns(engine)
            from db.migration.add_audit_last_progress_at import (
                ensure_audit_last_progress_at_column,
            )

            ensure_audit_last_progress_at_column(engine)
            from db.migration.ensure_interaction_management_columns import (
                ensure_interaction_management_entry_columns,
            )

            ensure_interaction_management_entry_columns(engine)
            from core.governance.deploy_run_reconciliation import (
                run_startup_deploy_reconciliation,
            )

            # A fresh process has no live background heals: anything still
            # 'implementing'/'running' is dead and must surface as failed (P4).
            run_startup_deploy_reconciliation()
            try:
                from core.jobs.audit_reaper import reap_orphaned_running_audits

                reaper_result = reap_orphaned_running_audits()
                logger.info(
                    "Audit orphan reaper: failed=%s handed=%s",
                    len(reaper_result.get("failed") or []),
                    len(reaper_result.get("handed_to_watchdog") or []),
                )
            except Exception as reaper_err:
                logger.warning("Audit orphan reaper skipped: %s", reaper_err)
            from core.heal.interaction_config import bootstrap_heal_interaction_mappings
            from core.audit.interaction_filter_service import bootstrap_audit_interaction_filters
            from core.contract.blueprint.registry import bootstrap_tracking_blueprint_registry

            inserted = bootstrap_heal_interaction_mappings()
            if inserted:
                logger.info("Seeded %s heal interaction mapping rows", inserted)
            filter_inserted = bootstrap_audit_interaction_filters()
            if filter_inserted:
                logger.info("Seeded %s audit interaction filter rows", filter_inserted)
            from core.interaction_management import bootstrap_interaction_management

            management_inserted = bootstrap_interaction_management()
            if management_inserted:
                logger.info("Seeded %s interaction management rows", management_inserted)
            blueprint_inserted = bootstrap_tracking_blueprint_registry()
            if blueprint_inserted:
                logger.info("Seeded %s tracking blueprint rows", blueprint_inserted)
        except Exception as e:
            logger.exception(f"Database bootstrap failed during startup: {e}")

    if not audit_scheduler_available:
        logger.warning("Audit scheduler is unavailable; scheduled audits will not run via API loop.")
    else:
        from core.jobs.audit_task_config import schedule_api_loop_enabled

        if schedule_api_loop_enabled():
            try:
                stop_event = asyncio.Event()
                app.state.audit_scheduler_stop_event = stop_event
                app.state.audit_scheduler_task = asyncio.create_task(scheduler_loop(stop_event))
                logger.info("Audit scheduler API loop started successfully")
                try:
                    from core.jobs.audit_schedule_health import log_schedule_runtime_health

                    await asyncio.to_thread(log_schedule_runtime_health, force=True)
                except Exception as health_exc:
                    logger.warning("Audit schedule runtime health probe failed: %s", health_exc)
            except Exception as e:
                logger.exception(f"Failed to start audit scheduler: {e}")
        else:
            logger.info(
                "Audit scheduler API loop disabled (AUDIT_SCHEDULE_API_LOOP_ENABLED=0); "
                "use Celery Beat audit.sweep_due_schedules for due schedules"
            )
            try:
                from core.jobs.audit_schedule_health import (
                    log_schedule_runtime_health,
                    schedule_runtime_monitor_loop,
                )

                await asyncio.to_thread(log_schedule_runtime_health, force=True)
                monitor_stop = asyncio.Event()
                app.state.audit_schedule_monitor_stop_event = monitor_stop
                app.state.audit_schedule_monitor_task = asyncio.create_task(
                    schedule_runtime_monitor_loop(monitor_stop)
                )
                logger.info("Audit schedule runtime monitor started")
            except Exception as e:
                logger.exception("Failed to start audit schedule runtime monitor: %s", e)

    if durable_orchestration_enabled():
        try:
            bridge = AuditProgressBridge()
            if bridge.start():
                bridge_stop_event = asyncio.Event()
                app.state.audit_progress_bridge = bridge
                app.state.audit_progress_bridge_stop_event = bridge_stop_event
                app.state.audit_progress_bridge_task = asyncio.create_task(
                    bridge.run_forever(
                        bridge_stop_event,
                        on_message_async=lambda msg: websocket_manager.broadcast(
                            str(msg.get("audit_session_id") or ""),
                            msg,
                        ),
                    )
                )
                logger.info("Audit progress bridge started successfully")
        except Exception as e:
            logger.warning(f"Audit progress bridge startup warning: {e}")


@app.on_event("shutdown")
async def shutdown_scheduler_event():
    """Stop server-side audit scheduler loop and quick scan browser pool cleanly."""
    try:
        stop_event = getattr(app.state, "audit_scheduler_stop_event", None)
        task = getattr(app.state, "audit_scheduler_task", None)
        if stop_event:
            stop_event.set()
        if task:
            await task
        logger.info("Audit scheduler stopped successfully")
    except Exception as e:
        logger.warning(f"Audit scheduler shutdown warning: {e}")

    try:
        monitor_stop = getattr(app.state, "audit_schedule_monitor_stop_event", None)
        monitor_task = getattr(app.state, "audit_schedule_monitor_task", None)
        if monitor_stop:
            monitor_stop.set()
        if monitor_task:
            await monitor_task
        logger.info("Audit schedule runtime monitor stopped successfully")
    except Exception as e:
        logger.warning(f"Audit schedule runtime monitor shutdown warning: {e}")

    try:
        bridge_stop_event = getattr(app.state, "audit_progress_bridge_stop_event", None)
        bridge_task = getattr(app.state, "audit_progress_bridge_task", None)
        bridge = getattr(app.state, "audit_progress_bridge", None)
        if bridge_stop_event:
            bridge_stop_event.set()
        if bridge_task:
            await bridge_task
        if bridge:
            bridge.stop()
        logger.info("Audit progress bridge stopped successfully")
    except Exception as e:
        logger.warning(f"Audit progress bridge shutdown warning: {e}")

    try:
        from core.quick_scan.runner import shutdown_quick_scan_worker

        await asyncio.to_thread(shutdown_quick_scan_worker)
    except Exception as e:
        logger.warning(f"Quick scan browser worker shutdown warning: {e}")

# ---------------------------------------------------------------------------
# Minimal fallback routes (when DB/routers fail to import, e.g., missing sqlmodel)
# This prevents the frontend from breaking with 404 on /api/login and SSO probes.
# ---------------------------------------------------------------------------

if not routers_available:
    # region agent log
    _agent_dbg(
        "H4",
        "backend/main.py:fallback_routes",
        "Enabling fallback /api routes because routers_available=False (likely missing sqlmodel).",
        {"routers_available": False, "sys_executable": sys.executable, "pid": os.getpid()},
        runId="post-fix",
    )
    # endregion

    class _FallbackLoginRequest(BaseModel):
        email: str
        password: str

    @app.post("/api/login", tags=["Users"])
    async def fallback_login(payload: _FallbackLoginRequest):
        # NOTE: demo-only fallback, no DB. Do not log passwords.
        expected_password = (os.getenv("DEFAULT_ADMIN_PASSWORD") or "").strip()
        if (
            expected_password
            and payload.email == os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com")
            and payload.password == expected_password
        ):
            return {"id": 1, "name": "Admin User", "email": payload.email, "role": "admin"}
        raise HTTPException(status_code=401, detail="Invalid email or password")

    @app.get("/api/public/sso/providers", tags=["SSO"])
    async def fallback_sso_providers():
        # Return at least one active provider so the UI can show the SSO section/button in local demo.
        return {
            "success": True,
            "providers": [
                {
                    "id": "local-saml",
                    "name": "saml",
                    "display_name": "SSO (SAML)",
                    "protocol": "SAML",
                    "is_active": True,
                    "is_default": True,
                    "is_connected": True,
                    "login_url": os.getenv("VITE_SSO_URL") or None,
                }
            ],
        }

# region agent log
try:
    route_paths = []
    for r in getattr(app, "routes", []):
        p = getattr(r, "path", None)
        if p:
            route_paths.append(p)
    _agent_dbg(
        "H2",
        "backend/main.py:app_created",
        "App created; initial routes snapshot",
        {"route_count": len(route_paths), "sample_routes": route_paths[:25]},
    )
except Exception as e:
    _agent_dbg("H2", "backend/main.py:app_created", "Failed to snapshot routes", {"error": str(e)})
# endregion

# Add CORS middleware
# Origins are hardcoded so no .env variable is required.
# Add any new frontend host to this list.
ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
    "https://truemeasuredev.xerago.com",
    "https://truemeasure.xerago.com",
    "https://tagkpidev-api.xerago.com",
    "https://tagkpitest-api.xerago.com",
    "https://xelera-api.xerago.com",
    "https://truemeasuretest.xerago.com",
    "https://truemeasuredemo.xerago.com",
    "http://truemeasuredemo.xerago.com",
    "https://autoanalyticskotak.xerago.com",
    "https://autoanalytics.xerago.com",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    # Cache-Control and Pragma are sent by polling requests; must be allowed or preflight returns 400.
    allow_headers=["Content-Type", "Authorization", "Cache-Control", "Pragma", "X-Requested-With"],
    expose_headers=["Content-Type", "Authorization", "X-Request-ID"],
)

from middleware.request_logging import ApiRequestLoggingMiddleware

LABEL_NOVNC_IS_NOT_AVAILABLE_ON_WINDOWS_HOSTS = "noVNC is not available on Windows hosts"
API_V1_NOVNC_STATUS = "/api/v1/novnc/status"

app.add_middleware(ApiRequestLoggingMiddleware)

# Add Session middleware (required for SQLAdmin authentication)
app.add_middleware(
    SessionMiddleware,
    secret_key=_jwt_secret(),
    max_age=86400,  # 24 hours
    same_site="lax"
)

# Startup event
# @app.on_event("startup")
# async def startup_event():
#     try:
#         if database_available:
#             logger.info( "🗄️ Creating database tables...")
#             create_db_and_tables()
#             logger.info( " Database tables created successfully!")
            
#             if routers_available:
#                 logger.info( "🔌 Initializing sample data...")
#                 db = next(get_db())
#                 base_routes.init_sample_data(db)
#                 logger.info( " Sample data initialized successfully!")
        
#         # Setup noVNC using Linux commands
#         if platform.system() != "Windows":
#             logger.info( "🔧 Setting up noVNC environment using Linux commands...")
#             setup_success = setup_novnc()
#             if setup_success:
#                 logger.info( " noVNC setup completed successfully with Linux commands")
#             else:
#                 logger.warning( "⚠️ noVNC setup failed, analytics may run in headless mode only")
        
#         # Initialize XRapper Analytics Validation
#         if validation_available:
#             logger.info( " XRapper Analytics Validation service initialized")
        
#     except Exception as e:
#         logger.error( f"❌ Error during startup: {str(e)}")

# @app.on_event("shutdown")
# async def shutdown_event():
#     logger.info(🛑 Application shutting down...)
#     cleanup_processes()

# Setup admin if available
if admin_available:
    try:
        admin = setup_admin(app)
        logger.info("✅ Admin panel setup completed successfully")
        port = os.getenv('PORT', '8000')
        logger.info(f"   Admin panel available at: http://localhost:{port}/admin")
    except Exception as e:
        logger.error(f"❌ Failed to setup admin panel: {e}")
        logger.exception("Full error traceback:")
        admin_available = False
else:
    logger.warning(
        "⚠️ Admin panel not available (admin_available=False). "
        f"sys_executable={sys.executable}"
    )

# Include routers if available
if routers_available:
    for _routes in (
        base_routes,
        quick_scan_routes,
        mapping_routes,
        ops_dashboard_routes,
        autotag_routes,
        heal_interaction_routes,
        heal_history_routes,
        audit_interaction_filter_routes,
        interaction_management_routes,
        tracking_blueprint_routes,
        diagnosis_routes,
        deploy_credentials_routes,
        deploy_request_routes,
        app_integration_routes,
        white_label_routes,
    ):
        if _routes is not None:
            app.include_router(_routes.router)
            public_router = getattr(_routes, "public_router", None)
            if public_router is not None:
                app.include_router(public_router)
    logger.info(" Base routers included successfully")
    _agent_dbg(
        "H3",
        "backend/main.py:include_router",
        "Included base/mapping/autotag routers",
        {"routers_available": True},
    )
else:
    _agent_dbg(
        "H3",
        "backend/main.py:include_router",
        "Skipped including routers (routers_available=False) => API routes like /api/login will 404",
        {"routers_available": False, "sys_executable": sys.executable, "pid": os.getpid()},
    )

# region agent log
try:
    route_paths = []
    for r in getattr(app, "routes", []):
        p = getattr(r, "path", None)
        if p:
            route_paths.append(p)
    _agent_dbg(
        "H3",
        "backend/main.py:routes_after_include",
        "Routes snapshot after include_router decisions",
        {
            "route_count": len(route_paths),
            "has_api_login": ("/api/login" in route_paths),
            "has_sso_providers": ("/api/public/sso/providers" in route_paths),
            "sample_routes": route_paths[:40],
        },
    )
except Exception as e:
    _agent_dbg("H3", "backend/main.py:routes_after_include", "Failed to snapshot routes", {"error": str(e)})
# endregion

if adobe_router_available:
    app.include_router(adobe_aep_routes.router)
    logger.info(" Adobe AEP Router included successfully")

# Include XRapper Analytics Validation Router
if validation_available:
    app.include_router(validation_router)
    logger.info(" XRapper Analytics Validation Router included successfully")

# Celery integration removed - no longer needed
logger.info("Celery integration removed - using direct async processing")

# Include WebSocket routes for realtime audit tracking
try:
    from controllers.websocket_controller import router as websocket_router
    app.include_router(websocket_router)
    logger.info("WebSocket Router included successfully")
except ImportError as e:
    logger.warning(f"WebSocket Router not available: {e}")

# Enhanced analytics test function for compatibility
async def enhanced_analytics_test(request: EnhancedAnalyticsTestRequest, job_id: str):
    """Enhanced analytics test function (compatibility wrapper)"""
    
    if enhanced_features_available and 'enhanced_analytics_test_with_validation_fix' in globals():
        # Use the enhanced function if available
        return await enhanced_analytics_test_with_validation_fix(request, job_id)
    else:
        # Fallback to regular analytics test
        try:
            # Convert enhanced request to basic request
            base_url = request.url.rsplit('/', 1)[0] + '/' if request.url.count('/') > 2 else request.url
            basic_request = AnalyticsTestRequest(
                base_url=base_url,
                entry_url=request.url,
                headless=request.headless
            )
            
            # Import the background task functions
            from core.audit.analytics_service import run_analytics_test
            
            # Run the test with enhanced features if available
            await run_analytics_test(
                job_id=job_id,
                base_url=basic_request.base_url,
                entry_url=basic_request.entry_url,
                headless=request.headless,
                enhanced_request=request if enhanced_features_available else None
            )
            
            # Return results if available
            if job_id in job_results:
                return job_results[job_id]
            else:
                return {"error": "Test failed", "job_id": job_id}
                
        except Exception as e:
            return {"error": str(e), "job_id": job_id}

# Debug validation test function
async def debug_validation_test(request: EnhancedAnalyticsTestRequest, job_id: str):
    """Debug validation step by step"""
    
    try:
        if not analytics_available:
            return {"error": "Analytics service not available"}
            
        from core.audit.analytics_service import job_logs, job_status, job_results, add_job_log
        
        job_status[job_id] = "running"
        
        add_job_log(job_id, "INFO", "🔍 Starting debug validation test")
        add_job_log(job_id, "INFO", f"Target URL: {request.url}")
        add_job_log(job_id, "INFO", f"Platform: {platform.system()}")
        add_job_log(job_id, "INFO", f"Display: {os.getenv('DISPLAY')}")
        
        # Step 1: Check config files
        add_job_log(job_id, "INFO", "📁 Step 1: Checking configuration files...")
        
        config_paths_to_check = [
            os.path.dirname(os.path.abspath(__file__)),  # Same directory as script
            os.getcwd(),                                 # Current working directory
            "./config/",                                 # Relative config path
            "./xdr_json/",                              # Relative xdr path
            "/app/config/",                             # Docker config path
        ]
        
        config_found = False
        
        for config_path in config_paths_to_check:
            add_job_log(job_id, "INFO", f"🔍 Checking path: {config_path}")
            
            xdr_output_path = os.path.join(config_path, "xdr_output.json")
            xdr_path = os.path.join(config_path, "xdr.json")
            
            if os.path.exists(xdr_output_path) and os.path.exists(xdr_path):
                add_job_log(job_id, "INFO", f" Found config files at: {config_path}")
                config_found = True
                
                try:
                    with open(xdr_output_path, "r", encoding="utf-8") as f:
                        xdr_output = json.load(f)
                    add_job_log(job_id, "INFO", f" Loaded xdr_output.json: {len(xdr_output)} items")
                    
                    with open(xdr_path, "r", encoding="utf-8") as f:
                        xdr_data = json.load(f)
                    add_job_log(job_id, "INFO", f" Loaded xdr.json: {len(xdr_data)} items")
                    
                    break
                    
                except Exception as e:
                    add_job_log(job_id, "ERROR", f"❌ Failed to parse config files: {str(e)}")
                    continue
            else:
                if os.path.exists(config_path):
                    try:
                        files = [f for f in os.listdir(config_path) if f.endswith('.json')]
                        add_job_log(job_id, "INFO", f"📁 Found JSON files in {config_path}: {files}")
                    except Exception as e:
                        add_job_log(job_id, "INFO", f"📁 Cannot list files in: {config_path} - {str(e)}")
                else:
                    add_job_log(job_id, "INFO", f"📁 Path doesn't exist: {config_path}")
        
        if not config_found:
            add_job_log(job_id, "ERROR", "❌ No valid config files found in any location")
            add_job_log(job_id, "ERROR", "💡 Solution: Place xdr_output.json and xdr.json in the same directory as main.py")
            job_status[job_id] = "failed"
            job_results[job_id] = {
                "error": "Configuration files not found",
                "checked_paths": config_paths_to_check,
                "solution": "Place config files in script directory"
            }
            return
        
        # Continue with remaining debug steps...
        job_status[job_id] = "completed"
        add_job_log(job_id, "SUCCESS", "🔍 Debug validation test completed")
        
    except Exception as e:
        add_job_log(job_id, "ERROR", f"❌ Debug test failed: {str(e)}")
        import traceback
        add_job_log(job_id, "ERROR", f"Debug traceback: {traceback.format_exc()}")
        job_status[job_id] = "failed"

# Add analytics endpoints if available
if analytics_available:
    @app.post("/api/v1/analytics/test", tags=["📊 Analytics Testing"])
    async def analytics_test_endpoint(request: AnalyticsTestRequest, background_tasks: BackgroundTasks):
        """🚀 Start Adobe Analytics testing (will use validation fix if available)"""
        # Ensure display is set for GUI browser
        if not os.getenv("DISPLAY"):
            os.environ["DISPLAY"] = ":99"
        
        return await start_analytics_test(request, background_tasks)
    
    @app.post("/api/v1/analytics/enhanced-test", tags=["📊 Enhanced Analytics"])
    async def enhanced_analytics_test_endpoint(request: EnhancedAnalyticsTestRequest, background_tasks: BackgroundTasks):
        """🚀 Enhanced Analytics Test with GUI Support and Validation Fix"""
        job_id = str(uuid.uuid4())
        
        # Force GUI mode for better validation
        if not request.force_gui and not request.headless:
            request.force_gui = True
        
        # Use enhanced test with validation fix
        background_tasks.add_task(enhanced_analytics_test, request, job_id)
        
        return {
            "job_id": job_id,
            "status": "started",
            "message": "Enhanced analytics test started with validation improvements",
            "gui_mode": request.force_gui or not request.headless,
            "debug_mode": request.debug_mode,
            "validation_fix_enabled": enhanced_features_available,
            "novnc_url": NOVNC_URL if platform.system() != "Windows" else None
        }
    
    @app.post("/api/v1/analytics/validation-test", tags=["📊 Analytics Validation"])
    async def validation_test_endpoint(request: EnhancedAnalyticsTestRequest, background_tasks: BackgroundTasks):
        """🎯 Validation-focused analytics test with GUI mode and validation fix"""
        
        # Force validation-optimized settings
        validation_request = EnhancedAnalyticsTestRequest(
            url=request.url,
            test_type=request.test_type,
            headless=False,  # Always use GUI for validation
            force_gui=True,
            debug_mode=True,
            enable_screenshots=True,
            enhanced_validation=True,
            timeout=request.timeout
        )
        
        job_id = str(uuid.uuid4())
        
        # Use enhanced analytics test
        background_tasks.add_task(enhanced_analytics_test, validation_request, job_id)
        
        return {
            "job_id": job_id,
            "status": "started",
            "message": "Validation test started with GUI mode and fixes",
            "gui_mode": True,
            "validation_focused": True,
            "validation_fix_enabled": enhanced_features_available,
            "original_headless": request.headless,
            "forced_gui": True,
            "novnc_url": NOVNC_URL if platform.system() != "Windows" else None,
            "note": "This test forces GUI mode for better validation results"
        }
    
    @app.post("/api/v1/analytics/debug-validation", tags=["🔍 Debug Analytics"])
    async def debug_validation_endpoint(request: EnhancedAnalyticsTestRequest, background_tasks: BackgroundTasks):
        """🔍 Debug validation issues step by step"""
        
        job_id = str(uuid.uuid4())
        
        # Force GUI mode and debug mode
        debug_request = EnhancedAnalyticsTestRequest(
            url=request.url,
            test_type=request.test_type,
            headless=False,  # Force GUI
            force_gui=True,
            debug_mode=True,
            enable_screenshots=True,
            enhanced_validation=True,
            timeout=60  # Longer timeout for debugging
        )
        
        # Run debug validation
        background_tasks.add_task(debug_validation_test, debug_request, job_id)
        
        return {
            "job_id": job_id,
            "status": "started",
            "message": "Debug validation test started",
            "debug_mode": True,
            "gui_mode": True,
            "novnc_url": NOVNC_URL,
            "note": "Check logs for detailed validation debugging information"
        }
    
    @app.get("/api/v1/analytics/status/{job_id}", tags=["📊 Analytics Testing"])
    async def analytics_status_endpoint(job_id: str):
        """📋 Check the status of a running analytics test job"""
        return await get_job_status(job_id)
    
    @app.get("/api/v1/analytics/results/{job_id}", tags=["📊 Analytics Testing"])
    async def analytics_results_endpoint(job_id: str):
        """📈 Get the results of a completed analytics test job"""
        return await get_job_results(job_id)
        
    @app.get("/api/v1/analytics/results/{job_id}/download", tags=["📊 Analytics Testing"])
    async def analytics_download_endpoint(job_id: str):
        """📥 Download results as JSON files"""
        return await download_results(job_id)
        
    @app.delete("/api/v1/analytics/cleanup/{job_id}", tags=["📊 Analytics Testing"])
    async def analytics_cleanup_endpoint(job_id: str):
        """🗑️ Clean up job data to free memory"""
        return await cleanup_job(job_id)
        
    @app.get("/api/v1/analytics/logs/{job_id}", tags=["📊 Analytics Testing"])
    async def analytics_logs_endpoint(job_id: str, limit: int = 100):
        """📝 Get logs for a specific job"""
        return await get_job_logs(job_id, limit)
        
    @app.get("/api/v1/analytics/logs/{job_id}/stream", tags=["📊 Analytics Testing"])
    async def analytics_stream_endpoint(job_id: str):
        """🔄 Stream logs in real-time using Server-Sent Events (SSE)"""
        return await stream_job_logs(job_id)

    logger.info("Analytics endpoints with validation fix and debugging included successfully")

# Enhanced noVNC Management Endpoints (always registered; Linux-only actions)
@app.post("/api/v1/novnc/start", tags=["🖥️ noVNC Management"])
async def start_novnc_endpoint():
    """🚀 Start noVNC environment using Linux commands"""
    if not _novnc_linux_supported():
        return {
            "success": False,
            "message": LABEL_NOVNC_IS_NOT_AVAILABLE_ON_WINDOWS_HOSTS,
            "status": _novnc_unavailable_status(),
            "linux_commands_used": False,
        }
    success = setup_novnc()
    status = get_novnc_status()

    return {
        "success": success,
        "message": "noVNC environment started using Linux commands" if success else "Failed to start noVNC",
        "status": status,
        "linux_commands_used": True,
        "access_urls": {
            "web_interface": NOVNC_URL,
            "vnc_direct": f"vnc://{SERVER_IP}:{VNC_PORT}"
        }
    }


@app.post("/api/v1/novnc/restart", tags=["🖥️ noVNC Management"])
async def restart_novnc_endpoint():
    """🔄 Restart noVNC environment using Linux commands"""
    if not _novnc_linux_supported():
        return {
            "success": False,
            "message": LABEL_NOVNC_IS_NOT_AVAILABLE_ON_WINDOWS_HOSTS,
            "status": _novnc_unavailable_status(),
            "linux_commands_used": False,
        }
    cleanup_processes()
    time.sleep(3)
    success = setup_novnc()
    status = get_novnc_status()

    return {
        "success": success,
        "message": "noVNC environment restarted using Linux commands" if success else "Failed to restart noVNC",
        "status": status,
        "linux_commands_used": True
    }


@app.post("/api/v1/novnc/stop", tags=["🖥️ noVNC Management"])
async def stop_novnc_endpoint():
    """🛑 Stop noVNC environment using Linux commands"""
    if not _novnc_linux_supported():
        return {
            "success": False,
            "message": LABEL_NOVNC_IS_NOT_AVAILABLE_ON_WINDOWS_HOSTS,
            "status": _novnc_unavailable_status(),
            "linux_commands_used": False,
        }
    cleanup_processes()
    return {
        "success": True,
        "message": "noVNC environment stopped using Linux commands",
        "status": get_novnc_status(),
        "linux_commands_used": True
    }


@app.get(API_V1_NOVNC_STATUS, tags=["🖥️ noVNC Management"])
async def novnc_status_endpoint():
    """📊 Get noVNC environment status"""
    if not _novnc_linux_supported():
        return _novnc_unavailable_status()
    return get_novnc_status()


@app.get("/api/v1/novnc/info", tags=["🖥️ noVNC Management"])
async def novnc_info_endpoint():
    """ℹ️ Get noVNC environment information"""
    status = _novnc_unavailable_status() if not _novnc_linux_supported() else get_novnc_status()
    return {
        "service": "Enhanced noVNC Remote Desktop Service with Linux Commands",
        "description": "Provides web-based VNC access to virtual display using Linux commands for setup",
        "novnc_installation": find_novnc_path() if _novnc_linux_supported() else None,
        "display": os.getenv("DISPLAY"),
        "server_ip": SERVER_IP,
        "status": status,
        "urls": {
            "web_interface": NOVNC_URL,
            "vnc_direct": f"vnc://{SERVER_IP}:{VNC_PORT}"
        },
        "linux_commands_integration": _novnc_linux_supported(),
        "endpoints": {
            "start": "/api/v1/novnc/start",
            "restart": "/api/v1/novnc/restart",
            "stop": "/api/v1/novnc/stop",
            "status": API_V1_NOVNC_STATUS,
            "info": "/api/v1/novnc/info",
            "connect": "/api/v1/novnc/connect"
        }
    }


@app.get("/api/v1/novnc/connect", tags=["🖥️ noVNC Management"])
async def novnc_connect_endpoint():
    """🔗 Get noVNC connection information"""
    status = _novnc_unavailable_status() if not _novnc_linux_supported() else get_novnc_status()

    return {
        "server_ip": SERVER_IP,
        "novnc_url": NOVNC_URL,
        "vnc_direct": f"vnc://{SERVER_IP}:{VNC_PORT}",
        "status": status,
        "linux_commands_used": _novnc_linux_supported(),
        "instructions": {
            "web_access": f"Open {NOVNC_URL} in your browser",
            "vnc_client": f"Connect VNC client to {SERVER_IP}:{VNC_PORT}",
            "note": "No password required for VNC connection"
        }
    }

logger.info("Enhanced noVNC management endpoints included successfully")

# Try to mount Adobe AEP app
try:
    from app import app as adobe_app
    app.mount("/adobe", adobe_app)
    adobe_status = "active"
    logger.info("Adobe AEP Integration mounted successfully")
except ImportError as e:
    adobe_status = "disabled"
    logger.warning(f"Adobe AEP Integration disabled: {str(e)}")

# Set status variables
analytics_status = "active" if analytics_available else "disabled"
admin_status = "active" if admin_available else "disabled"
database_status = "active" if database_available else "disabled"
novnc_status = "active" if platform.system() != "Windows" else "not_available"
validation_status = "active" if validation_available else "disabled"

# Admin diagnostic endpoint
@app.get("/api/admin/status", tags=["Admin"])
def get_admin_status():
    """Check if admin panel is available and configured."""
    return {
        "admin_available": admin_available,
        "admin_status": admin_status,
        "admin_url": "/admin" if admin_available else None,
        "message": "Admin panel is available" if admin_available else "Admin panel is not available - check logs for details",
        "session_middleware": "configured"
    }

# Root endpoint
@app.get("/", tags=["Root"])
def read_root():
    """Root endpoint with API information including all integrations."""
    return {
        "message": "Welcome to Project Management API with Adobe AEP Integration + Enhanced noVNC + Linux Commands + XRapper Analytics + Validation Fix",
        "version": "1.4.0",
        "docs": "/docs",
        "admin": "/admin" if admin_status == "active" else None,
        "adobe_aep": "/adobe" if adobe_status == "active" else None,
        "adobe_api": "/api/adobe",
        "analytics": "/api/v1/analytics" if analytics_status == "active" else None,
        "analytics_info": "/api/v1/analytics/info" if analytics_status == "active" else None,
        "validation_test": "/api/v1/analytics/validation-test" if analytics_status == "active" else None,
        "debug_validation": "/api/v1/analytics/debug-validation" if analytics_status == "active" else None,
        "xrapper_validation": "/api/validation" if validation_status == "active" else None,
        "novnc_management": API_V1_NOVNC_STATUS,
        "remote_desktop": NOVNC_URL if novnc_status == "active" else None,
        "status": "running",
        "linux_commands_integration": True,
        "server_ip": SERVER_IP,
        "integrations": {
            "adobe_aep": {"status": adobe_status},
            "analytics_testing": {"status": analytics_status, "validation_fix": enhanced_features_available},
            "admin_panel": {"status": admin_status},
            "database": {"status": database_status},
            "novnc": {"status": novnc_status, "enhanced": True, "linux_commands": True, "url": NOVNC_URL},
            "xrapper_analytics": {"status": validation_status, "endpoint": "/api/validation"},
            "validation_fix": {"status": "active" if enhanced_features_available else "partial", "description": "Fixes Linux validation issues"}
        },
        "key_endpoints": {
            "analytics_validation": "/api/validation/validate-sync",
            "analytics_logs": "/api/validation/logs",
            "analytics_results": "/api/validation/results",
            "analytics_enhanced": "/api/v1/analytics/enhanced-test",
            "analytics_debug": "/api/v1/analytics/debug-validation",
            "novnc_control": API_V1_NOVNC_STATUS,
            "health_check": "/health"
        }
    }

# Health check endpoint
@app.get("/health", tags=["Health"])
def health_check():
    """Health check endpoint for monitoring with all integration statuses."""
    current_novnc_status = (
        get_novnc_status()
        if _novnc_linux_supported()
        else _novnc_unavailable_status()
    )
    
    return {
        "status": "healthy",
        "database": database_status,
        "adobe_aep_integration": adobe_status,
        "analytics_service": analytics_status,
        "novnc_service": "active" if current_novnc_status["active"] else "inactive",
        "admin_panel": admin_status,
        "xrapper_analytics": validation_status,
        "validation_fix": "active" if enhanced_features_available else "partial",
        "linux_commands": "active" if platform.system() != "Windows" else "not_available",
        "services": {
            "project_management": "healthy",
            "adobe_aep": adobe_status, 
            "analytics_testing": analytics_status,
            "database": database_status,
            "admin_panel": admin_status,
            "novnc": current_novnc_status,
            "xrapper_analytics": validation_status,
            "validation_fix": "active" if enhanced_features_available else "partial",
            "remote_desktop": NOVNC_URL if current_novnc_status["active"] else None
        },
        "analytics_endpoints": {
            "validate": "/api/validation/validate-sync",
            "logs": "/api/validation/logs", 
            "results": "/api/validation/results",
            "status": "/api/validation/status",
            "enhanced": "/api/v1/analytics/enhanced-test",
            "debug": "/api/v1/analytics/debug-validation"
        } if validation_status == "active" or analytics_status == "active" else None
    }

@app.get("/health/db", tags=["Health"])
async def database_health_check():
    """
    Check database connection health and pool status.
    Returns connection pool metrics and status.
    """
    try:
        from database import health_check
        return health_check()
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "error": str(e)
            }
        )

@app.get("/health/pool", tags=["Health"])
async def pool_status_check():
    """
    Get detailed connection pool status.
    Useful for monitoring and debugging.
    """
    try:
        from database import get_connection_pool_status
        return get_connection_pool_status()
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )

if __name__ == "__main__":
    import uvicorn
    
    # Get port from environment variable
    PORT = int(os.getenv('PORT', '8000'))
    
    logger.info("🚀 Starting Project Management API with all integrations...")
    logger.info( f"🖥️ Platform: {platform.system()}")
    logger.info( f"🐍 Python: {platform.python_version()}")
    logger.info( f"🎨 Adobe AEP Integration: {adobe_status}")
    logger.info( f"📊 Analytics Service: {analytics_status}")
    logger.info( f"⚙️ Admin Panel: {admin_status}")
    logger.info( f"🗄️ Database: {database_status}")
    logger.info( f"Validation Fix: {' Active' if enhanced_features_available else 'Partial'}")
    logger.info( f"🧠 XRapper Analytics: {validation_status}")
    logger.info( f"🖥️ Display: {os.getenv('DISPLAY', 'not_set')}")
    logger.info( f"🌐 Server IP: {SERVER_IP}")
    
    # Initialize noVNC path cache to prevent excessive logging
    if platform.system() != "Windows":
        logger.info("🔍 Initializing noVNC path cache...")
        find_novnc_path()  # This will populate the cache
    
    if platform.system() == "Windows":
        import asyncio
        logger.info( f"🔄 Event Loop Policy: {asyncio.get_event_loop_policy().__class__.__name__}")
    else:
        logger.info( f"🖥️ Enhanced Remote Desktop with Linux Commands: {NOVNC_URL}")
        logger.info( f"🖥️ VNC Port: {VNC_PORT}")
        logger.info("🖥️ noVNC Management: /api/v1/novnc")
        logger.info("⚡ Linux Commands Integration: Active")
    
    if analytics_status == "active":
        logger.info( f"🧪 Analytics: http://localhost:{PORT}/api/v1/analytics/info")
        logger.info( f"🎯 Validation Test: http://localhost:{PORT}/api/v1/analytics/validation-test")
        logger.info( f"🔍 Debug Validation: http://localhost:{PORT}/api/v1/analytics/debug-validation")
    
    if validation_status == "active":
        logger.info("🧠 XRapper Analytics Validation: /api/validation")
        logger.info("📊 Analytics Validation: /api/validation/validate-sync")
        logger.info("📋 Analytics Logs: /api/validation/logs")
        logger.info("📈 Analytics Results: /api/validation/results")
    
    logger.info( f"🌐 Server: http://localhost:{PORT}")
    logger.info( f"📚 API Docs: http://localhost:{PORT}/docs")
    
    if admin_status == "active":
        logger.info( f"⚙️ Admin Panel: http://localhost:{PORT}/admin")
    
    if novnc_status == "active":
        logger.info( f"🖥️ noVNC Status: http://localhost:{PORT}/api/v1/novnc/status")
        logger.info( f"🖥️ noVNC Management: http://localhost:{PORT}/api/v1/novnc/info")
        logger.info( f"🔗 noVNC Connect: http://localhost:{PORT}/api/v1/novnc/connect")
    
    # Smart reload logic
    use_reload = platform.system() != "Windows" or os.getenv("FORCE_RELOAD", "").lower() == "true"
    
    if not use_reload and platform.system() == "Windows":
        logger.info("Reload disabled on Windows for Playwright compatibility")
        
    try:
        uvicorn.run(
            "main:app", 
            host="0.0.0.0", 
            port=PORT, 
            log_level="debug",
        )
    except KeyboardInterrupt:
        logger.info("\nServer stopped by user")
        cleanup_processes()
    except Exception as e:
        logger.error(f"Server failed to start: {e}")
        cleanup_processes()
        sys.exit(1)