#!/usr/bin/env python3
"""
Database Migration Script - Create Analytics Presence Audit Tables
This script creates the missing analytics_presence_audits and analytics_presence_scenarios tables
"""

import sys
import os
import logging
from sqlmodel import SQLModel, create_engine, Session
from sqlalchemy import text

# Add the backend directory to Python path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import models
from models import AnalyticsPresenceAuditDB, AnalyticsPresenceScenarioDB, ProjectDB
from database import engine, get_db

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def create_analytics_tables():
    """Create analytics presence audit tables"""
    try:
        logger.info("🔧 Creating analytics presence audit tables...")
        
        # Create all tables defined in models
        SQLModel.metadata.create_all(engine)
        
        logger.info(" Analytics presence audit tables created successfully!")
        
        # Verify tables exist
        with Session(engine) as session:
            # Check if analytics_presence_audits table exists
            result = session.execute(text("""
                SELECT COUNT(*) as count 
                FROM information_schema.tables 
                WHERE table_schema = DATABASE() 
                AND table_name = 'analytics_presence_audits'
            """))
            
            audits_table_exists = result.fetchone()[0] > 0
            
            # Check if analytics_presence_scenarios table exists
            result = session.execute(text("""
                SELECT COUNT(*) as count 
                FROM information_schema.tables 
                WHERE table_schema = DATABASE() 
                AND table_name = 'analytics_presence_scenarios'
            """))
            
            scenarios_table_exists = result.fetchone()[0] > 0
            
            logger.info(f"📊 analytics_presence_audits table exists: {audits_table_exists}")
            logger.info(f"📊 analytics_presence_scenarios table exists: {scenarios_table_exists}")
            
            if audits_table_exists and scenarios_table_exists:
                logger.info(" All analytics tables verified successfully!")
                return True
            else:
                logger.error("❌ Some analytics tables are missing!")
                return False
                
    except Exception as e:
        logger.error(f"❌ Error creating analytics tables: {str(e)}")
        return False

def check_database_connection():
    """Check database connection"""
    try:
        with Session(engine) as session:
            result = session.execute(text("SELECT 1"))
            logger.info(" Database connection successful!")
            return True
    except Exception as e:
        logger.error(f"❌ Database connection failed: {str(e)}")
        return False

def main():
    """Main function"""
    logger.info("🚀 Starting analytics tables creation...")
    
    # Check database connection
    if not check_database_connection():
        logger.error("❌ Cannot proceed without database connection")
        return False
    
    # Create analytics tables
    success = create_analytics_tables()
    
    if success:
        logger.info("🎉 Analytics tables creation completed successfully!")
        logger.info("📋 Tables created:")
        logger.info("   - analytics_presence_audits")
        logger.info("   - analytics_presence_scenarios")
        logger.info("🔗 You can now run analytics presence audits!")
    else:
        logger.error("❌ Analytics tables creation failed!")
    
    return success

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
