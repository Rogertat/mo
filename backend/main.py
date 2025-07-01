#!/usr/bin/env python3
"""
Main application with Windows compatibility and noVNC integration built-in.
Clean and optimized version with all fixes.
"""

import sys
import platform
import os
import subprocess
import signal
import atexit
import time
import uuid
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

# Global variables for process management
novnc_processes = []

def cleanup_processes():
    """Clean up noVNC and related processes on shutdown"""
    print("🧹 Cleaning up noVNC processes...")
    for process in novnc_processes:
        try:
            if process and process.poll() is None:  # Process is still running
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
        except Exception as e:
            print(f"⚠️ Error terminating process: {e}")
    
    # Kill any remaining processes
    commands = ["Xvfb", "x11vnc", "fluxbox", "novnc_proxy"]
    for cmd in commands:
        try:
            subprocess.run(["pkill", "-f", cmd], check=False, timeout=10)
        except Exception:
            pass

def setup_novnc():
    """Set up noVNC environment for analytics testing"""
    global novnc_processes
    
    if platform.system() == "Windows":
        print("⚠️ noVNC setup skipped on Windows")
        return False
    
    try:
        print("🚀 Setting up noVNC environment...")
        
        # Kill existing processes
        cleanup_processes()
        time.sleep(1)
        
        # Start Xvfb
        print("📺 Starting Xvfb...")
        try:
            xvfb_process = subprocess.Popen([
                "Xvfb", ":99", "-screen", "0", "1366x768x24", 
                "-ac", "+extension", "GLX", "+render", "-noreset"
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            novnc_processes.append(xvfb_process)
            time.sleep(3)  # Give Xvfb more time to start
        except Exception as e:
            print(f"❌ Failed to start Xvfb: {e}")
            return False
        
        # Verify Xvfb is running
        try:
            result = subprocess.run(["xdpyinfo", "-display", ":99"], 
                                  capture_output=True, timeout=5)
            if result.returncode != 0:
                print("❌ Xvfb not responding")
                return False
        except Exception as e:
            print(f"⚠️ Could not verify Xvfb: {e}")
        
        # Start Fluxbox window manager
        print("🪟 Starting Fluxbox...")
        try:
            fluxbox_process = subprocess.Popen([
                "fluxbox"
            ], env={**os.environ, "DISPLAY": ":99"}, 
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            novnc_processes.append(fluxbox_process)
            time.sleep(2)
        except Exception as e:
            print(f"⚠️ Failed to start Fluxbox: {e}")
        
        # Start VNC server
        print("🖥️ Starting VNC server...")
        try:
            vnc_process = subprocess.Popen([
                "x11vnc", "-display", ":99", "-nopw", "-forever", 
                "-shared", "-xdamage", "-quiet"
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            novnc_processes.append(vnc_process)
            time.sleep(3)
        except Exception as e:
            print(f"❌ Failed to start VNC server: {e}")
            return False
        
        # Start noVNC proxy (if available)
        novnc_path = "/app/noVNC"
        if os.path.exists(novnc_path):
            print("🌐 Starting noVNC proxy...")
            try:
                novnc_process = subprocess.Popen([
                    os.path.join(novnc_path, "utils", "novnc_proxy"),
                    "--vnc", "localhost:5900", "--listen", "6080"
                ], cwd=novnc_path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                novnc_processes.append(novnc_process)
                time.sleep(2)
                print("✅ noVNC available at http://localhost:6080")
            except Exception as e:
                print(f"⚠️ Failed to start noVNC proxy: {e}")
        else:
            print("⚠️ noVNC not found, VNC available at localhost:5900")
        
        # Final verification
        active_processes = len([p for p in novnc_processes if p and p.poll() is None])
        print(f"✅ noVNC environment setup complete! ({active_processes} processes running)")
        return active_processes > 0
        
    except Exception as e:
        print(f"❌ Failed to setup noVNC: {str(e)}")
        return False

# Register cleanup on exit
atexit.register(cleanup_processes)
if platform.system() != "Windows":
    signal.signal(signal.SIGTERM, lambda signum, frame: cleanup_processes())
    signal.signal(signal.SIGINT, lambda signum, frame: cleanup_processes())

# Import analytics service
analytics_available = False
analytics_error = None

try:
    from analytics_service import (
        AnalyticsTestRequest, start_analytics_test, get_job_status, 
        get_job_results, download_results, cleanup_job, 
        get_job_logs, stream_job_logs, job_status, job_results, job_logs
    )
    analytics_available = True
    print("✅ Analytics service imported successfully")
except ImportError as e:
    analytics_available = False
    analytics_error = str(e)
    print(f"⚠️ Analytics service import failed: {e}")

# Enhanced Analytics Test Request Model
class EnhancedAnalyticsTestRequest(BaseModel):
    url: str
    test_type: str = "full_test"
    headless: bool = True
    debug_mode: bool = False
    enable_screenshots: bool = False
    force_gui: bool = False
    timeout: int = 30

# Create FastAPI app
app = FastAPI(
    title="Project Management API with Adobe AEP & Analytics Integration + noVNC",
    description="A comprehensive project management system with KPI tracking, analytics, Adobe AEP integration, Adobe Analytics testing, and noVNC support",
    version="1.1.0",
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
        
        # Setup noVNC for analytics testing in production
        if os.getenv("ENVIRONMENT") == "production" and platform.system() != "Windows":
            print("🚀 Setting up noVNC for production environment...")
            setup_success = setup_novnc()
            if setup_success:
                print("✅ noVNC setup completed for production")
            else:
                print("⚠️ noVNC setup failed, analytics may run in headless mode only")
        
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

# Enhanced analytics function for GUI mode
async def enhanced_analytics_test(request: EnhancedAnalyticsTestRequest, job_id: str):
    """Enhanced analytics test with GUI support"""
    
    # Import here to avoid circular imports
    if not analytics_available:
        raise Exception("Analytics service not available")
    
    from analytics_service import job_logs, job_status, job_results
    
    # Initialize job
    job_status[job_id] = "running"
    job_logs[job_id] = []
    
    def log_message(msg):
        timestamp = time.strftime("%I:%M:%S %p")
        log_entry = f"[{timestamp}] INFO: {msg}"
        job_logs[job_id].append(log_entry)
        print(log_entry)
    
    try:
        log_message("🚀 Enhanced Analytics testing job started")
        log_message(f"Target URL: {request.url}")
        log_message(f"GUI Mode: {request.force_gui or not request.headless}")
        log_message(f"Debug Mode: {request.debug_mode}")
        log_message(f"Platform: {platform.system()}")
        log_message(f"Display: {os.getenv('DISPLAY', 'not_set')}")
        
        # Check if GUI mode is requested and available
        use_gui = request.force_gui or not request.headless
        if use_gui and platform.system() == "Linux":
            # Verify display is available
            try:
                result = subprocess.run(["xdpyinfo", "-display", ":99"], 
                                      capture_output=True, timeout=5)
                if result.returncode == 0:
                    log_message("✅ GUI mode available - Display :99 ready")
                    os.environ["DISPLAY"] = ":99"
                else:
                    log_message("⚠️ GUI mode requested but display not available, using headless")
                    use_gui = False
            except Exception as e:
                log_message(f"⚠️ Display check failed: {e}, using headless")
                use_gui = False
        
        # Create modified request for the original analytics service
        original_request = AnalyticsTestRequest(
            url=request.url,
            test_type=request.test_type,
            headless=not use_gui
        )
        
        # Use the original analytics service but with our modifications
        log_message("🔄 Starting analytics collection...")
        
        # Here you would call your original analytics service
        # For now, we'll simulate the enhanced behavior
        result = await start_analytics_test(original_request, None)
        
        job_status[job_id] = "completed"
        job_results[job_id] = result
        
        log_message("✅ Enhanced analytics test completed successfully!")
        return result
        
    except Exception as e:
        log_message(f"❌ Enhanced analytics test failed: {str(e)}")
        job_status[job_id] = "failed"  
        job_results[job_id] = {"error": str(e)}
        raise

# Add analytics endpoints if available
if analytics_available:
    @app.post("/api/v1/analytics/test", tags=["📊 Analytics Testing"])
    async def analytics_test_endpoint(request: AnalyticsTestRequest, background_tasks: BackgroundTasks):
        """🚀 Start Adobe Analytics testing for a website with noVNC support"""
        # Ensure display is set for GUI browser
        if not os.getenv("DISPLAY"):
            os.environ["DISPLAY"] = ":99"
        
        return await start_analytics_test(request, background_tasks)
    
    @app.post("/api/v1/analytics/enhanced-test", tags=["📊 Enhanced Analytics"])
    async def enhanced_analytics_test_endpoint(request: EnhancedAnalyticsTestRequest, background_tasks: BackgroundTasks):
        """🚀 Enhanced Analytics Test with GUI Support and Debugging"""
        job_id = str(uuid.uuid4())
        
        # Start enhanced test in background
        background_tasks.add_task(enhanced_analytics_test, request, job_id)
        
        return {
            "job_id": job_id,
            "status": "started",
            "message": "Enhanced analytics test started with GUI support",
            "gui_mode": request.force_gui or not request.headless,
            "debug_mode": request.debug_mode,
            "novnc_url": "http://localhost:6080" if platform.system() == "Linux" else None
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
    
    @app.get("/api/v1/analytics/debug", tags=["📊 Analytics Testing"])
    async def analytics_debug_endpoint():
        """🔧 Debug Analytics Service Configuration with noVNC info"""
        import asyncio
        debug_info = {
            "system_info": {
                "python_version": sys.version,
                "platform": platform.platform(),
                "environment": os.getenv("ENVIRONMENT", "development"),
                "display": os.getenv("DISPLAY", "not_set"),
            },
            "asyncio_info": {
                "event_loop_policy": str(asyncio.get_event_loop_policy().__class__.__name__),
                "current_loop": str(type(asyncio.get_event_loop()).__name__),
                "platform_system": platform.system()
            },
            "novnc_info": {
                "processes_running": len([p for p in novnc_processes if p and p.poll() is None]),
                "total_processes": len(novnc_processes),
                "novnc_path_exists": os.path.exists("/app/noVNC"),
                "xvfb_display": os.getenv("DISPLAY"),
            },
            "dependencies": {},
            "current_jobs": {
                "active_jobs": len(job_status),
                "job_results": len(job_results),
                "job_logs": len(job_logs)
            }
        }
        
        # Check dependencies
        try:
            from playwright.async_api import async_playwright
            debug_info["dependencies"]["playwright"] = "✅ Available"
        except ImportError as e:
            debug_info["dependencies"]["playwright"] = f"❌ Missing: {str(e)}"
        
        try:
            from xrapper_module import xrapper
            debug_info["dependencies"]["xrapper_module"] = "✅ Available"
        except ImportError as e:
            debug_info["dependencies"]["xrapper_module"] = f"❌ Missing: {str(e)}"
        
        return debug_info

    @app.get("/api/v1/analytics/test-gui", tags=["📊 Analytics Testing"])
    async def analytics_test_gui_endpoint():
        """🧪 Test GUI Environment and noVNC Setup"""
        import asyncio
        test_results = {
            "platform": platform.system(),
            "python_version": platform.python_version(),
            "display": os.getenv("DISPLAY"),
            "tests": {}
        }
        
        # Test display availability
        try:
            result = subprocess.run(["xdpyinfo", "-display", ":99"], 
                                  capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                test_results["tests"]["display_available"] = "✅ Display :99 is available"
            else:
                test_results["tests"]["display_available"] = "❌ Display :99 not available"
        except Exception as e:
            test_results["tests"]["display_available"] = f"❌ Failed to check display: {str(e)}"
        
        # Test VNC connection
        try:
            vnc_check = subprocess.run(["netstat", "-ln"], capture_output=True, text=True, timeout=10)
            if ":5900" in vnc_check.stdout:
                test_results["tests"]["vnc_server"] = "✅ VNC server running on port 5900"
            else:
                test_results["tests"]["vnc_server"] = "❌ VNC server not detected"
        except Exception as e:
            test_results["tests"]["vnc_server"] = f"❌ Failed to check VNC: {str(e)}"
        
        # Test noVNC
        try:
            novnc_check = subprocess.run(["netstat", "-ln"], capture_output=True, text=True, timeout=10)
            if ":6080" in novnc_check.stdout:
                test_results["tests"]["novnc_proxy"] = "✅ noVNC proxy running on port 6080"
            else:
                test_results["tests"]["novnc_proxy"] = "❌ noVNC proxy not detected"
        except Exception as e:
            test_results["tests"]["novnc_proxy"] = f"❌ Failed to check noVNC: {str(e)}"
        
        # Test playwright with GUI
        try:
            from playwright.async_api import async_playwright
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=False)
                test_results["tests"]["playwright_gui"] = "✅ Playwright can launch GUI browser"
                await browser.close()
        except Exception as e:
            test_results["tests"]["playwright_gui"] = f"❌ Failed to launch GUI browser: {str(e)}"
        
        return test_results
    
    @app.post("/api/v1/analytics/setup-novnc", tags=["📊 Analytics Testing"])
    async def setup_novnc_endpoint():
        """🔧 Setup or restart noVNC environment"""
        success = setup_novnc()
        active_processes = len([p for p in novnc_processes if p and p.poll() is None])
        
        return {
            "success": success,
            "message": "noVNC setup completed" if success else "noVNC setup failed",
            "processes": active_processes,
            "novnc_url": "http://localhost:6080" if success else None,
            "vnc_port": 5900 if success else None
        }

    @app.get("/api/v1/analytics/info", tags=["📊 Analytics Testing"])
    async def analytics_info_endpoint():
        """ℹ️ Get information about Analytics Testing Service with noVNC"""
        return {
            "service": "Adobe Analytics Testing Service with noVNC",
            "version": "1.1.0",
            "description": "Automated testing service for Adobe Analytics implementations with remote desktop access",
            "capabilities": [
                "Form interaction testing",
                "Button click validation", 
                "Adobe Data Layer validation",
                "Page load event checking",
                "Real-time job monitoring",
                "Background processing",
                "Remote desktop access via noVNC",
                "GUI browser automation",
                "Enhanced debugging mode"
            ],
            "endpoints": {
                "start_test": "/api/v1/analytics/test",
                "enhanced_test": "/api/v1/analytics/enhanced-test",
                "check_status": "/api/v1/analytics/status/{job_id}",
                "get_results": "/api/v1/analytics/results/{job_id}",
                "download_results": "/api/v1/analytics/results/{job_id}/download",
                "get_logs": "/api/v1/analytics/logs/{job_id}",
                "stream_logs": "/api/v1/analytics/logs/{job_id}/stream",
                "cleanup": "/api/v1/analytics/cleanup/{job_id}",
                "debug": "/api/v1/analytics/debug",
                "test_gui": "/api/v1/analytics/test-gui",
                "setup_novnc": "/api/v1/analytics/setup-novnc",
                "info": "/api/v1/analytics/info"
            },
            "remote_access": {
                "novnc_url": "http://localhost:6080",
                "vnc_port": 5900,
                "display": os.getenv("DISPLAY", ":99")
            }
        }
    
    print("✅ Analytics endpoints with noVNC support included successfully")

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

# Root endpoint
@app.get("/", tags=["Root"])
def read_root():
    """Root endpoint with API information and noVNC access."""
    return {
        "message": "Welcome to Project Management API with Adobe AEP & Analytics Integration + noVNC",
        "version": "1.1.0",
        "docs": "/docs",
        "admin": "/admin" if admin_status == "active" else None,
        "adobe_aep": "/adobe" if adobe_status == "active" else None,
        "adobe_api": "/api/adobe",
        "analytics": "/api/v1/analytics" if analytics_status == "active" else None,
        "analytics_info": "/api/v1/analytics/info" if analytics_status == "active" else None,
        "remote_desktop": "http://localhost:6080" if platform.system() != "Windows" else None,
        "status": "running",
        "integrations": {
            "adobe_aep": {"status": adobe_status},
            "analytics_testing": {"status": analytics_status},
            "admin_panel": {"status": admin_status},
            "database": {"status": database_status},
            "novnc": {"status": "active" if platform.system() != "Windows" else "not_available"}
        }
    }

# Health check endpoint
@app.get("/health", tags=["Health"])
def health_check():
    """Health check endpoint for monitoring with noVNC status."""
    novnc_status = "active" if len([p for p in novnc_processes if p and p.poll() is None]) > 0 else "inactive"
    
    return {
        "status": "healthy",
        "database": database_status,
        "adobe_aep_integration": adobe_status,
        "analytics_service": analytics_status,
        "novnc_service": novnc_status,
        "admin_panel": admin_status,
        "services": {
            "project_management": "healthy",
            "adobe_aep": adobe_status, 
            "analytics_testing": analytics_status,
            "database": database_status,
            "admin_panel": admin_status,
            "novnc": novnc_status,
            "remote_desktop": "http://localhost:6080" if novnc_status == "active" else None
        }
    }

if __name__ == "__main__":
    import uvicorn
    
    print("🚀 Starting Project Management API with integrations and noVNC...")
    print(f"🖥️  Platform: {platform.system()}")
    print(f"🐍 Python: {platform.python_version()}")
    print(f"📊 Adobe AEP Integration: {adobe_status}")
    print(f"🔍 Analytics Service: {analytics_status}")
    print(f"⚙️ Admin Panel: {admin_status}")
    print(f"🗄️ Database: {database_status}")
    print(f"🖥️ Display: {os.getenv('DISPLAY', 'not_set')}")
    
    if platform.system() == "Windows":
        import asyncio
        print(f"🔄 Event Loop Policy: {asyncio.get_event_loop_policy().__class__.__name__}")
    else:
        print("🌐 Remote Desktop: http://localhost:6080 (noVNC)")
        print("🖥️ VNC Port: 5900")
    
    print("🌐 Server: http://localhost:8000")
    print("📚 API Docs: http://localhost:8000/docs")
    
    if admin_status == "active":
        print("⚙️ Admin Panel: http://localhost:8000/admin")
    
    if analytics_status == "active":
        print("🧪 Analytics: http://localhost:8000/api/v1/analytics/info")
    
    # Smart reload logic
    use_reload = platform.system() != "Windows" or os.getenv("FORCE_RELOAD", "").lower() == "true"
    
    if not use_reload and platform.system() == "Windows":
        print("ℹ️  Reload disabled on Windows for Playwright compatibility")
        
    try:
        uvicorn.run(
            "main:app", 
            host="0.0.0.0", 
            port=8000, 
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