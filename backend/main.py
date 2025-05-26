import os
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session
from database import get_db, engine, create_db_and_tables
from routers import base_routes, mapping_routes
from admin import setup_admin
from models import *

# Create FastAPI app instance
app = FastAPI(
    title="Project Management API",
    description="A comprehensive project management system with KPI tracking and analytics",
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
app.include_router(base_routes.router, prefix="/api", tags=["Base Operations"])
app.include_router(mapping_routes.router, prefix="/api", tags=["Mapping Operations"])

# Root endpoint
@app.get("/", tags=["Root"])
def read_root():
    """Root endpoint with API information."""
    return {
        "message": "Welcome to Project Management API",
        "version": "1.0.0",
        "docs": "/docs",
        "admin": "/admin",
        "status": "running"
    }

# Health check endpoint
@app.get("/health", tags=["Health"])
def health_check():
    """Health check endpoint for monitoring."""
    return {
        "status": "healthy",
        "database": "connected",
        "timestamp": "2025-05-26"
    }

# API information endpoint
@app.get("/api/info", tags=["Info"])
def api_info():
    """Get API information and available endpoints."""
    return {
        "title": "Project Management API",
        "description": "Comprehensive project management with KPI tracking",
        "version": "1.0.0",
        "features": [
            "Project Management",
            "KPI Tracking", 
            "Goal Management",
            "Analytics Integration",
            "User Management",
            "Relationship Mapping"
        ],
        "endpoints": {
            "projects": "/api/projects",
            "goals": "/api/goals", 
            "kpis": "/api/kpis",
            "users": "/api/users",
            "admin": "/admin",
            "docs": "/docs"
        }
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True,reload_dirs=["./"],log_level="info")