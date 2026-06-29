"""
Migration: add taxonomy_category_* and execution_profile to audit_interaction_filter_keys.
Backfills existing rows from DEFAULT_FILTER_KEYS when taxonomy_category_key is null.
"""
import os
import sqlite3
import sys
from pathlib import Path

import pymysql
from dotenv import load_dotenv

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from services.audit_interaction_filter_defaults import default_filter_keys

load_dotenv()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "acc_xdr")
USE_SQLITE = os.getenv("USE_SQLITE", "false").lower() == "true"

TABLE_NAME = "audit_interaction_filter_keys"

COLUMNS = [
    ("taxonomy_category_key", "VARCHAR(64)", "VARCHAR(64) NULL"),
    ("taxonomy_category_label", "VARCHAR(128)", "VARCHAR(128) NULL"),
    ("taxonomy_category_sort_order", "INTEGER DEFAULT 0", "INT DEFAULT 0"),
    ("execution_profile", "VARCHAR(16)", "VARCHAR(16) NULL"),
]

TAXONOMY_BY_KEY = {item["key"]: item for item in default_filter_keys()}


def _existing_columns_sqlite(cursor) -> set[str]:
    cursor.execute(f"PRAGMA table_info({TABLE_NAME})")
    return {column[1] for column in cursor.fetchall()}


def _existing_columns_mysql(cursor) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM {TABLE_NAME}")
    return {column[0] for column in cursor.fetchall()}


def _add_missing_columns(cursor, existing: set[str], *, sqlite: bool) -> None:
    for name, sqlite_type, mysql_type in COLUMNS:
        if name in existing:
            print(f"Column '{name}' already exists — skipping")
            continue
        column_type = sqlite_type if sqlite else mysql_type
        print(f"Adding column '{name}' ({column_type})")
        cursor.execute(f"ALTER TABLE {TABLE_NAME} ADD COLUMN {name} {column_type}")


def _backfill_rows(cursor, *, sqlite: bool) -> int:
    updated = 0
    for key, defaults in TAXONOMY_BY_KEY.items():
        cursor.execute(
            f"SELECT taxonomy_category_key FROM {TABLE_NAME} WHERE key = ?"
            if sqlite
            else f"SELECT taxonomy_category_key FROM {TABLE_NAME} WHERE `key` = %s",
            (key,),
        )
        row = cursor.fetchone()
        if not row:
            continue
        if row[0] is not None:
            continue
        cursor.execute(
            f"""
            UPDATE {TABLE_NAME}
            SET taxonomy_category_key = ?,
                taxonomy_category_label = ?,
                taxonomy_category_sort_order = ?,
                execution_profile = ?,
                label = ?
            WHERE key = ?
            """
            if sqlite
            else f"""
            UPDATE {TABLE_NAME}
            SET taxonomy_category_key = %s,
                taxonomy_category_label = %s,
                taxonomy_category_sort_order = %s,
                execution_profile = %s,
                label = %s
            WHERE `key` = %s
            """,
            (
                defaults.get("taxonomy_category_key"),
                defaults.get("taxonomy_category_label"),
                int(defaults.get("taxonomy_category_sort_order") or 0),
                defaults.get("execution_profile"),
                defaults.get("label"),
                key,
            ),
        )
        updated += cursor.rowcount
    return updated


def run_migration() -> None:
    conn = None
    cursor = None
    try:
        if USE_SQLITE:
            print("Running SQLite migration...")
            conn = sqlite3.connect("./projects.db")
            cursor = conn.cursor()
            existing = _existing_columns_sqlite(cursor)
            _add_missing_columns(cursor, existing, sqlite=True)
            updated = _backfill_rows(cursor, sqlite=True)
            print(f"Backfilled {updated} rows")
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
            existing = _existing_columns_mysql(cursor)
            _add_missing_columns(cursor, existing, sqlite=False)
            updated = _backfill_rows(cursor, sqlite=False)
            print(f"Backfilled {updated} rows")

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
