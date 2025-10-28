#!/usr/bin/env python3
"""
Database Migration: Add Analytics Presence Audit Tables
This script adds the new tables for analytics presence audit functionality.
"""

import sys
import os
from pathlib import Path

# Add the backend directory to the Python path
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlmodel import SQLModel, create_engine, text
from database import create_connection_string
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def create_analytics_presence_audit_tables():
    """Create the analytics presence audit tables"""
    
    # Get database URL
    database_url = create_connection_string()
    engine = create_engine(database_url)
    
    # SQL statements to create the new tables
    create_tables_sql = """
    -- Create analytics_presence_audits table
    CREATE TABLE IF NOT EXISTS analytics_presence_audits (
        id INTEGER PRIMARY KEY AUTO_INCREMENT,
        project_id INTEGER NOT NULL,
        audit_session_id VARCHAR(255) NOT NULL,
        url VARCHAR(500) NOT NULL,
        overall_status VARCHAR(20) NOT NULL,
        health_score INTEGER DEFAULT 0,
        total_scenarios INTEGER DEFAULT 0,
        passed_scenarios INTEGER DEFAULT 0,
        failed_scenarios INTEGER DEFAULT 0,
        warning_scenarios INTEGER DEFAULT 0,
        evidence_summary JSON,
        recommendations JSON,
        technical_details JSON,
        created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (project_id) REFERENCES projects (id),
        UNIQUE (audit_session_id)
    );
    
    -- Create analytics_presence_scenarios table
    CREATE TABLE IF NOT EXISTS analytics_presence_scenarios (
        id INTEGER PRIMARY KEY AUTO_INCREMENT,
        audit_id INTEGER NOT NULL,
        scenario_id VARCHAR(100) NOT NULL,
        scenario_title VARCHAR(255) NOT NULL,
        status VARCHAR(20) NOT NULL,
        evidence JSON,
        details VARCHAR(1000),
        recommendation VARCHAR(1000),
        created_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (audit_id) REFERENCES analytics_presence_audits (id) ON DELETE CASCADE
    );
    
    -- Create indexes for better performance
    CREATE INDEX idx_analytics_presence_audits_project_id ON analytics_presence_audits(project_id);
    CREATE INDEX idx_analytics_presence_audits_session_id ON analytics_presence_audits(audit_session_id);
    CREATE INDEX idx_analytics_presence_audits_created_date ON analytics_presence_audits(created_date);
    CREATE INDEX idx_analytics_presence_scenarios_audit_id ON analytics_presence_scenarios(audit_id);
    CREATE INDEX idx_analytics_presence_scenarios_scenario_id ON analytics_presence_scenarios(scenario_id);
    """
    
    try:
        with engine.connect() as connection:
            # Execute the SQL statements
            for statement in create_tables_sql.split(';'):
                statement = statement.strip()
                if statement:
                    logger.info(f"Executing: {statement[:50]}...")
                    try:
                        connection.execute(text(statement))
                    except Exception as e:
                        if "Duplicate key name" in str(e) or "already exists" in str(e):
                            logger.info(f"Index already exists, skipping: {statement[:50]}...")
                        else:
                            raise
            
            connection.commit()
            logger.info("✅ Analytics presence audit tables created successfully!")
            
    except Exception as e:
        logger.error(f"❌ Error creating tables: {e}")
        raise

def verify_tables_created():
    """Verify that the tables were created successfully"""
    
    database_url = create_connection_string()
    engine = create_engine(database_url)
    
    verify_sql = """
    SELECT table_name FROM information_schema.tables 
    WHERE table_schema = DATABASE() AND table_name IN ('analytics_presence_audits', 'analytics_presence_scenarios');
    """
    
    try:
        with engine.connect() as connection:
            result = connection.execute(text(verify_sql))
            tables = [row[0] for row in result.fetchall()]
            
            if 'analytics_presence_audits' in tables and 'analytics_presence_scenarios' in tables:
                logger.info("✅ Tables verified successfully!")
                logger.info(f"Created tables: {', '.join(tables)}")
                return True
            else:
                logger.error("❌ Tables not found after creation")
                return False
                
    except Exception as e:
        logger.error(f"❌ Error verifying tables: {e}")
        return False

def main():
    """Main migration function"""
    logger.info("🚀 Starting Analytics Presence Audit Tables Migration")
    logger.info("=" * 60)
    
    try:
        # Create the tables
        create_analytics_presence_audit_tables()
        
        # Verify creation
        if verify_tables_created():
            logger.info("🎉 Migration completed successfully!")
            logger.info("=" * 60)
            logger.info("📋 Next Steps:")
            logger.info("1. Test the API endpoints")
            logger.info("2. Integrate with the frontend dashboard")
            logger.info("3. Run analytics presence audits")
        else:
            logger.error("❌ Migration failed - tables not created properly")
            sys.exit(1)
            
    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
