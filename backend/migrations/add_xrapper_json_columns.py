"""
Add xdr_excel_json and datalayer_json columns to projects table
Migration for xrapper functionality - MySQL/MariaDB version
"""

import mysql.connector
import os
import sys
from pathlib import Path

def get_db_config():
    """Get database configuration"""
    # You may need to adjust these settings based on your database configuration
    return {
        'host': 'localhost',
        'database': 'acc_xdr',  # Based on your phpMyAdmin URL
        'user': 'root',  # Adjust as needed
        'password': '',  # Adjust as needed
        'port': 3306
    }

def run_migration():
    """Add new JSON columns to projects table for xrapper functionality"""
    
    try:
        # Connect to MySQL database
        db_config = get_db_config()
        print(f"Connecting to MySQL database: {db_config['database']}")
        
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()
        
        print("Adding xdr_excel_json and datalayer_json columns to projects table...")
        
        # Check if columns already exist
        cursor.execute("""
            SELECT COLUMN_NAME 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'projects'
        """, (db_config['database'],))
        
        existing_columns = [row[0] for row in cursor.fetchall()]
        print(f"Existing columns: {existing_columns}")
        
        # Add xdr_excel_json column if it doesn't exist
        if 'xdr_excel_json' not in existing_columns:
            cursor.execute("ALTER TABLE projects ADD COLUMN xdr_excel_json JSON NULL")
            print("✓ Added xdr_excel_json column (JSON type)")
        else:
            print("- xdr_excel_json column already exists")
        
        # Add datalayer_json column if it doesn't exist
        if 'datalayer_json' not in existing_columns:
            cursor.execute("ALTER TABLE projects ADD COLUMN datalayer_json JSON NULL")
            print("✓ Added datalayer_json column (JSON type)")
        else:
            print("- datalayer_json column already exists")
        
        conn.commit()
        cursor.close()
        conn.close()
        
        print("Migration completed successfully!")
        return True
        
    except mysql.connector.Error as e:
        print(f"MySQL Error: {e}")
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return False
    except Exception as e:
        print(f"Error running migration: {str(e)}")
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return False

if __name__ == "__main__":
    success = run_migration()
    sys.exit(0 if success else 1) 