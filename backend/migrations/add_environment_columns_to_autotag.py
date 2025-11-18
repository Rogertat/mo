#!/usr/bin/env python3
"""
Migration script to add environment-related columns to autotag table

This migration adds the following columns to the autotag table:
- environment_id (VARCHAR(255), nullable)
- environment_name (VARCHAR(255), nullable)
- environment_stage (VARCHAR(50), nullable)
- library_url (TEXT, nullable)
- head_tag_script (TEXT, nullable)
- data_elements_count (INTEGER, default 0)
- rules_count (INTEGER, default 0)
- script_async (BOOLEAN, default TRUE)
- implementation_completed_at (TIMESTAMP, nullable)
- script_extracted (BOOLEAN, default FALSE)
"""

import logging
import sys

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def add_environment_columns():
    """
    Add environment and script-related columns to autotag table
    """
    try:
        # Import database modules
        import pymysql
        import os
        from dotenv import load_dotenv
        
        # Load environment variables
        load_dotenv()
        
        # Get database connection details
        db_config = {
            'host': os.getenv('MYSQL_HOST', '10.100.21.222'),
            'port': int(os.getenv('MYSQL_PORT', 3306)),
            'user': os.getenv('MYSQL_USER', 'karthickvel'),
            'password': os.getenv('MYSQL_PASSWORD', 'Kar#do@2506'),
            'database': os.getenv('MYSQL_DATABASE', 'acc_xdr'),
            'charset': 'utf8mb4'
        }
        
        # Connect to database
        logger.info("Connecting to MySQL database:")
        logger.info("Host: %s:%s", db_config['host'], db_config['port'])
        logger.info("Database: %s", db_config['database'])
        
        connection = pymysql.connect(**db_config)
        cursor = connection.cursor()
        
        # Columns to add to autotag table
        autotag_columns = [
            ('environment_id', 'VARCHAR(255)', 'NULL', 'Adobe Launch environment ID'),
            ('environment_name', 'VARCHAR(255)', 'NULL', 'Adobe Launch environment name'),
            ('environment_stage', 'VARCHAR(50)', 'NULL', 'Adobe Launch environment stage (development/staging/production)'),
            ('library_url', 'TEXT', 'NULL', 'Library build URL'),
            ('head_tag_script', 'TEXT', 'NULL', 'Head tag script content'),
            ('data_elements_count', 'INTEGER', 'DEFAULT 0', 'Number of data elements created'),
            ('rules_count', 'INTEGER', 'DEFAULT 0', 'Number of rules created'),
            ('script_async', 'BOOLEAN', 'DEFAULT TRUE', 'Whether script should load asynchronously'),
            ('implementation_completed_at', 'TIMESTAMP', 'NULL', 'Timestamp when implementation was completed'),
            ('script_extracted', 'BOOLEAN', 'DEFAULT FALSE', 'Whether script has been extracted')
        ]
        
        logger.info("Starting migration to add environment columns to autotag table...")
        
        # Add columns to autotag table
        for column_name, column_type, default_value, description in autotag_columns:
            try:
                # Check if column already exists
                check_query = """
                SELECT COUNT(*) as count
                FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = %s
                AND TABLE_NAME = 'autotag'
                AND COLUMN_NAME = %s
                """
                cursor.execute(check_query, (db_config['database'], column_name))
                result = cursor.fetchone()
                
                if result and result[0] > 0:
                    logger.warning("Column already exists in autotag: %s", column_name)
                    continue
                
                alter_query = f"""
                ALTER TABLE autotag 
                ADD COLUMN {column_name} {column_type} {default_value}
                COMMENT '{description}'
                """
                cursor.execute(alter_query)
                connection.commit()
                logger.info("✅ Added column to autotag: %s", column_name)
            except pymysql.err.OperationalError as e:
                if "Duplicate column name" in str(e) or "already exists" in str(e).lower():
                    logger.warning("Column already exists in autotag: %s", column_name)
                else:
                    logger.error("Error adding column %s: %s", column_name, e)
                    raise e
            except Exception as e:
                logger.error("Unexpected error adding column %s: %s", column_name, e)
                raise e
        
        logger.info("✅ Migration completed successfully!")
        return True
        
    except Exception as e:
        logger.error("❌ Error during migration: %s", e)
        if 'connection' in locals():
            connection.rollback()
        return False
    finally:
        # Close database connection
        if 'cursor' in locals():
            cursor.close()
        if 'connection' in locals():
            connection.close()
        logger.info("Database connection closed")

def rollback_environment_columns():
    """
    Remove environment-related columns from autotag table
    """
    try:
        # Import database modules
        import pymysql
        import os
        from dotenv import load_dotenv
        
        # Load environment variables
        load_dotenv()
        
        # Get database connection details
        db_config = {
            'host': os.getenv('MYSQL_HOST', 'localhost'),
            'port': int(os.getenv('MYSQL_PORT', 3306)),
            'user': os.getenv('MYSQL_USER', 'root'),
            'password': os.getenv('MYSQL_PASSWORD', ''),
            'database': os.getenv('MYSQL_DATABASE', 'xdr_dev'),
            'charset': 'utf8mb4'
        }
        
        connection = pymysql.connect(**db_config)
        cursor = connection.cursor()
        
        logger.info("Starting rollback of environment columns migration...")
        
        # Columns to remove from autotag table
        autotag_columns = [
            'environment_id',
            'environment_name',
            'environment_stage',
            'library_url',
            'head_tag_script',
            'data_elements_count',
            'rules_count',
            'script_async',
            'implementation_completed_at',
            'script_extracted'
        ]
        
        # Remove columns from autotag table
        for column_name in autotag_columns:
            try:
                alter_query = f"ALTER TABLE autotag DROP COLUMN {column_name}"
                cursor.execute(alter_query)
                connection.commit()
                logger.info("Removed column from autotag: %s", column_name)
            except pymysql.err.OperationalError as e:
                if "check that column/key exists" in str(e).lower() or "doesn't exist" in str(e).lower():
                    logger.warning("Column doesn't exist in autotag: %s", column_name)
                else:
                    raise e
        
        logger.info("Rollback completed successfully!")
        return True
        
    except Exception as e:
        logger.error("Error during rollback: %s", e)
        if 'connection' in locals():
            connection.rollback()
        return False
    finally:
        # Close database connection
        if 'cursor' in locals():
            cursor.close()
        if 'connection' in locals():
            connection.close()
        logger.info("Database connection closed")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "rollback":
        logger.info("Rolling back environment columns migration...")
        success = rollback_environment_columns()
    else:
        logger.info("Running environment columns migration...")
        success = add_environment_columns()
    
    if success:
        logger.info("✅ Migration completed successfully!")
        sys.exit(0)
    else:
        logger.error("❌ Migration failed!")
        sys.exit(1)

