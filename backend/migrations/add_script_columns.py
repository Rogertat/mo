#!/usr/bin/env python3
"""
Migration script to add script and implementation statistics columns to autotag tables
"""

import logging
import sys

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def add_script_columns():
    """
    Add script-related columns to autotag and autotag_configure tables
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
        
        # Connect to database
        logger.info("Connecting to MySQL database:")
        logger.info("Host: %s:%s", db_config['host'], db_config['port'])
        logger.info("Database: %s", db_config['database'])
        
        connection = pymysql.connect(**db_config)
        cursor = connection.cursor()
        
        # Columns to add to autotag table
        autotag_columns = [
            ('library_build_js', 'TEXT', 'JavaScript library build content'),
            ('library_build_name', 'VARCHAR(255)', 'Library build name'),
            ('extensions_created', 'JSON', 'Created extensions details'),
            ('data_elements_created', 'JSON', 'Created data elements details'),
            ('rules_created', 'JSON', 'Created rules details')
        ]
        
        logger.info("Starting migration to add script columns...")
        
        # Add columns to autotag table
        for column_name, column_type, description in autotag_columns:
            try:
                alter_query = """
                ALTER TABLE autotag 
                ADD COLUMN %s %s 
                COMMENT '%s'
                """ % (column_name, column_type, description)
                cursor.execute(alter_query)
                connection.commit()
                logger.info("Added column to autotag: %s", column_name)
            except pymysql.err.OperationalError as e:
                if "Duplicate column name" in str(e):
                    logger.warning("Column already exists in autotag: %s", column_name)
                else:
                    raise e
        
        # Columns to add to autotag_configure table
        configure_columns = [
            ('implementation_scripts', 'JSON', 'Implementation scripts and configurations'),
            ('validation_results', 'JSON', 'Validation results and test outcomes'),
            ('deployment_status', 'VARCHAR(50)', 'Current deployment status'),
            ('last_validated_at', 'TIMESTAMP', 'Last validation timestamp'),
            ('script_version', 'VARCHAR(50)', 'Script version information')
        ]
        
        # Add columns to autotag_configure table
        for column_name, column_type, description in configure_columns:
            try:
                alter_query = """
                ALTER TABLE autotag_configure 
                ADD COLUMN %s %s 
                COMMENT '%s'
                """ % (column_name, column_type, description)
                cursor.execute(alter_query)
                connection.commit()
                logger.info("Added column to autotag_configure: %s", column_name)
            except pymysql.err.OperationalError as e:
                if "Duplicate column name" in str(e):
                    logger.warning("Column already exists in autotag_configure: %s", column_name)
                else:
                    raise e
        
        logger.info("Migration completed successfully!")
        return True
        
    except Exception as e:
        logger.error("Error during migration: %s", e)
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

def rollback_script_columns():
    """
    Remove script-related columns from autotag and autotag_configure tables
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
        
        logger.info("Starting rollback of script columns migration...")
        
        # Columns to remove from autotag table
        autotag_columns = [
            'library_build_js',
            'library_build_name', 
            'extensions_created',
            'data_elements_created',
            'rules_created'
        ]
        
        # Remove columns from autotag table
        for column_name in autotag_columns:
            try:
                alter_query = "ALTER TABLE autotag DROP COLUMN %s" % column_name
                cursor.execute(alter_query)
                connection.commit()
                logger.info("Removed column from autotag: %s", column_name)
            except pymysql.err.OperationalError as e:
                if "check that column/key exists" in str(e).lower():
                    logger.warning("Column doesn't exist in autotag: %s", column_name)
                else:
                    raise e
        
        # Columns to remove from autotag_configure table
        configure_columns = [
            'implementation_scripts',
            'validation_results',
            'deployment_status',
            'last_validated_at',
            'script_version'
        ]
        
        # Remove columns from autotag_configure table
        for column_name in configure_columns:
            try:
                alter_query = "ALTER TABLE autotag_configure DROP COLUMN %s" % column_name
                cursor.execute(alter_query)
                connection.commit()
                logger.info("Removed column from autotag_configure: %s", column_name)
            except pymysql.err.OperationalError as e:
                if "check that column/key exists" in str(e).lower():
                    logger.warning("Column doesn't exist in autotag_configure: %s", column_name)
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
        logger.info("Rolling back script columns migration...")
        success = rollback_script_columns()
    else:
        logger.info("Running script columns migration...")
        success = add_script_columns()
    
    if success:
        logger.info("Migration completed successfully!")
    else:
        logger.error("Migration failed!")
        sys.exit(1) 