"""
Migration script to drop detection_status from audit_interaction_filter_keys.
"""
import os
import sqlite3

import pymysql
from dotenv import load_dotenv

load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "acc_xdr")
USE_SQLITE = os.getenv("USE_SQLITE", "false").lower() == "true"

TABLE_NAME = "audit_interaction_filter_keys"
COLUMN_NAME = "detection_status"


def run_migration():
    conn = None
    cursor = None
    try:
        if USE_SQLITE:
            print("Running SQLite migration...")
            conn = sqlite3.connect("./projects.db")
            cursor = conn.cursor()
            cursor.execute(f"PRAGMA table_info({TABLE_NAME})")
            columns = [column[1] for column in cursor.fetchall()]
            if COLUMN_NAME in columns:
                print(f"Dropping '{COLUMN_NAME}' column from {TABLE_NAME}")
                cursor.execute(
                    f"ALTER TABLE {TABLE_NAME} DROP COLUMN {COLUMN_NAME}"
                )
                print("Column dropped successfully from SQLite database")
            else:
                print(f"Column '{COLUMN_NAME}' already absent in SQLite database")
        else:
            print("Running MySQL migration...")
            conn = pymysql.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASSWORD,
                database=DB_NAME,
                charset="utf8mb4",
            )
            cursor = conn.cursor()
            cursor.execute(
                f"SHOW COLUMNS FROM {TABLE_NAME} LIKE %s",
                (COLUMN_NAME,),
            )
            column_exists = cursor.fetchone()
            if column_exists:
                print(f"Dropping '{COLUMN_NAME}' column from {TABLE_NAME}")
                cursor.execute(
                    f"ALTER TABLE {TABLE_NAME} DROP COLUMN {COLUMN_NAME}"
                )
                print("Column dropped successfully from MySQL database")
            else:
                print(f"Column '{COLUMN_NAME}' already absent in MySQL database")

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
