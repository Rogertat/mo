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
from typing import Dict, List, Optional

# Set display for GUI applications (critical for server environment)
if not os.getenv("DISPLAY"):
    os.environ["DISPLAY"] = ":99"
    print(f"🖥️ Display set to: {os.environ['DISPLAY']}")

# CRITICAL: Windows compatibility fix MUST be applied BEFORE any other imports
if platform.system() == "Windows":
    import asyncio
    if sys.version_info >= (3, 8):
        try:
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            print("✅ Windows event loop policy set successfully")
        except AttributeError:
            print("⚠️ Windows event loop policy not available, using default")

# Set environment
if not os.getenv("ENVIRONMENT"):
    os.environ["ENVIRONMENT"] = "development"

from fastapi import FastAPI, Depends, BackgroundTasks, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlmodel import Session
from pydantic import BaseModel

# Import database and routers with error handling
try:
    from database import get_db, engine, create_db_and_tables
    database_available = True
except ImportError as e:
    print(f"⚠️ Database import failed: {e}")
    database_available = False

try:
    from routers import base_routes, mapping_routes, autotag_routes
    routers_available = True
except ImportError as e:
    print(f"⚠️ Routers import failed: {e}")
    routers_available = False

# Try to import adobe_aep_routes
try:
    from routers import adobe_aep_routes
    adobe_router_available = True
except ImportError:
    adobe_router_available = False

try:
    from admin import setup_admin
    admin_available = True
except ImportError:
    admin_available = False

try:
    from models import *
    from models import AutotagDB
    models_available = True
except ImportError:
    models_available = False

# Import XRapper Analytics Validation
try:
    from validation_endpoints import router as validation_router
    validation_available = True
    print("✅ XRapper Analytics Validation module imported successfully")
except ImportError as e:
    validation_available = False
    print(f"⚠️ XRapper Analytics Validation import failed: {e}")

# Server-specific configuration
SERVER_IP = os.getenv('SERVER_IP', '10.100.21.224')
NOVNC_PORT = int(os.getenv('NOVNC_PORT', '6080'))
VNC_PORT = int(os.getenv('VNC_PORT', '5900'))
NOVNC_URL = f"http://{SERVER_IP}:{NOVNC_PORT}/vnc.html"

# Global variables for process management
novnc_processes = []
vnc_server_running = False

def cleanup_processes():
    """Enhanced cleanup function using Linux commands"""
    print("🧹 Cleaning up noVNC processes using Linux commands...")
    
    # Kill processes using Linux commands (same as your bash script)
    cleanup_commands = [
        "pkill -f Xvfb",
        "pkill -f x11vnc",
        "pkill -f fluxbox", 
        "pkill -f novnc_proxy",
        "pkill -f websockify"
    ]
    
    for cmd in cleanup_commands:
        try:
            result = subprocess.run(cmd.split(), check=False, timeout=10, capture_output=True)
            if result.returncode == 0:
                print(f"✅ Executed: {cmd}")
            else:
                print(f"⚠️ Command returned non-zero: {cmd}")
        except subprocess.TimeoutExpired:
            print(f"⚠️ Timeout executing: {cmd}")
        except Exception as e:
            print(f"⚠️ Failed to execute {cmd}: {e}")
    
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
            print(f"⚠️ Error terminating process: {e}")
    
    # Clear the process list
    novnc_processes.clear()
    print("🧹 Cleanup completed")

