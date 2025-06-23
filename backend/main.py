import os
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session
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
# Explicitly import all models to ensure they're loaded for table creation
from models import (
    UserDB, Industry, ProjectDB, GoalDB, KpiCategoryDB, KpiDB, 
    TypeDB, MetricDB, DimensionDB, EvarDB, PropertyDB, EventDB,
    MapGoalKpiDB, MapGoalKpiCategoryDB, MapKpiCategoryKpiDB,
    MapKpiMetricDB, MapKpiDimensionDB, MapMetricEventDB,
    MapDimensionEvarDB, MapDimensionPropertyDB, MapGoalKpiCategoryKpiDB,
    KpiStructuredDetailsDB, ProjectCompleteDetailsDB, MapGoalIndustryDB,
    AutotagDB
)

# Create FastAPI app instance
app = FastAPI(
    title="Project Management API with Adobe AEP Integration",
    description="A comprehensive project management system with KPI tracking, analytics, and Adobe AEP integration",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify actual origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create database tables on startup
@app.on_event("startup")
async def startup_event():
    """Initialize database and sample data on application startup."""
    try:
        # Create all database tables
        print("🔧 Creating database tables...")
        create_db_and_tables()
        print("✅ Database tables created successfully!")
        
        # Initialize sample data
        print("📊 Initializing sample data...")
        db = next(get_db())
        base_routes.init_sample_data(db)
        print("✅ Sample data initialized successfully!")
        
        print("🚀 Application startup completed!")
        
    except Exception as e:
        print(f"❌ Error during startup: {str(e)}")
        # Don't crash the app, but log the error
        import traceback
        traceback.print_exc()

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on application shutdown."""
    print("🛑 Application shutting down...")

# Setup SQLAdmin
admin = setup_admin(app)

# Include API routers
app.include_router(base_routes.router)
app.include_router(mapping_routes.router)
app.include_router(autotag_routes.router)

# Include Adobe AEP router if available
if adobe_router_available:
    app.include_router(adobe_aep_routes.router)
    print("✅ Adobe AEP Router included successfully at /api/adobe")

# Try to mount Adobe AEP app if dependencies are available
try:
    from app import app as adobe_app
    app.mount("/adobe", adobe_app)
    adobe_status = "active"
    adobe_message = "Adobe AEP integration active at /adobe"
    print("✅ Adobe AEP Integration mounted successfully at /adobe")
except ImportError as e:
    adobe_status = "disabled"
    adobe_message = f"Adobe AEP integration disabled - missing dependency: {str(e)}"
    print(f"⚠️ Adobe AEP Integration disabled: {str(e)}")
    print("💡 To enable: pip install aiofiles")

# Root endpoint
@app.get("/", tags=["Root"])
def read_root():
    """Root endpoint with API information."""
    return {
        "message": "Welcome to Project Management API with Adobe AEP Integration",
        "version": "1.0.0",
        "docs": "/docs",
        "admin": "/admin", 
        "adobe_aep": "/adobe" if adobe_status == "active" else None,
        "adobe_docs": "/adobe/docs" if adobe_status == "active" else None,
        "adobe_api": "/api/adobe",
        "status": "running",
        "integrations": {
            "adobe_aep_standalone": {
                "status": adobe_status,
                "base_path": "/adobe" if adobe_status == "active" else None,
                "description": "Adobe Experience Platform Launch Property and Extension Management (Standalone App)",
                "message": adobe_message
            },
            "adobe_aep_integrated": {
                "status": "active",
                "base_path": "/api/adobe",
                "description": "Integrated Adobe AEP API using Autotag Configuration Management",
                "endpoints": {
                    "dynamic_auth": "/api/adobe/auth/token/dynamic",
                    "dynamic_property": "/api/adobe/properties/dynamic/{company_id}",
                    "workflow": "/api/adobe/workflow/property-with-extensions",
                    "properties": "/api/adobe/properties",
                    "extensions": "/api/adobe/extensions/templates",
                    "auth_autotag": "/api/adobe/auth/token/{autotag_id}",
                    "health": "/api/adobe/health"
                },
                "features": [
                    "Dynamic OAuth Token Management with Client Parameters",
                    "Dynamic Property Creation with Bearer Token",
                    "Property Creation with Autotag Configs",
                    "Extension Management with Templates",
                    "Flexible Authentication (Autotag + Dynamic)",
                    "Workflow Automation",
                    "Comprehensive Logging"
                ]
            }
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
        "timestamp": "2025-05-26",
        "services": {
            "project_management": "healthy",
            "adobe_aep": adobe_status, 
            "database": "connected",
            "admin_panel": "active"
        }
    }

# API information endpoint
@app.get("/api/info", tags=["Info"])
def api_info():
    """Get API information and available endpoints."""
    base_endpoints = {
        "projects": "/api/projects",
        "goals": "/api/goals", 
        "kpis": "/api/kpis",
        "users": "/api/users",
        "autotag": "/api/autotag",
        "adobe_aep_api": "/api/adobe",
        "admin": "/admin",
        "docs": "/docs"
    }
    
    if adobe_status == "active":
        base_endpoints.update({
            "adobe_aep": "/adobe",
            "adobe_docs": "/adobe/docs"
        })
    
    adobe_features = [
        "Property Creation and Management",
        "Extension Management (Adobe Analytics, Data Layer, etc.)",
        "OAuth Token Management", 
        "Automated Workflows",
        "Batch Processing with Retry Logic",
        "Enhanced Logging and Response Tracking"
    ] if adobe_status == "active" else ["Adobe AEP integration available after installing dependencies"]
    
    # Always include the integrated Adobe API features
    adobe_features.extend([
        "Integrated Adobe AEP API at /api/adobe",
        "Autotag Configuration Management",
        "Property and Extension Creation", 
        "Token Management with Autotag Credentials"
    ])
    
    return {
        "title": "Project Management API with Adobe AEP Integration",
        "description": "Comprehensive project management with KPI tracking and Adobe AEP integration",
        "version": "1.0.0",
        "features": [
            "Project Management",
            "KPI Tracking", 
            "Goal Management",
            "Analytics Integration",
            "User Management",
            "Relationship Mapping",
            "Autotag Configuration"
        ] + (["Adobe AEP Property Management", "Adobe Launch Extension Management"] if adobe_status == "active" else []),
        "endpoints": base_endpoints,
        "adobe_aep_features": adobe_features,
        "adobe_integration_status": adobe_status
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True, reload_dirs=["./"], log_level="info") 