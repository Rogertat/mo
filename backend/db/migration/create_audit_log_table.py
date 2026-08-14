"""
Migration script to create the AuditLog table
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
    """Run the migration to create the AuditLog table"""
    try:
        if USE_SQLITE:
            # SQLite migration
            print("Running SQLite migration...")
            conn = sqlite3.connect("./projects.db")
            cursor = conn.cursor()
            
            # Check if table already exists
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='audit_logs'")
            table_exists = cursor.fetchone()
            
            if not table_exists:
                print("Creating 'audit_logs' table in SQLite database")
                cursor.execute("""
                    CREATE TABLE audit_logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_id INTEGER NOT NULL,
                        project_name VARCHAR(255),
                        tag_detected VARCHAR(1000),
                        issues_found VARCHAR(1000),
                        score REAL,
                        full_analysis TEXT,
                        created_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                        updated_date DATETIME,
                        FOREIGN KEY (project_id) REFERENCES projects (id)
                    )
                """)
                
                # Create index on project_id
                cursor.execute("CREATE INDEX idx_audit_logs_project_id ON audit_logs(project_id)")
                print("AuditLog table created successfully in SQLite database")
            else:
                print("AuditLog table already exists in SQLite database")
                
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
            
            # Check if table already exists
            cursor.execute("SHOW TABLES LIKE 'audit_logs'")
            table_exists = cursor.fetchone()
            
            if not table_exists:
                print("Creating 'audit_logs' table in MySQL database")
                cursor.execute("""
                    CREATE TABLE audit_logs (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        project_id INT NOT NULL,
                        project_name VARCHAR(255),
                        tag_detected VARCHAR(1000),
                        issues_found VARCHAR(1000),
                        score DECIMAL(5,2),
                        full_analysis JSON,
                        created_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                        updated_date DATETIME,
                        FOREIGN KEY (project_id) REFERENCES projects(id),
                        INDEX idx_audit_logs_project_id (project_id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """)
                print("AuditLog table created successfully in MySQL database")
            else:
                print("AuditLog table already exists in MySQL database")
        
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
