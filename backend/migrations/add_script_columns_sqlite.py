#!/usr/bin/env python3
"""
SQLite Migration script to add script and implementation statistics columns to autotag tables
"""

import sqlite3
import logging
from datetime import datetime
import os

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def add_script_columns():
    """Add new columns for script data and implementation statistics"""
    
    # Database file path
    db_path = "projects.db"
    
    if not os.path.exists(db_path):
        logger.error(f"❌ Database file {db_path} not found")
        return False
    
    try:
        # Connect to SQLite database
        connection = sqlite3.connect(db_path)
        cursor = connection.cursor()
        
        logger.info("🔄 Starting SQLite script columns migration...")
        
        # Autotag table columns
        autotag_columns = [
            "ALTER TABLE autotag ADD COLUMN environment_id VARCHAR(255);",
            "ALTER TABLE autotag ADD COLUMN environment_name VARCHAR(255);",
            "ALTER TABLE autotag ADD COLUMN environment_stage VARCHAR(50);", 
            "ALTER TABLE autotag ADD COLUMN library_url TEXT;",
            "ALTER TABLE autotag ADD COLUMN head_tag_script TEXT;",
            "ALTER TABLE autotag ADD COLUMN data_elements_count INTEGER DEFAULT 0;",
            "ALTER TABLE autotag ADD COLUMN rules_count INTEGER DEFAULT 0;",
            "ALTER TABLE autotag ADD COLUMN script_async BOOLEAN DEFAULT 1;",
            "ALTER TABLE autotag ADD COLUMN implementation_completed_at DATETIME;",
            "ALTER TABLE autotag ADD COLUMN script_extracted BOOLEAN DEFAULT 0;"
        ]
        
        # Autotag_configure table columns  
        autotag_configure_columns = [
            "ALTER TABLE autotag_configure ADD COLUMN environment_details TEXT;",  # JSON
            "ALTER TABLE autotag_configure ADD COLUMN head_tag_scripts TEXT;",     # JSON
            "ALTER TABLE autotag_configure ADD COLUMN data_elements_count INTEGER DEFAULT 0;",
            "ALTER TABLE autotag_configure ADD COLUMN rules_count INTEGER DEFAULT 0;",
            "ALTER TABLE autotag_configure ADD COLUMN extensions_count INTEGER DEFAULT 0;",
            "ALTER TABLE autotag_configure ADD COLUMN environments_created INTEGER DEFAULT 0;",
            "ALTER TABLE autotag_configure ADD COLUMN script_data TEXT;",          # JSON
            "ALTER TABLE autotag_configure ADD COLUMN completion_details TEXT;"    # JSON
        ]
        
        # Execute autotag table alterations
        logger.info("📋 Adding columns to autotag table...")
        for column_sql in autotag_columns:
            try:
                cursor.execute(column_sql)
                logger.info(f"   ✅ {column_sql.split('ADD COLUMN')[1].strip()}")
            except sqlite3.OperationalError as e:
                if "duplicate column name" in str(e).lower():
                    logger.warning(f"   ⚠️ Column already exists: {column_sql.split('ADD COLUMN')[1].strip()}")
                else:
                    raise
        
        # Execute autotag_configure table alterations
        logger.info("📋 Adding columns to autotag_configure table...")
        for column_sql in autotag_configure_columns:
            try:
                cursor.execute(column_sql)
                logger.info(f"   ✅ {column_sql.split('ADD COLUMN')[1].strip()}")
            except sqlite3.OperationalError as e:
                if "duplicate column name" in str(e).lower():
                    logger.warning(f"   ⚠️ Column already exists: {column_sql.split('ADD COLUMN')[1].strip()}")
                else:
                    raise
        
        # Commit changes
        connection.commit()
        logger.info("✅ All script data columns added successfully!")
        
        # Verify columns were added
        logger.info("🔍 Verifying column additions...")
        
        # Check autotag table
        cursor.execute("PRAGMA table_info(autotag);")
        autotag_columns_info = cursor.fetchall()
        autotag_column_names = [col[1] for col in autotag_columns_info]
        
        new_autotag_columns = [
            'environment_id', 'environment_name', 'environment_stage', 
            'library_url', 'head_tag_script', 'data_elements_count', 
            'rules_count', 'script_async', 'implementation_completed_at', 'script_extracted'
        ]
        
        for col in new_autotag_columns:
            if col in autotag_column_names:
                logger.info(f"   ✅ autotag.{col}")
            else:
                logger.warning(f"   ❌ autotag.{col} NOT FOUND")
        
        # Check autotag_configure table
        cursor.execute("PRAGMA table_info(autotag_configure);")
        configure_columns_info = cursor.fetchall()
        configure_column_names = [col[1] for col in configure_columns_info]
        
        new_configure_columns = [
            'environment_details', 'head_tag_scripts', 'data_elements_count',
            'rules_count', 'extensions_count', 'environments_created', 
            'script_data', 'completion_details'
        ]
        
        for col in new_configure_columns:
            if col in configure_column_names:
                logger.info(f"   ✅ autotag_configure.{col}")
            else:
                logger.warning(f"   ❌ autotag_configure.{col} NOT FOUND")
        
        logger.info("🚀 Migration completed successfully!")
        return True
        
    except sqlite3.Error as e:
        logger.error(f"❌ SQLite error during migration: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"❌ Error during migration: {str(e)}")
        return False
    finally:
        if connection:
            connection.close()

if __name__ == "__main__":
    success = add_script_columns()
    if success:
        logger.info("✅ Script columns migration completed successfully!")
    else:
        logger.error("❌ Script columns migration failed!")
        exit(1) 