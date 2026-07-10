"""
Migration script to add 'Tag Management Type' column to the projects table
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
    """Run the migration to add 'Tag Management Type' column to the projects table"""
    try:
        if USE_SQLITE:
            # SQLite migration
            print("Running SQLite migration...")
            conn = sqlite3.connect("./projects.db")
            cursor = conn.cursor()
            
            # Check if column already exists
            cursor.execute("PRAGMA table_info(projects)")
            columns = [column[1] for column in cursor.fetchall()]
            
            if 'tag_management_type' not in columns:
                print("Adding 'tag_management_type' column to projects table")
                cursor.execute("ALTER TABLE projects ADD COLUMN tag_management_type VARCHAR(100) DEFAULT 'Manual'")
                print("Column added successfully to SQLite database")
            else:
                print("Column 'tag_management_type' already exists in SQLite database")
                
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
            
            # Check if column already exists
            cursor.execute("SHOW COLUMNS FROM projects LIKE 'tag_management_type'")
            column_exists = cursor.fetchone()
            
            if not column_exists:
                print("Adding 'tag_management_type' column to projects table")
                cursor.execute("ALTER TABLE projects ADD COLUMN tag_management_type VARCHAR(100) DEFAULT 'Manual'")
                print("Column added successfully to MySQL database")
            else:
                print("Column 'tag_management_type' already exists in MySQL database")
        
        # Commit the changes
        conn.commit()
        print("Migration completed successfully")
        
    except Exception as e:
        print(f"Migration failed: {str(e)}")
        if conn:
            conn.rollback()
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

if __name__ == "__main__":
    run_migration()