def find_novnc_path():
    """Find noVNC installation path on the server"""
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
    
    print("🔍 Searching for noVNC installation...")
    
    for path in possible_paths:
        expanded_path = os.path.expanduser(path) if path.startswith("~") else path
        
        if os.path.exists(expanded_path):
            print(f"📁 Checking: {expanded_path}")
            
            # Check for noVNC files
            vnc_html = os.path.join(expanded_path, "vnc.html")
            novnc_proxy = os.path.join(expanded_path, "utils", "novnc_proxy")
            websockify = os.path.join(expanded_path, "utils", "websockify")
            launch_sh = os.path.join(expanded_path, "utils", "launch.sh")
            
            if (os.path.exists(vnc_html) or 
                os.path.exists(novnc_proxy) or 
                os.path.exists(websockify) or 
                os.path.exists(launch_sh)):
                
                print(f"✅ Found noVNC at: {expanded_path}")
                return expanded_path
            else:
                print(f"   ❌ No noVNC files found in {expanded_path}")
        else:
            print(f"   📁 Path doesn't exist: {expanded_path}")
    
    # Check if noVNC is running as a service
    print("🌐 Checking if noVNC is running as a service...")
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        result = sock.connect_ex(('localhost', NOVNC_PORT))
        sock.close()
        
        if result == 0:
            print("✅ noVNC web interface is accessible - running as system service")
            return "system_service"
    except Exception as e:
        print(f"⚠️ Service check failed: {e}")
    
    print("❌ noVNC installation not found")
    return None

def execute_bash_commands():
    """Execute the Linux commands as provided in your requirements"""
    print("🚀 Executing Linux commands for noVNC setup...")
    
    # Get current directory for the script execution
    current_dir = os.getcwd()
    script_path = os.path.join(current_dir, "main.py")
    
    # Find noVNC path
    novnc_path = find_novnc_path()
    if novnc_path and novnc_path != "system_service":
        novnc_dir = novnc_path
    else:
        # Default fallback paths
        novnc_dir = os.path.expanduser("~/noVNC")
        if not os.path.exists(novnc_dir):
            novnc_dir = "/usr/share/novnc"
    
    # Prepare the bash commands (exactly as you provided)
    bash_commands = f"""
# Kill existing processes
pkill -f Xvfb 2>/dev/null || true
pkill -f x11vnc 2>/dev/null || true
pkill -f fluxbox 2>/dev/null || true
pkill -f novnc_proxy 2>/dev/null || true
pkill -f websockify 2>/dev/null || true

# Wait for processes to terminate
sleep 2

# Start Xvfb
echo "Starting Xvfb..."
Xvfb :99 -screen 0 1366x768x24 -ac +extension GLX +render -noreset &
XVFB_PID=$!

# Set display
export DISPLAY=:99

# Wait for Xvfb to start
sleep 3

# Verify Xvfb is running
if xdpyinfo -display :99 >/dev/null 2>&1; then
    echo "✅ Xvfb started successfully"
else
    echo "❌ Xvfb failed to start"
    exit 1
fi

# Start window manager
echo "Starting Fluxbox..."
fluxbox &
FLUXBOX_PID=$!

# Wait for window manager
sleep 2

# Start VNC server
echo "Starting x11vnc server..."
x11vnc -display :99 -nopw -forever -shared -xdamage -quiet &
VNC_PID=$!

# Wait for VNC server
sleep 3

# Start noVNC proxy if available
if [ -d "{novnc_dir}" ]; then
    echo "Starting noVNC proxy..."
    cd "{novnc_dir}"
    if [ -f "./utils/novnc_proxy" ]; then
        ./utils/novnc_proxy --vnc localhost:5900 --listen 6080 &
        NOVNC_PID=$!
        echo "✅ noVNC proxy started"
    elif [ -f "./utils/websockify" ]; then
        ./utils/websockify 6080 localhost:5900 &
        NOVNC_PID=$!
        echo "✅ Websockify started"
    else
        echo "⚠️ noVNC proxy not found"
    fi
    cd "{current_dir}"
else
    echo "⚠️ noVNC directory not found: {novnc_dir}"
fi

echo "✅ noVNC environment setup completed"
echo "🖥️ VNC Server: localhost:5900"
echo "🌐 noVNC Web Interface: http://{SERVER_IP}:6080/vnc.html"
"""
    
    try:
        # Execute the bash commands
        result = subprocess.run(
            ["bash", "-c", bash_commands],
            capture_output=True,
            text=True,
            timeout=60
        )
        
        if result.returncode == 0:
            print("✅ Bash commands executed successfully")
            print("📋 Output:")
            if result.stdout:
                print(result.stdout)
            return True
        else:
            print(f"❌ Bash commands failed with return code: {result.returncode}")
            print("📋 Output:")
            if result.stdout:
                print(result.stdout)
            if result.stderr:
                print("❌ Errors:")
                print(result.stderr)
            return False
            
    except subprocess.TimeoutExpired:
        print("⚠️ Bash commands timed out")
        return False
    except Exception as e:
        print(f"❌ Failed to execute bash commands: {e}")
        return False

