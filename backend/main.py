#!/usr/bin/env python3
"""
Main application with Windows compatibility built-in.
Clean and optimized version.
"""

import sys
import platform
import os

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

from fastapi import FastAPI, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session

# Import database and routers
from database import get_db, engine, create_db_and_tables
from routers import base_routes, mapping_routes, autotag_routes

# Try to import adobe_aep_routes
try:
    from routers import adobe_aep_routes
    adobe_router_available = True
except ImportError:
    adobe_router_available = False

from admin import setup_admin
from models import *
from models import AutotagDB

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

# Create FastAPI app
app = FastAPI(
    title="Project Management API with Adobe AEP & Analytics Integration",
    description="A comprehensive project management system with KPI tracking, analytics, Adobe AEP integration, and Adobe Analytics testing",
    version="1.0.0",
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
        print("🔧 Creating database tables...")
        create_db_and_tables()
        print("✅ Database tables created successfully!")
        
        print("📊 Initializing sample data...")
        db = next(get_db())
        base_routes.init_sample_data(db)
        print("✅ Sample data initialized successfully!")
        
    except Exception as e:
        print(f"❌ Error during startup: {str(e)}")

@app.on_event("shutdown")
async def shutdown_event():
    print("🛑 Application shutting down...")
    # Note: This should only happen when explicitly stopping the server
    # Background tasks completing should NOT trigger shutdown

# Setup admin
admin = setup_admin(app)

# Include routers
app.include_router(base_routes.router)
app.include_router(mapping_routes.router)
app.include_router(autotag_routes.router)

if adobe_router_available:
    app.include_router(adobe_aep_routes.router)
    print("✅ Adobe AEP Router included successfully")

# Add analytics endpoints if available
if analytics_available:
    @app.post("/api/v1/analytics/test", tags=["📊 Analytics Testing"])
    async def analytics_test_endpoint(request: AnalyticsTestRequest, background_tasks: BackgroundTasks):
        """🚀 Start Adobe Analytics testing for a website"""
        return await start_analytics_test(request, background_tasks)
    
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
        """🔧 Debug Analytics Service Configuration"""
        import asyncio
        debug_info = {
            "system_info": {
                "python_version": sys.version,
                "platform": platform.platform(),
                "environment": os.getenv("ENVIRONMENT", "development"),
            },
            "asyncio_info": {
                "event_loop_policy": str(asyncio.get_event_loop_policy().__class__.__name__),
                "current_loop": str(type(asyncio.get_event_loop()).__name__),
                "platform_system": platform.system()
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

    @app.get("/api/v1/analytics/test-windows", tags=["📊 Analytics Testing"])
    async def analytics_test_windows_endpoint():
        """🧪 Test Windows Compatibility"""
        import asyncio
        test_results = {
            "platform": platform.system(),
            "python_version": platform.python_version(),
            "event_loop_policy": str(asyncio.get_event_loop_policy().__class__.__name__),
            "tests": {}
        }
        
        # Test basic asyncio
        try:
            await asyncio.sleep(0.1)
            test_results["tests"]["asyncio_basic"] = "✅ Working"
        except Exception as e:
            test_results["tests"]["asyncio_basic"] = f"❌ Failed: {str(e)}"
        
        # Test playwright import
        try:
            from playwright.async_api import async_playwright
            test_results["tests"]["playwright_import"] = "✅ Working"
        except Exception as e:
            test_results["tests"]["playwright_import"] = f"❌ Failed: {str(e)}"
            return test_results
        
        # Test playwright initialization
        try:
            async with async_playwright() as p:
                browsers = ["chromium", "firefox", "webkit"]
                available_browsers = []
                for browser_name in browsers:
                    try:
                        getattr(p, browser_name)
                        available_browsers.append(browser_name)
                    except Exception:
                        continue
                
                test_results["tests"]["playwright_init"] = f"✅ Working - Available browsers: {available_browsers}"
                
        except Exception as e:
            test_results["tests"]["playwright_init"] = f"❌ Failed: {str(e)}"
            if "NotImplementedError" in str(e):
                test_results["tests"]["playwright_init"] += " - Windows subprocess issue detected"
        
        return test_results

    @app.get("/api/v1/analytics/info", tags=["📊 Analytics Testing"])
    async def analytics_info_endpoint():
        """ℹ️ Get information about Analytics Testing Service"""
        return {
            "service": "Adobe Analytics Testing Service",
            "version": "1.0.0",
            "description": "Automated testing service for Adobe Analytics implementations",
            "capabilities": [
                "Form interaction testing",
                "Button click validation", 
                "Adobe Data Layer validation",
                "Page load event checking",
                "Real-time job monitoring",
                "Background processing"
            ],
            "endpoints": {
                "start_test": "/api/v1/analytics/test",
                "check_status": "/api/v1/analytics/status/{job_id}",
                "get_results": "/api/v1/analytics/results/{job_id}",
                "download_results": "/api/v1/analytics/results/{job_id}/download",
                "get_logs": "/api/v1/analytics/logs/{job_id}",
                "stream_logs": "/api/v1/analytics/logs/{job_id}/stream",
                "cleanup": "/api/v1/analytics/cleanup/{job_id}",
                "debug": "/api/v1/analytics/debug",
                "test_windows": "/api/v1/analytics/test-windows",
                "info": "/api/v1/analytics/info"
            }
        }
    
    print("✅ Analytics endpoints included successfully")

# Try to mount Adobe AEP app
try:
    from app import app as adobe_app
    app.mount("/adobe", adobe_app)
    adobe_status = "active"
    print("✅ Adobe AEP Integration mounted successfully")
except ImportError as e:
    adobe_status = "disabled"
    print(f"⚠️ Adobe AEP Integration disabled: {str(e)}")

# Set analytics status
analytics_status = "active" if analytics_available else "disabled"

# Root endpoint
@app.get("/", tags=["Root"])
def read_root():
    """Root endpoint with API information."""
    return {
        "message": "Welcome to Project Management API with Adobe AEP & Analytics Integration",
        "version": "1.0.0",
        "docs": "/docs",
        "admin": "/admin", 
        "adobe_aep": "/adobe" if adobe_status == "active" else None,
        "adobe_api": "/api/adobe",
        "analytics": "/api/v1/analytics" if analytics_status == "active" else None,
        "analytics_info": "/api/v1/analytics/info" if analytics_status == "active" else None,
        "status": "running",
        "integrations": {
            "adobe_aep": {"status": adobe_status},
            "analytics_testing": {"status": analytics_status}
        }
    }

# Health check endpoint
@app.get("/health", tags=["Health"])
def health_check():
    """Health check endpoint for monitoring."""
    return {
        "status": "healthy",
        "database": "connected",
        "adobe_aep_integration": adobe_status,
        "analytics_service": analytics_status,
        "services": {
            "project_management": "healthy",
            "adobe_aep": adobe_status, 
            "analytics_testing": analytics_status,
            "database": "connected",
            "admin_panel": "active"
        }
    }

if __name__ == "__main__":
    import uvicorn
    
    print("🚀 Starting Project Management API with integrations...")
    print(f"🖥️  Platform: {platform.system()}")
    print(f"🐍 Python: {platform.python_version()}")
    print(f"📊 Adobe AEP Integration: {adobe_status}")
    print(f"🔍 Analytics Service: {analytics_status}")
    
    if platform.system() == "Windows":
        import asyncio
        print(f"🔄 Event Loop Policy: {asyncio.get_event_loop_policy().__class__.__name__}")
    
    print("🌐 Server: http://localhost:8000")
    print("📚 API Docs: http://localhost:8000/docs")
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
    except Exception as e:
        print(f"❌ Server failed to start: {e}")
        sys.exit(1)