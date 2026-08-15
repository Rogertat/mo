"""
Migration script to add 'project_dev_url' and 'project_qa_url' columns to the projects table

This migration adds two new columns to support multiple environment URLs:
- project_dev_url: VARCHAR(255) for Development environment URL
- project_qa_url: VARCHAR(255) for QA environment URL

Note: project_domain_url already exists and will be used as the Production URL.
"""
import mysql.connector
import sqlite3
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Database connection parameters
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "acc_xdr")
USE_SQLITE = os.getenv("USE_SQLITE", "false").lower() == "true"

def run_migration():
    """Run the migration to add 'project_dev_url' and 'project_qa_url' columns to the projects table"""
    conn = None
    cursor = None
    
    try:
        if USE_SQLITE:
            # SQLite migration
            print("Running SQLite migration...")
            db_path = os.getenv("SQLITE_DB_PATH", "./projects.db")
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # Check if columns already exist
            cursor.execute("PRAGMA table_info(projects)")
            columns = [column[1] for column in cursor.fetchall()]
            
            # Add project_dev_url column if it doesn't exist
            if 'project_dev_url' not in columns:
                print("Adding 'project_dev_url' column to projects table")
                cursor.execute("ALTER TABLE projects ADD COLUMN project_dev_url VARCHAR(255) DEFAULT NULL")
                print("✓ Column 'project_dev_url' added successfully to SQLite database")
            else:
                print("✓ Column 'project_dev_url' already exists in SQLite database")
            
            # Add project_qa_url column if it doesn't exist
            if 'project_qa_url' not in columns:
                print("Adding 'project_qa_url' column to projects table")
                cursor.execute("ALTER TABLE projects ADD COLUMN project_qa_url VARCHAR(255) DEFAULT NULL")
                print("✓ Column 'project_qa_url' added successfully to SQLite database")
            else:
                print("✓ Column 'project_qa_url' already exists in SQLite database")
                
        else:
            # MySQL migration
            print("Running MySQL migration...")
            conn = mysql.connector.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASSWORD,
                database=DB_NAME
            )
            
            cursor = conn.cursor()
            
            # Check if project_dev_url column already exists
            cursor.execute("SHOW COLUMNS FROM projects LIKE 'project_dev_url'")
            column_exists = cursor.fetchone()
            
            if not column_exists:
                print("Adding 'project_dev_url' column to projects table")
                cursor.execute("ALTER TABLE projects ADD COLUMN project_dev_url VARCHAR(255) DEFAULT NULL")
                print("✓ Column 'project_dev_url' added successfully to MySQL database")
            else:
                print("✓ Column 'project_dev_url' already exists in MySQL database")
            
            # Check if project_qa_url column already exists
            cursor.execute("SHOW COLUMNS FROM projects LIKE 'project_qa_url'")
            column_exists = cursor.fetchone()
            
            if not column_exists:
                print("Adding 'project_qa_url' column to projects table")
                cursor.execute("ALTER TABLE projects ADD COLUMN project_qa_url VARCHAR(255) DEFAULT NULL")
                print("✓ Column 'project_qa_url' added successfully to MySQL database")
            else:
                print("✓ Column 'project_qa_url' already exists in MySQL database")
        
        # Commit the changes
        conn.commit()
        print("\n" + "="*50)
        print("Migration completed successfully!")
        print("="*50)
        print("\nAdded columns:")
        print("  - project_dev_url (VARCHAR(255), nullable)")
        print("  - project_qa_url (VARCHAR(255), nullable)")
        print("\nNote: project_domain_url is now used as Production URL")
        print("="*50)
        
    except Exception as e:
        print(f"\n❌ Migration failed: {str(e)}")
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

if __name__ == "__main__":
    run_migration()