def setup_novnc():
    """Enhanced noVNC setup using Linux commands (as requested)"""
    global novnc_processes, vnc_server_running
    
    if platform.system() == "Windows":
        print("⚠️ noVNC setup skipped on Windows")
        return False
    
    try:
        print(f"🚀 Setting up noVNC environment for server {SERVER_IP} using Linux commands...")
        
        # Step 1: Clean up existing processes
        print("🛑 Cleaning up existing processes...")
        cleanup_processes()
        time.sleep(2)
        
        # Step 2: Execute the bash commands
        print("⚡ Executing Linux commands...")
        bash_success = execute_bash_commands()
        
        if not bash_success:
            print("❌ Bash command execution failed, trying Python approach...")
            return setup_novnc_python_fallback()
        
        # Step 3: Verify the setup
        print("🔍 Verifying noVNC setup...")
        time.sleep(5)  # Give services time to start
        
        # Check if display is available
        try:
            result = subprocess.run(["xdpyinfo", "-display", ":99"], 
                                  capture_output=True, timeout=10)
            if result.returncode == 0:
                print("✅ Virtual display :99 is available")
            else:
                print("❌ Virtual display :99 is not responding")
                return False
        except Exception as e:
            print(f"⚠️ Could not verify display: {e}")
        
        # Check VNC server
        vnc_accessible = check_port_accessible('localhost', VNC_PORT)
        if vnc_accessible:
            print(f"✅ VNC server accessible on port {VNC_PORT}")
            vnc_server_running = True
        else:
            print(f"❌ VNC server not accessible on port {VNC_PORT}")
        
        # Check noVNC web interface
        novnc_accessible = check_port_accessible('localhost', NOVNC_PORT)
        if novnc_accessible:
            print(f"✅ noVNC web interface accessible on port {NOVNC_PORT}")
            print(f"🌐 Access via: {NOVNC_URL}")
        else:
            print(f"❌ noVNC web interface not accessible on port {NOVNC_PORT}")
        
        # Final status
        success = vnc_accessible  # At minimum, VNC should be accessible
        if success:
            print("✅ noVNC environment setup completed successfully!")
            print(f"🖥️ VNC Server: {SERVER_IP}:{VNC_PORT}")
            print(f"🌐 noVNC Interface: {NOVNC_URL}")
        else:
            print("❌ noVNC environment setup failed")
        
        return success
        
    except Exception as e:
        print(f"❌ Failed to setup noVNC: {str(e)}")
        return False

