import os
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from database import get_db, engine, Base
from routers import base_routes, mapping_routes
from admin import setup_admin
from models import *

# Create FastAPI app instance
app = FastAPI(title="Project Management API")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create database tables
Base.metadata.create_all(bind=engine)

# Setup SQLAdmin
admin = setup_admin(app)

# Include routers
app.include_router(base_routes.router)
app.include_router(mapping_routes.router)

# Initialize sample data on startup
@app.on_event("startup")
async def startup_event():
    db = next(get_db())
    base_routes.init_sample_data(db)

# Root endpoint
@app.get("/")
def read_root():
    return {"message": "Welcome to Project Management API"}
    

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)