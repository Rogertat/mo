#!/usr/bin/env python3
"""
Migration script to add script and implementation statistics columns to autotag tables
"""

import mysql.connector
from mysql.connector import Error
import logging
import os
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database configuration from environment variables
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'user': os.getenv('DB_USER', 'root'),
    'password': os.getenv('DB_PASSWORD', ''),
    'database': os.getenv('DB_NAME', 'acc_xdr'),
    'port': os.getenv('DB_PORT', '3306')
}

def add_script_columns():
    """Add new columns for script data and implementation statistics"""
    
    connection = None
    try:
        # Log database configuration (without password)
        logger.info(f"📡 Connecting to MySQL database:")
        logger.info(f"   Host: {DB_CONFIG['host']}:{DB_CONFIG['port']}")
        logger.info(f"   User: {DB_CONFIG['user']}")
        logger.info(f"   Database: {DB_CONFIG['database']}")
        
        # Connect to MySQL database
        connection = mysql.connector.connect(
            host=DB_CONFIG['host'],
            user=DB_CONFIG['user'],
            password=DB_CONFIG['password'],
            database=DB_CONFIG['database'],
            port=int(DB_CONFIG['port'])
        )
        cursor = connection.cursor()
        
        logger.info("🔄 Starting migration to add script columns...")
        
        # Add columns to autotag table
        autotag_columns = [
            "ADD COLUMN environment_id VARCHAR(255) DEFAULT NULL",
            "ADD COLUMN environment_name VARCHAR(255) DEFAULT NULL",
            "ADD COLUMN environment_stage VARCHAR(50) DEFAULT NULL",
            "ADD COLUMN library_url TEXT DEFAULT NULL",
            "ADD COLUMN head_tag_script TEXT DEFAULT NULL",
            "ADD COLUMN data_elements_count INT DEFAULT 0",
            "ADD COLUMN rules_count INT DEFAULT 0",
            "ADD COLUMN script_async BOOLEAN DEFAULT TRUE",
            "ADD COLUMN implementation_completed_at DATETIME DEFAULT NULL",
            "ADD COLUMN script_extracted BOOLEAN DEFAULT FALSE"
        ]
        
        for column in autotag_columns:
            try:
                cursor.execute(f"ALTER TABLE autotag {column}")
                logger.info(f"✅ Added column to autotag: {column}")
            except Error as e:
                if "Duplicate column name" in str(e):
                    logger.warning(f"⚠️ Column already exists in autotag: {column}")
                else:
                    raise e
        
        # Add columns to autotag_configure table
        autotag_configure_columns = [
            "ADD COLUMN environment_details JSON DEFAULT NULL",
            "ADD COLUMN head_tag_scripts JSON DEFAULT NULL",
            "ADD COLUMN data_elements_count INT DEFAULT 0",
            "ADD COLUMN rules_count INT DEFAULT 0",
            "ADD COLUMN extensions_count INT DEFAULT 0",
            "ADD COLUMN environments_created INT DEFAULT 0",
            "ADD COLUMN script_data JSON DEFAULT NULL",
            "ADD COLUMN completion_details JSON DEFAULT NULL"
        ]
        
        for column in autotag_configure_columns:
            try:
                cursor.execute(f"ALTER TABLE autotag_configure {column}")
                logger.info(f"✅ Added column to autotag_configure: {column}")
            except Error as e:
                if "Duplicate column name" in str(e):
                    logger.warning(f"⚠️ Column already exists in autotag_configure: {column}")
                else:
                    raise e
        
        # Commit changes
        connection.commit()
        logger.info("✅ Migration completed successfully!")
        
        return True
        
    except Error as e:
        logger.error(f"❌ Error during migration: {e}")
        if connection:
            connection.rollback()
        return False
        
    finally:
        if connection and connection.is_connected():
            cursor.close()
            connection.close()
            logger.info("🔌 Database connection closed")

def rollback_script_columns():
    """Rollback the migration by removing the added columns"""
    
    connection = None
    try:
        # Connect to MySQL database
        connection = mysql.connector.connect(
            host=DB_CONFIG['host'],
            user=DB_CONFIG['user'],
            password=DB_CONFIG['password'],
            database=DB_CONFIG['database'],
            port=int(DB_CONFIG['port'])
        )
        cursor = connection.cursor()
        
        logger.info("🔄 Starting rollback of script columns migration...")
        
        # Remove columns from autotag table
        autotag_columns = [
            "DROP COLUMN environment_id",
            "DROP COLUMN environment_name",
            "DROP COLUMN environment_stage",
            "DROP COLUMN library_url",
            "DROP COLUMN head_tag_script",
            "DROP COLUMN data_elements_count",
            "DROP COLUMN rules_count",
            "DROP COLUMN script_async",
            "DROP COLUMN implementation_completed_at",
            "DROP COLUMN script_extracted"
        ]
        
        for column in autotag_columns:
            try:
                cursor.execute(f"ALTER TABLE autotag {column}")
                logger.info(f"✅ Removed column from autotag: {column}")
            except Error as e:
                if "check that column/key exists" in str(e):
                    logger.warning(f"⚠️ Column doesn't exist in autotag: {column}")
                else:
                    raise e
        
        # Remove columns from autotag_configure table
        autotag_configure_columns = [
            "DROP COLUMN environment_details",
            "DROP COLUMN head_tag_scripts",
            "DROP COLUMN data_elements_count",
            "DROP COLUMN rules_count",
            "DROP COLUMN extensions_count",
            "DROP COLUMN environments_created",
            "DROP COLUMN script_data",
            "DROP COLUMN completion_details"
        ]
        
        for column in autotag_configure_columns:
            try:
                cursor.execute(f"ALTER TABLE autotag_configure {column}")
                logger.info(f"✅ Removed column from autotag_configure: {column}")
            except Error as e:
                if "check that column/key exists" in str(e):
                    logger.warning(f"⚠️ Column doesn't exist in autotag_configure: {column}")
                else:
                    raise e
        
        # Commit changes
        connection.commit()
        logger.info("✅ Rollback completed successfully!")
        
        return True
        
    except Error as e:
        logger.error(f"❌ Error during rollback: {e}")
        if connection:
            connection.rollback()
        return False
        
    finally:
        if connection and connection.is_connected():
            cursor.close()
            connection.close()
            logger.info("🔌 Database connection closed")

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "rollback":
        print("🔄 Rolling back script columns migration...")
        success = rollback_script_columns()
    else:
        print("🔄 Running script columns migration...")
        success = add_script_columns()
    
    if success:
        print("✅ Migration completed successfully!")
    else:
        print("❌ Migration failed!")
        sys.exit(1) 