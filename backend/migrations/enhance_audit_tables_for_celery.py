#!/usr/bin/env python3
"""
Migration script to enhance audit tables for Celery integration
Adds new fields to support async task tracking and detailed audit logging
"""

import mysql.connector
import os
import sqlite3
import json
from dotenv import load_dotenv

load_dotenv()

USE_SQLITE = os.getenv('USE_SQLITE', 'false').lower() == 'true'
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "acc_xdr")
SQLITE_DB_PATH = "./projects.db"

def run_migration():
    conn = None
    cursor = None
    try:
        if USE_SQLITE:
            print("Running SQLite migration for enhanced audit tables...")
            conn = sqlite3.connect(SQLITE_DB_PATH)
            cursor = conn.cursor()
            
            # Check if audits table exists
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='audits'")
            audits_exists = cursor.fetchone()
            
            if audits_exists:
                # Add new columns to audits table
                new_audit_columns = [
                    "celery_task_id VARCHAR(255)",
                    "audit_type VARCHAR(50) DEFAULT 'single_url'",
                    "crawl_depth INTEGER DEFAULT 0",
                    "pages_crawled INTEGER DEFAULT 0",
                    "urls_to_audit TEXT",
                    "proxy_enabled BOOLEAN DEFAULT 1",
                    "max_concurrent INTEGER DEFAULT 3"
                ]
                
                for column in new_audit_columns:
                    column_name = column.split()[0]
                    try:
                        cursor.execute(f"ALTER TABLE audits ADD COLUMN {column}")
                        print(f"Added column {column_name} to audits table")
                    except sqlite3.OperationalError as e:
                        if "duplicate column name" in str(e):
                            print(f"Column {column_name} already exists in audits table")
                        else:
                            print(f"Error adding column {column_name}: {e}")
            
            # Check if audit_logs table exists
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='audit_logs'")
            audit_logs_exists = cursor.fetchone()
            
            if audit_logs_exists:
                # Add new columns to audit_logs table
                new_audit_log_columns = [
                    "audit_id INTEGER",
                    "url_analyzed VARCHAR(500)",
                    "page_title VARCHAR(255)",
                    "analysis_duration REAL",
                    "proxy_used VARCHAR(255)",
                    "errors_encountered TEXT"
                ]
                
                for column in new_audit_log_columns:
                    column_name = column.split()[0]
                    try:
                        cursor.execute(f"ALTER TABLE audit_logs ADD COLUMN {column}")
                        print(f"Added column {column_name} to audit_logs table")
                    except sqlite3.OperationalError as e:
                        if "duplicate column name" in str(e):
                            print(f"Column {column_name} already exists in audit_logs table")
                        else:
                            print(f"Error adding column {column_name}: {e}")
                
                # Add foreign key constraint for audit_id
                try:
                    cursor.execute("""
                        CREATE INDEX IF NOT EXISTS idx_audit_logs_audit_id 
                        ON audit_logs(audit_id)
                    """)
                    print("Created index on audit_logs.audit_id")
                except sqlite3.OperationalError as e:
                    print(f"Error creating index: {e}")
                    
        else:
            print("Running MySQL migration for enhanced audit tables...")
            conn = mysql.connector.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASSWORD,
                database=DB_NAME
            )
            
            cursor = conn.cursor()
            
            # Check if audits table exists
            cursor.execute("SHOW TABLES LIKE 'audits'")
            audits_exists = cursor.fetchone()
            
            if audits_exists:
                # Add new columns to audits table
                new_audit_columns = [
                    "ADD COLUMN celery_task_id VARCHAR(255) NULL",
                    "ADD COLUMN audit_type VARCHAR(50) DEFAULT 'single_url'",
                    "ADD COLUMN crawl_depth INT DEFAULT 0",
                    "ADD COLUMN pages_crawled INT DEFAULT 0",
                    "ADD COLUMN urls_to_audit TEXT NULL",
                    "ADD COLUMN proxy_enabled BOOLEAN DEFAULT TRUE",
                    "ADD COLUMN max_concurrent INT DEFAULT 3"
                ]
                
                for column in new_audit_columns:
                    column_name = column.split()[2]  # Extract column name
                    try:
                        cursor.execute(f"ALTER TABLE audits {column}")
                        print(f"Added column {column_name} to audits table")
                    except mysql.connector.Error as e:
                        if "Duplicate column name" in str(e):
                            print(f"Column {column_name} already exists in audits table")
                        else:
                            print(f"Error adding column {column_name}: {e}")
                
                # Add index for celery_task_id
                try:
                    cursor.execute("CREATE INDEX idx_audits_celery_task_id ON audits(celery_task_id)")
                    print("Created index on audits.celery_task_id")
                except mysql.connector.Error as e:
                    if "Duplicate key name" in str(e):
                        print("Index on audits.celery_task_id already exists")
                    else:
                        print(f"Error creating index: {e}")
            
            # Check if audit_logs table exists
            cursor.execute("SHOW TABLES LIKE 'audit_logs'")
            audit_logs_exists = cursor.fetchone()
            
            if audit_logs_exists:
                # Add new columns to audit_logs table
                new_audit_log_columns = [
                    "ADD COLUMN audit_id INT NULL",
                    "ADD COLUMN url_analyzed VARCHAR(500) NULL",
                    "ADD COLUMN page_title VARCHAR(255) NULL",
                    "ADD COLUMN analysis_duration FLOAT NULL",
                    "ADD COLUMN proxy_used VARCHAR(255) NULL",
                    "ADD COLUMN errors_encountered TEXT NULL"
                ]
                
                for column in new_audit_log_columns:
                    column_name = column.split()[2]  # Extract column name
                    try:
                        cursor.execute(f"ALTER TABLE audit_logs {column}")
                        print(f"Added column {column_name} to audit_logs table")
                    except mysql.connector.Error as e:
                        if "Duplicate column name" in str(e):
                            print(f"Column {column_name} already exists in audit_logs table")
                        else:
                            print(f"Error adding column {column_name}: {e}")
                
                # Add foreign key constraint and index for audit_id
                try:
                    cursor.execute("""
                        ALTER TABLE audit_logs 
                        ADD CONSTRAINT fk_audit_logs_audit_id 
                        FOREIGN KEY (audit_id) REFERENCES audits(id) ON DELETE CASCADE
                    """)
                    print("Added foreign key constraint for audit_logs.audit_id")
                except mysql.connector.Error as e:
                    if "Duplicate key name" in str(e):
                        print("Foreign key constraint already exists")
                    else:
                        print(f"Error adding foreign key constraint: {e}")
                
                try:
                    cursor.execute("CREATE INDEX idx_audit_logs_audit_id ON audit_logs(audit_id)")
                    print("Created index on audit_logs.audit_id")
                except mysql.connector.Error as e:
                    if "Duplicate key name" in str(e):
                        print("Index on audit_logs.audit_id already exists")
                    else:
                        print(f"Error creating index: {e}")
        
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
