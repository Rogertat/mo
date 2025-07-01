#!/usr/bin/env python3
"""
Complete main.py with validation fix integration and comprehensive debugging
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
    title="Project Management API with Adobe AEP & Analytics Integration + Validation Fix",
    description="A comprehensive project management system with KPI tracking, analytics, Adobe AEP integration, Adobe Analytics testing with validation fix, and noVNC support",
    version="1.2.0",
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
        
        # Setup noVNC for analytics testing (remove environment restriction)
        if platform.system() != "Windows":
            print("🚀 Setting up noVNC environment...")
            setup_success = setup_novnc()
            if setup_success:
                print("✅ noVNC setup completed")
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
            "E:\\Xerago programmes\\xdr_json\\xdr_json\\",  # Original Windows path
            "./config/",                                    # Relative config path
            "./xdr_json/",                                  # Relative xdr path
            "/app/config/",                                 # Docker config path
            "./",                                          # Current directory
        ]
        
        config_found = False
        working_config_path = None
        
        for config_path in config_paths_to_check:
            add_job_log(job_id, "INFO", f"🔍 Checking path: {config_path}")
            
            xdr_output_path = f"{config_path}xdr_output.json"
            xdr_path = f"{config_path}xdr.json"
            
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
                    files = [f for f in os.listdir(config_path) if f.endswith('.json')]
                    add_job_log(job_id, "INFO", f"📁 Found JSON files in {config_path}: {files}")
                else:
                    add_job_log(job_id, "INFO", f"📁 Path doesn't exist: {config_path}")
        
        if not config_found:
            add_job_log(job_id, "ERROR", "❌ No valid config files found in any location")
            add_job_log(job_id, "ERROR", "💡 Solution: Upload xdr_output.json and xdr.json to ./config/ directory")
            add_job_log(job_id, "ERROR", "💡 Or update config_path in analytics_service.py")
            job_status[job_id] = "failed"
            job_results[job_id] = {
                "error": "Configuration files not found",
                "checked_paths": config_paths_to_check,
                "solution": "Upload config files or update path"
            }
            return
        
        # Step 2: Test browser and data collection
        add_job_log(job_id, "INFO", "🌐 Step 2: Testing data collection...")
        
        try:
            from analytics_service import AsyncAnalyticsCollector
            
            # Create collector with debug mode
            collector = AsyncAnalyticsCollector(job_id=job_id, force_gui=True, debug_mode=True)
            
            # Extract base URL
            base_url = request.url.rsplit('/', 1)[0] + '/'
            
            add_job_log(job_id, "INFO", f"🔗 Base URL: {base_url}")
            add_job_log(job_id, "INFO", f"🔗 Entry URL: {request.url}")
            
            # Collect data
            raw_data = await collector.collect_analytics_data(base_url, request.url, False)  # GUI mode
            
            add_job_log(job_id, "INFO", f"📊 Data collection completed: {len(raw_data)} pages")
            
            # Log the raw data structure
            for url, data in raw_data.items():
                add_job_log(job_id, "INFO", f"📄 Page: {url}")
                add_job_log(job_id, "INFO", f"   Keys: {list(data.keys())}")
                
                if 'console_data' in data:
                    add_job_log(job_id, "INFO", f"   Console data: {len(data['console_data'])} items")
                    for i, console_item in enumerate(data['console_data'][:3]):  # Show first 3
                        add_job_log(job_id, "INFO", f"   Console[{i}]: {console_item}")
                
                if 'formtype' in data:
                    add_job_log(job_id, "INFO", f"   Form type: {data['formtype']}")
                
                if 'event_name_tracking' in data:
                    add_job_log(job_id, "INFO", f"   Events: {data['event_name_tracking']}")
        
        except Exception as e:
            add_job_log(job_id, "ERROR", f"❌ Data collection failed: {str(e)}")
            import traceback
            add_job_log(job_id, "ERROR", f"Traceback: {traceback.format_exc()}")
            job_status[job_id] = "failed"
            return
        
        # Step 3: Test validation logic
        add_job_log(job_id, "INFO", "🔍 Step 3: Testing validation logic...")
        
        try:
            from analytics_service import AnalyticsValidator
            
            # Create validator with correct config path
            validator = AnalyticsValidator()
            
            # Temporarily update config path if we found a working one
            if working_config_path and working_config_path != "E:\\Xerago programmes\\xdr_json\\xdr_json\\":
                add_job_log(job_id, "INFO", f"🔧 Using config path: {working_config_path}")
                # Update validator's config path
                validator.config_path = working_config_path
                validator.load_config_files()
            
            add_job_log(job_id, "INFO", "✅ Validator created successfully")
            
            # Test validation
            validation_errors = validator.validate_analytics_data(raw_data)
            
            add_job_log(job_id, "INFO", f"📋 Validation completed")
            add_job_log(job_id, "INFO", f"   Validation errors type: {type(validation_errors)}")
            
            # Check validation result type
            if isinstance(validation_errors, dict):
                if "validation_failed" in validation_errors:
                    add_job_log(job_id, "ERROR", "❌ Validation failed with error")
                    for error in validation_errors["validation_failed"]:
                        add_job_log(job_id, "ERROR", f"   Error: {error}")
                elif "validation_skipped" in validation_errors:
                    add_job_log(job_id, "WARNING", "⚠️ Validation was skipped")
                    for error in validation_errors["validation_skipped"]:
                        add_job_log(job_id, "WARNING", f"   Reason: {error}")
                else:
                    add_job_log(job_id, "INFO", "✅ Validation completed with specific errors")
                    for url, errors in validation_errors.items():
                        add_job_log(job_id, "INFO", f"   {url}: {len(errors)} errors")
                        for error in errors[:2]:  # Show first 2 errors
                            add_job_log(job_id, "INFO", f"     - {error}")
            
        except Exception as e:
            add_job_log(job_id, "ERROR", f"❌ Validation failed with exception: {str(e)}")
            import traceback
            add_job_log(job_id, "ERROR", f"Validation traceback: {traceback.format_exc()}")
            
            # Try to identify the specific issue
            if "FileNotFoundError" in str(e):
                add_job_log(job_id, "ERROR", "🔍 Issue: Configuration files not found")
                add_job_log(job_id, "INFO", "💡 Solution: Update config file paths in analytics_service.py")
            elif "JSONDecodeError" in str(e):
                add_job_log(job_id, "ERROR", "🔍 Issue: Invalid JSON in configuration files")
                add_job_log(job_id, "INFO", "💡 Solution: Check JSON syntax in config files")
            elif "KeyError" in str(e):
                add_job_log(job_id, "ERROR", "🔍 Issue: Missing expected keys in data")
                add_job_log(job_id, "INFO", "💡 Solution: Check data structure compatibility")
            else:
                add_job_log(job_id, "ERROR", f"🔍 Unknown validation issue: {type(e).__name__}")
        
        # Step 4: Environment comparison
        add_job_log(job_id, "INFO", "🔄 Step 4: Environment comparison...")
        add_job_log(job_id, "INFO", f"   Current platform: {platform.system()}")
        add_job_log(job_id, "INFO", f"   Working platform: Windows")
        add_job_log(job_id, "INFO", f"   GUI mode active: {not request.headless}")
        add_job_log(job_id, "INFO", f"   Display set: {os.getenv('DISPLAY')}")
        
        # Store results
        job_results[job_id] = {
            "debug_results": {
                "config_files_found": config_found,
                "working_config_path": working_config_path,
                "data_collection_success": len(raw_data) > 0,
                "validation_attempted": True,
                "raw_data": raw_data,
                "validation_errors": validation_errors if 'validation_errors' in locals() else None
            }
        }
        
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
            "novnc_url": "http://localhost:6080" if platform.system() == "Linux" else None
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
            "novnc_url": "http://localhost:6080" if platform.system() == "Linux" else None,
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
            "novnc_url": "http://localhost:6080",
            "note": "Check logs for detailed validation debugging information"
        }
    
    @app.post("/api/v1/analytics/fix-config-path", tags=["🔧 Fix Analytics"])
    async def fix_config_path_endpoint():
        """🔧 Fix configuration file path issue"""
        
        # Common config file locations to check
        possible_paths = [
            "E:\\Xerago programmes\\xdr_json\\xdr_json\\",  # Original path
            "./xdr_json/",                                  # Relative path
            "./config/",                                    # Config directory
            "/app/config/",                                 # Docker path
            "./",                                          # Current directory
            "/app/",                                       # App root
        ]
        
        config_status = {}
        
        for path in possible_paths:
            config_status[path] = {
                "exists": os.path.exists(path),
                "files": []
            }
            
            if os.path.exists(path):
                try:
                    files = os.listdir(path)
                    json_files = [f for f in files if f.endswith('.json')]
                    config_status[path]["files"] = json_files
                    
                    # Check for specific files
                    if "xdr_output.json" in json_files and "xdr.json" in json_files:
                        config_status[path]["has_required_files"] = True
                    else:
                        config_status[path]["has_required_files"] = False
                except Exception as e:
                    config_status[path]["error"] = str(e)
        
        # Find the best path
        recommended_path = None
        for path, status in config_status.items():
            if status.get("has_required_files"):
                recommended_path = path
                break
        
        return {
            "current_config_path": "E:\\Xerago programmes\\xdr_json\\xdr_json\\",
            "path_analysis": config_status,
            "recommended_path": recommended_path,
            "fix_needed": recommended_path != "E:\\Xerago programmes\\xdr_json\\xdr_json\\",
            "instructions": {
                "step1": "Find where your xdr_output.json and xdr.json files are located",
                "step2": "Update the config_path variable in analytics_service.py",
                "step3": "Change line: config_path = 'E:\\\\Xerago programmes\\\\xdr_json\\\\xdr_json\\\\'",
                "step4": f"To: config_path = '{recommended_path}'" if recommended_path else "Upload config files to ./config/ directory"
            }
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
        """🔧 Debug Analytics Service Configuration with validation fix info"""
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
            "validation_fix": {
                "enhanced_service_available": enhanced_features_available,
                "validation_fix_enabled": True,
                "expected_behavior": "Should match local Windows validation results"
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
        """🧪 Test GUI Environment and noVNC Setup (Fixed Version)"""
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
        
        # Test VNC connection (alternative methods)
        vnc_status = "❌ VNC server not detected"
        try:
            # Method 1: Try netstat if available
            try:
                vnc_check = subprocess.run(["netstat", "-ln"], capture_output=True, text=True, timeout=5)
                if ":5900" in vnc_check.stdout:
                    vnc_status = "✅ VNC server running on port 5900"
            except FileNotFoundError:
                # Method 2: Try ss command (modern replacement for netstat)
                try:
                    vnc_check = subprocess.run(["ss", "-ln"], capture_output=True, text=True, timeout=5)
                    if ":5900" in vnc_check.stdout:
                        vnc_status = "✅ VNC server running on port 5900 (detected via ss)"
                except FileNotFoundError:
                    # Method 3: Try lsof
                    try:
                        vnc_check = subprocess.run(["lsof", "-i", ":5900"], capture_output=True, text=True, timeout=5)
                        if vnc_check.returncode == 0 and vnc_check.stdout.strip():
                            vnc_status = "✅ VNC server running on port 5900 (detected via lsof)"
                    except FileNotFoundError:
                        # Method 4: Check process list
                        try:
                            proc_check = subprocess.run(["ps", "aux"], capture_output=True, text=True, timeout=5)
                            if "x11vnc" in proc_check.stdout:
                                vnc_status = "✅ VNC server process detected (x11vnc running)"
                        except Exception:
                            vnc_status = "⚠️ Cannot verify VNC server (no network tools available)"
            
            test_results["tests"]["vnc_server"] = vnc_status
            
        except Exception as e:
            test_results["tests"]["vnc_server"] = f"❌ Failed to check VNC: {str(e)}"
        
        # Test noVNC proxy (alternative methods)
        novnc_status = "❌ noVNC proxy not detected"
        try:
            # Method 1: Try netstat if available
            try:
                novnc_check = subprocess.run(["netstat", "-ln"], capture_output=True, text=True, timeout=5)
                if ":6080" in novnc_check.stdout:
                    novnc_status = "✅ noVNC proxy running on port 6080"
            except FileNotFoundError:
                # Method 2: Try ss command
                try:
                    novnc_check = subprocess.run(["ss", "-ln"], capture_output=True, text=True, timeout=5)
                    if ":6080" in novnc_check.stdout:
                        novnc_status = "✅ noVNC proxy running on port 6080 (detected via ss)"
                except FileNotFoundError:
                    # Method 3: Try lsof
                    try:
                        novnc_check = subprocess.run(["lsof", "-i", ":6080"], capture_output=True, text=True, timeout=5)
                        if novnc_check.returncode == 0 and novnc_check.stdout.strip():
                            novnc_status = "✅ noVNC proxy running on port 6080 (detected via lsof)"
                    except FileNotFoundError:
                        # Method 4: Check process list for noVNC
                        try:
                            proc_check = subprocess.run(["ps", "aux"], capture_output=True, text=True, timeout=5)
                            if "novnc_proxy" in proc_check.stdout or "websockify" in proc_check.stdout:
                                novnc_status = "✅ noVNC proxy process detected"
                        except Exception:
                            novnc_status = "⚠️ Cannot verify noVNC proxy (no network tools available)"
            
            test_results["tests"]["novnc_proxy"] = novnc_status
            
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
        
        # Additional comprehensive tests
        try:
            # Test if we can connect to VNC port
            import socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            vnc_result = sock.connect_ex(('localhost', 5900))
            sock.close()
            
            if vnc_result == 0:
                test_results["tests"]["vnc_port_open"] = "✅ VNC port 5900 is accessible"
            else:
                test_results["tests"]["vnc_port_open"] = "❌ VNC port 5900 is not accessible"
        except Exception as e:
            test_results["tests"]["vnc_port_open"] = f"❌ VNC port test failed: {str(e)}"
        
        try:
            # Test if we can connect to noVNC port
            import socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(2)
            novnc_result = sock.connect_ex(('localhost', 6080))
            sock.close()
            
            if novnc_result == 0:
                test_results["tests"]["novnc_port_open"] = "✅ noVNC port 6080 is accessible"
            else:
                test_results["tests"]["novnc_port_open"] = "❌ noVNC port 6080 is not accessible"
        except Exception as e:
            test_results["tests"]["novnc_port_open"] = f"❌ noVNC port test failed: {str(e)}"
        
        # Process status check
        try:
            active_processes = len([p for p in novnc_processes if p and p.poll() is None])
            test_results["tests"]["novnc_processes"] = f"✅ {active_processes} noVNC processes running"
        except Exception as e:
            test_results["tests"]["novnc_processes"] = f"❌ Process check failed: {str(e)}"
        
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
        """ℹ️ Get information about Analytics Testing Service with validation fix"""
        return {
            "service": "Adobe Analytics Testing Service with Validation Fix",
            "version": "1.2.0",
            "description": "Automated testing service for Adobe Analytics implementations with validation fix, remote desktop access, and GUI browser automation",
            "capabilities": [
                "Form interaction testing",
                "Button click validation", 
                "Adobe Data Layer validation",
                "Page load event checking",
                "Real-time job monitoring",
                "Background processing",
                "Remote desktop access via noVNC",
                "GUI browser automation",
                "Enhanced debugging mode",
                "Validation fix for Linux servers",
                "Windows-equivalent validation results",
                "Comprehensive validation debugging"
            ],
            "endpoints": {
                "start_test": "/api/v1/analytics/test",
                "enhanced_test": "/api/v1/analytics/enhanced-test",
                "validation_test": "/api/v1/analytics/validation-test",
                "debug_validation": "/api/v1/analytics/debug-validation",
                "fix_config_path": "/api/v1/analytics/fix-config-path",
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
            },
            "validation_fix": {
                "enabled": enhanced_features_available,
                "description": "Fixes validation skipping issue on Linux servers",
                "expected_result": "Same validation results as Windows local environment"
            }
        }
    
    print("✅ Analytics endpoints with validation fix and debugging included successfully")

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
    """Root endpoint with API information and validation fix info."""
    return {
        "message": "Welcome to Project Management API with Adobe AEP & Analytics Integration + Validation Fix + noVNC",
        "version": "1.2.0",
        "docs": "/docs",
        "admin": "/admin" if admin_status == "active" else None,
        "adobe_aep": "/adobe" if adobe_status == "active" else None,
        "adobe_api": "/api/adobe",
        "analytics": "/api/v1/analytics" if analytics_status == "active" else None,
        "analytics_info": "/api/v1/analytics/info" if analytics_status == "active" else None,
        "validation_test": "/api/v1/analytics/validation-test" if analytics_status == "active" else None,
        "debug_validation": "/api/v1/analytics/debug-validation" if analytics_status == "active" else None,
        "remote_desktop": "http://localhost:6080" if platform.system() != "Windows" else None,
        "status": "running",
        "integrations": {
            "adobe_aep": {"status": adobe_status},
            "analytics_testing": {"status": analytics_status},
            "admin_panel": {"status": admin_status},
            "database": {"status": database_status},
            "novnc": {"status": "active" if platform.system() != "Windows" else "not_available"},
            "validation_fix": {"status": "active", "description": "Fixes Linux validation issues"}
        }
    }

# Health check endpoint
@app.get("/health", tags=["Health"])
def health_check():
    """Health check endpoint for monitoring with validation fix status."""
    novnc_status = "active" if len([p for p in novnc_processes if p and p.poll() is None]) > 0 else "inactive"
    
    return {
        "status": "healthy",
        "database": database_status,
        "adobe_aep_integration": adobe_status,
        "analytics_service": analytics_status,
        "novnc_service": novnc_status,
        "admin_panel": admin_status,
        "validation_fix": "active",
        "services": {
            "project_management": "healthy",
            "adobe_aep": adobe_status, 
            "analytics_testing": analytics_status,
            "database": database_status,
            "admin_panel": admin_status,
            "novnc": novnc_status,
            "validation_fix": "active",
            "remote_desktop": "http://localhost:6080" if novnc_status == "active" else None
        }
    }

if __name__ == "__main__":
    import uvicorn
    
    print("🚀 Starting Project Management API with integrations, validation fix, and noVNC...")
    print(f"🖥️  Platform: {platform.system()}")
    print(f"🐍 Python: {platform.python_version()}")
    print(f"📊 Adobe AEP Integration: {adobe_status}")
    print(f"🔍 Analytics Service: {analytics_status}")
    print(f"⚙️ Admin Panel: {admin_status}")
    print(f"🗄️ Database: {database_status}")
    print(f"🔧 Validation Fix: {'✅ Active' if analytics_available else '❌ Inactive'}")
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
        print("🎯 Validation Test: http://localhost:8000/api/v1/analytics/validation-test")
        print("🔍 Debug Validation: http://localhost:8000/api/v1/analytics/debug-validation")
    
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
        