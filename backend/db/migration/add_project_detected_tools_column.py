"""
Migration script to add 'project_detected_tools' column to the projects table.
"""
import os
import sqlite3

import mysql.connector
from dotenv import load_dotenv

load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "acc_xdr")
USE_SQLITE = os.getenv("USE_SQLITE", "false").lower() == "true"


def run_migration():
    conn = None
    cursor = None
    try:
        if USE_SQLITE:
            print("Running SQLite migration...")
            conn = sqlite3.connect("./projects.db")
            cursor = conn.cursor()

            cursor.execute("PRAGMA table_info(projects)")
            columns = [column[1] for column in cursor.fetchall()]

            if "project_detected_tools" not in columns:
                cursor.execute("ALTER TABLE projects ADD COLUMN project_detected_tools VARCHAR(255) DEFAULT NULL")
                print("Added project_detected_tools column to SQLite projects table")
            else:
                print("project_detected_tools column already exists in SQLite projects table")
        else:
            print("Running MySQL migration...")
            conn = mysql.connector.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASSWORD,
                database=DB_NAME,
            )
            cursor = conn.cursor()

            cursor.execute("SHOW COLUMNS FROM projects LIKE 'project_detected_tools'")
            column_exists = cursor.fetchone()

            if not column_exists:
                cursor.execute("ALTER TABLE projects ADD COLUMN project_detected_tools VARCHAR(255) NULL")
                print("Added project_detected_tools column to MySQL projects table")
            else:
                print("project_detected_tools column already exists in MySQL projects table")

        conn.commit()
        print("Migration completed successfully")
    except Exception as exc:
        print(f"Migration failed: {exc}")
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
