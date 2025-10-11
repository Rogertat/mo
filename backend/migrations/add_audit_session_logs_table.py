#!/usr/bin/env python3
"""
Migration: Add audit_session_logs table for real-time audit logging
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import create_connection_string, create_engine
from sqlmodel import text
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def run_migration():
    """Add audit_session_logs table"""
    try:
        engine = create_engine(create_connection_string())
        
        with engine.connect() as conn:
            # Check if table already exists
            result = conn.execute(text("""
                SELECT COUNT(*) as count 
                FROM information_schema.tables 
                WHERE table_schema = DATABASE() 
                AND table_name = 'audit_session_logs'
            """))
            
            table_exists = result.fetchone()[0] > 0
            
            if table_exists:
                logger.info("Table 'audit_session_logs' already exists, skipping creation")
                return
            
            # Create audit_session_logs table
            conn.execute(text("""
                CREATE TABLE audit_session_logs (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    audit_session_id VARCHAR(255) NOT NULL,
                    project_id INT,
                    level VARCHAR(20) NOT NULL,
                    message VARCHAR(1000) NOT NULL,
                    url VARCHAR(500),
                    created_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_audit_session_id (audit_session_id),
                    INDEX idx_project_id (project_id),
                    INDEX idx_created_date (created_date),
                    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """))
            
            conn.commit()
            logger.info("✅ Successfully created 'audit_session_logs' table")
            
    except Exception as e:
        logger.error(f"❌ Error creating audit_session_logs table: {e}")
        raise

if __name__ == "__main__":
    run_migration()
