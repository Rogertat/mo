#!/usr/bin/env python3
"""
Migration to add project_industry_id column to projects table
"""

import os
import sys
import sqlite3
import mysql.connector
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def run_migration():
    """Add project_industry_id column to projects table"""
    
    # Check if we should use SQLite
    use_sqlite = os.getenv('USE_SQLITE', 'false').lower() == 'true'
    
    if use_sqlite:
        print("🔧 Running SQLite migration: Adding project_industry_id column")
        db_path = "projects.db"
        
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # Check if column already exists
            cursor.execute("PRAGMA table_info(projects)")
            columns = [column[1] for column in cursor.fetchall()]
            
            if 'project_industry_id' not in columns:
                # Add the column
                cursor.execute("ALTER TABLE projects ADD COLUMN project_industry_id INTEGER")
                print("✅ Added project_industry_id column to projects table")
            else:
                print("✅ project_industry_id column already exists")
            
            conn.commit()
            conn.close()
            print("✅ SQLite migration completed successfully")
            
        except Exception as e:
            print(f"❌ SQLite migration failed: {e}")
            return False
            
    else:
        print("🔧 Running MySQL migration: Adding project_industry_id column")
        
        # MySQL configuration
        config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'user': os.getenv('DB_USER', 'root'),
            'password': os.getenv('DB_PASSWORD', ''),
            'database': os.getenv('DB_NAME', 'acc_xdr'),
            'port': int(os.getenv('DB_PORT', '3306'))
        }
        
        try:
            conn = mysql.connector.connect(**config)
            cursor = conn.cursor()
            
            # Check if column already exists
            cursor.execute("SHOW COLUMNS FROM projects LIKE 'project_industry_id'")
            if cursor.fetchone() is None:
                # Add the column
                cursor.execute("ALTER TABLE projects ADD COLUMN project_industry_id INT")
                print("✅ Added project_industry_id column to projects table")
            else:
                print("✅ project_industry_id column already exists")
            
            conn.commit()
            conn.close()
            print("✅ MySQL migration completed successfully")
            
        except Exception as e:
            print(f"❌ MySQL migration failed: {e}")
            return False
    
    return True

if __name__ == "__main__":
    success = run_migration()
    if success:
        print("🎉 Migration completed successfully!")
    else:
        print("💥 Migration failed!")
        sys.exit(1)