def setup_novnc_python_fallback():
    """Fallback Python implementation for noVNC setup"""
    global novnc_processes, vnc_server_running
    
    print("🔄 Using Python fallback for noVNC setup...")
    
    try:
        # Start Xvfb
        print("📺 Starting Xvfb...")
        xvfb_process = subprocess.Popen([
            "Xvfb", ":99", 
            "-screen", "0", "1366x768x24",
            "-ac", "+extension", "GLX", "+render", "-noreset"
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid)
        novnc_processes.append(xvfb_process)
        time.sleep(3)
        
        # Set display
        os.environ["DISPLAY"] = ":99"
        print(f"🖥️ DISPLAY set to: {os.environ['DISPLAY']}")
        
        # Start Fluxbox
        print("🪟 Starting Fluxbox...")
        fluxbox_env = os.environ.copy()
        fluxbox_env["DISPLAY"] = ":99"
        fluxbox_process = subprocess.Popen(
            ["fluxbox"], env=fluxbox_env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid
        )
        novnc_processes.append(fluxbox_process)
        time.sleep(2)
        
        # Start x11vnc
        print("🖥️ Starting x11vnc server...")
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
            print("🌐 Starting noVNC proxy...")
            novnc_proxy_path = os.path.join(novnc_path, "utils", "novnc_proxy")
            if os.path.exists(novnc_proxy_path):
                novnc_process = subprocess.Popen([
                    novnc_proxy_path, "--vnc", f"localhost:{VNC_PORT}", "--listen", str(NOVNC_PORT)
                ], cwd=novnc_path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=os.setsid)
                novnc_processes.append(novnc_process)
        
        active_processes = len([p for p in novnc_processes if p and p.poll() is None])
        print(f"✅ Python fallback setup complete! ({active_processes} processes running)")
        return active_processes > 0
        
    except Exception as e:
        print(f"❌ Python fallback failed: {e}")
        return False

def check_port_accessible(host, port):
    """Check if a port is accessible"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3)
        result = sock.connect_ex((host, port))
        sock.close()
        return result == 0
    except Exception:
        return False

def get_novnc_status():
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
        "novnc_path": find_novnc_path(),
        "bash_commands_used": True
    }
    
    return status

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
    from analytics_service import (
        AnalyticsTestRequest, start_analytics_test, get_job_status, 
        get_job_results, download_results, cleanup_job, 
        get_job_logs, stream_job_logs, job_status, job_results, job_logs
    )
    
    # Try to import enhanced features if available
    try:
        from analytics_service import (
            EnhancedAnalyticsTestRequest,
            enhanced_analytics_test_with_validation_fix
        )
        enhanced_features_available = True
        print("✅ Enhanced Analytics service with validation fix imported successfully")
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
        print("✅ Analytics service imported successfully (enhanced features not available)")
    
    analytics_available = True
    
except ImportError as e:
    analytics_available = False
    enhanced_features_available = False
    analytics_error = str(e)
    print(f"⚠️ Analytics service import failed: {e}")
    
    # Define minimal models for compatibility
    class AnalyticsTestRequest(BaseModel):
        base_url: str = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/"
        entry_url: str = "https://demo.xerago.com/website/DigitalAnalytics/Banking_website/AnalyticsBank/index.html"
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

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup event
@app.on_event("startup")
async def startup_event():
    try:
        if database_available:
            print("🔧 Creating database tables...")
            create_db_and_tables()
            print("✅ Database tables created successfully!")
            
            if routers_available:
                print("📊 Initializing sample data...")
                db = next(get_db())
                base_routes.init_sample_data(db)
                print("✅ Sample data initialized successfully!")
        
        # Setup noVNC using Linux commands
        if platform.system() != "Windows":
            print("🚀 Setting up noVNC environment using Linux commands...")
            setup_success = setup_novnc()
            if setup_success:
                print("✅ noVNC setup completed successfully with Linux commands")
            else:
                print("⚠️ noVNC setup failed, analytics may run in headless mode only")
        
        # Initialize XRapper Analytics Validation
        if validation_available:
            print("🔍 XRapper Analytics Validation service initialized")
        
    except Exception as e:
        print(f"❌ Error during startup: {str(e)}")

@app.on_event("shutdown")
async def shutdown_event():
    print("🛑 Application shutting down...")
    cleanup_processes()

# Setup admin if available
if admin_available:
    admin = setup_admin(app)
    print("✅ Admin panel setup completed")

# Include routers if available
if routers_available:
    app.include_router(base_routes.router)
    app.include_router(mapping_routes.router)
    app.include_router(autotag_routes.router)
    print("✅ Base routers included successfully")

if adobe_router_available:
    app.include_router(adobe_aep_routes.router)
    print("✅ Adobe AEP Router included successfully")

# Include XRapper Analytics Validation Router
if validation_available:
    app.include_router(validation_router)
    print("✅ XRapper Analytics Validation Router included successfully")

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
            from analytics_service import run_analytics_test
            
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
            
        from analytics_service import job_logs, job_status, job_results, add_job_log
        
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
        working_config_path = None
        
        for config_path in config_paths_to_check:
            add_job_log(job_id, "INFO", f"🔍 Checking path: {config_path}")
            
            xdr_output_path = os.path.join(config_path, "xdr_output.json")
            xdr_path = os.path.join(config_path, "xdr.json")
            
            if os.path.exists(xdr_output_path) and os.path.exists(xdr_path):
                add_job_log(job_id, "INFO", f"✅ Found config files at: {config_path}")
                working_config_path = config_path
                config_found = True
                
                try:
                    with open(xdr_output_path, "r", encoding="utf-8") as f:
                        xdr_output = json.load(f)
                    add_job_log(job_id, "INFO", f"✅ Loaded xdr_output.json: {len(xdr_output)} items")
                    
                    with open(xdr_path, "r", encoding="utf-8") as f:
                        xdr_data = json.load(f)
                    add_job_log(job_id, "INFO", f"✅ Loaded xdr.json: {len(xdr_data)} items")
                    
                    break
                    
                except Exception as e:
                    add_job_log(job_id, "ERROR", f"❌ Failed to parse config files: {str(e)}")
                    continue
            else:
                if os.path.exists(config_path):
                    try:
                        files = [f for f in os.listdir(config_path) if f.endswith('.json')]
                        add_job_log(job_id, "INFO", f"📁 Found JSON files in {config_path}: {files}")
                    except:
                        add_job_log(job_id, "INFO", f"📁 Cannot list files in: {config_path}")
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

    print("✅ Analytics endpoints with validation fix and debugging included successfully")

# Enhanced noVNC Management Endpoints with Linux Commands
if platform.system() != "Windows":
    @app.post("/api/v1/novnc/start", tags=["🖥️ noVNC Management"])
    async def start_novnc_endpoint():
        """🚀 Start noVNC environment using Linux commands"""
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
        cleanup_processes()
        return {
            "success": True,
            "message": "noVNC environment stopped using Linux commands",
            "status": get_novnc_status(),
            "linux_commands_used": True
        }
    
    @app.get("/api/v1/novnc/status", tags=["🖥️ noVNC Management"])
    async def novnc_status_endpoint():
        """📊 Get noVNC environment status"""
        return get_novnc_status()
    
    @app.get("/api/v1/novnc/info", tags=["🖥️ noVNC Management"])
    async def novnc_info_endpoint():
        """ℹ️ Get noVNC environment information"""
        return {
            "service": "Enhanced noVNC Remote Desktop Service with Linux Commands",
            "description": "Provides web-based VNC access to virtual display using Linux commands for setup",
            "novnc_installation": find_novnc_path(),
            "display": os.getenv("DISPLAY"),
            "server_ip": SERVER_IP,
            "status": get_novnc_status(),
            "urls": {
                "web_interface": NOVNC_URL,
                "vnc_direct": f"vnc://{SERVER_IP}:{VNC_PORT}"
            },
            "linux_commands_integration": True,
            "endpoints": {
                "start": "/api/v1/novnc/start",
                "restart": "/api/v1/novnc/restart", 
                "stop": "/api/v1/novnc/stop",
                "status": "/api/v1/novnc/status",
                "info": "/api/v1/novnc/info",
                "connect": "/api/v1/novnc/connect"
            }
        }
    
    @app.get("/api/v1/novnc/connect", tags=["🖥️ noVNC Management"])
    async def novnc_connect_endpoint():
        """🔗 Get noVNC connection information"""
        status = get_novnc_status()
        
        return {
            "server_ip": SERVER_IP,
            "novnc_url": NOVNC_URL,
            "vnc_direct": f"vnc://{SERVER_IP}:{VNC_PORT}",
            "status": status,
            "linux_commands_used": True,
            "instructions": {
                "web_access": f"Open {NOVNC_URL} in your browser",
                "vnc_client": f"Connect VNC client to {SERVER_IP}:{VNC_PORT}",
                "note": "No password required for VNC connection"
            }
        }

    print("✅ Enhanced noVNC management endpoints with Linux commands included successfully")

# Try to mount Adobe AEP app
try:
    from app import app as adobe_app
    app.mount("/adobe", adobe_app)
    adobe_status = "active"
    print("✅ Adobe AEP Integration mounted successfully")
except ImportError as e:
    adobe_status = "disabled"
    print(f"⚠️ Adobe AEP Integration disabled: {str(e)}")

# Set status variables
analytics_status = "active" if analytics_available else "disabled"
admin_status = "active" if admin_available else "disabled"
database_status = "active" if database_available else "disabled"
novnc_status = "active" if platform.system() != "Windows" else "not_available"
validation_status = "active" if validation_available else "disabled"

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
        "novnc_management": "/api/v1/novnc" if novnc_status == "active" else None,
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
            "novnc_control": "/api/v1/novnc/status",
            "health_check": "/health"
        }
    }

# Health check endpoint
@app.get("/health", tags=["Health"])
def health_check():
    """Health check endpoint for monitoring with all integration statuses."""
    current_novnc_status = get_novnc_status() if platform.system() != "Windows" else {"active": False}
    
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

if __name__ == "__main__":
    import uvicorn
    
    # Get port from environment variable
    PORT = int(os.getenv('PORT', '8000'))
    
    print("🚀 Starting Project Management API with all integrations...")
    print(f"🖥️  Platform: {platform.system()}")
    print(f"🐍 Python: {platform.python_version()}")
    print(f"📊 Adobe AEP Integration: {adobe_status}")
    print(f"🔍 Analytics Service: {analytics_status}")
    print(f"⚙️ Admin Panel: {admin_status}")
    print(f"🗄️ Database: {database_status}")
    print(f"🔧 Validation Fix: {'✅ Active' if enhanced_features_available else '⚠️ Partial'}")
    print(f"🔍 XRapper Analytics: {validation_status}")
    print(f"🖥️ Display: {os.getenv('DISPLAY', 'not_set')}")
    print(f"🌐 Server IP: {SERVER_IP}")
    
    if platform.system() == "Windows":
        import asyncio
        print(f"🔄 Event Loop Policy: {asyncio.get_event_loop_policy().__class__.__name__}")
    else:
        print("🌐 Enhanced Remote Desktop with Linux Commands: " + NOVNC_URL)
        print(f"🖥️ VNC Port: {VNC_PORT}")
        print("🔧 noVNC Management: /api/v1/novnc")
        print("⚡ Linux Commands Integration: Active")
    
    if analytics_status == "active":
        print(f"🧪 Analytics: http://localhost:{PORT}/api/v1/analytics/info")
        print(f"🎯 Validation Test: http://localhost:{PORT}/api/v1/analytics/validation-test")
        print(f"🔍 Debug Validation: http://localhost:{PORT}/api/v1/analytics/debug-validation")
    
    if validation_status == "active":
        print("🔍 XRapper Analytics Validation: /api/validation")
        print("📊 Analytics Validation: /api/validation/validate-sync")
        print("📋 Analytics Logs: /api/validation/logs")
        print("📈 Analytics Results: /api/validation/results")
    
    print(f"🌐 Server: http://localhost:{PORT}")
    print(f"📚 API Docs: http://localhost:{PORT}/docs")
    
    if admin_status == "active":
        print(f"⚙️ Admin Panel: http://localhost:{PORT}/admin")
    
    if novnc_status == "active":
        print(f"🖥️ noVNC Status: http://localhost:{PORT}/api/v1/novnc/status")
        print(f"🔧 noVNC Management: http://localhost:{PORT}/api/v1/novnc/info")
        print(f"🔗 noVNC Connect: http://localhost:{PORT}/api/v1/novnc/connect")
    
    # Smart reload logic
    use_reload = platform.system() != "Windows" or os.getenv("FORCE_RELOAD", "").lower() == "true"
    
    if not use_reload and platform.system() == "Windows":
        print("ℹ️  Reload disabled on Windows for Playwright compatibility")
        
    try:
        uvicorn.run(
            "main:app", 
            host="0.0.0.0", 
            port=PORT, 
            reload=use_reload,
            reload_dirs=["./"] if use_reload else None,
            log_level="info"
        )
    except KeyboardInterrupt:
        print("\n🛑 Server stopped by user")
        cleanup_processes()
    except Exception as e:
        print(f"❌ Server failed to start: {e}")
        cleanup_processes()
        sys.exit(1)