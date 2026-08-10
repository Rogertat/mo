"""
Copy the acc_xdr database from dev (10.100.21.222) to test (10.100.21.234).

Skips tables that already exist on the target. Creates missing tables with the
full source schema (all columns) and copies row data into them only.

Usage:
    python migrations/migrate_dev_to_test_db.py --dry-run
    python migrations/migrate_dev_to_test_db.py --yes
    python migrations/migrate_dev_to_test_db.py --yes --tables projects,users
"""
from __future__ import annotations

from pathlib import Path
import sys

_BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from db.migration.db_targets import require_db_password, source_db, target_db  # noqa: E402

import argparse
from typing import Any

import pymysql
from pymysql.cursors import DictCursor

BATCH_SIZE = 500

SOURCE_DB = source_db()
TARGET_DB = target_db()


def _connect(config: dict[str, Any]) -> pymysql.connections.Connection:
    return pymysql.connect(
        host=config["host"],
        port=config["port"],
        user=config["user"],
        password=config["password"],
        database=config["database"],
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


def _table_list_key(database: str) -> str:
    return f"Tables_in_{database}"


def get_base_tables(
    conn: pymysql.connections.Connection,
    database: str,
) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
        rows = cur.fetchall()
    key = _table_list_key(database)
    return sorted(row[key] for row in rows)


def count_rows(conn: pymysql.connections.Connection, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS cnt FROM `{table}`")
        row = cur.fetchone()
    return int(row["cnt"]) if row else 0


def fetch_create_table(conn: pymysql.connections.Connection, table: str) -> str:
    with conn.cursor() as cur:
        cur.execute(f"SHOW CREATE TABLE `{table}`")
        row = cur.fetchone()
    if not row:
        raise RuntimeError(f"Could not read CREATE TABLE for `{table}`")
    return row["Create Table"]


def create_table_from_source(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    table: str,
) -> None:
    create_sql = fetch_create_table(source, table)
    with target.cursor() as cur:
        cur.execute(create_sql)


def table_exists(
    conn: pymysql.connections.Connection,
    database: str,
    table: str,
) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = %s AND table_name = %s
            LIMIT 1
            """,
            (database, table),
        )
        return cur.fetchone() is not None


def copy_table_data(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    table: str,
) -> int:
    total = 0
    offset = 0
    columns: list[str] | None = None

    while True:
        with source.cursor() as cur:
            cur.execute(
                f"SELECT * FROM `{table}` LIMIT %s OFFSET %s",
                (BATCH_SIZE, offset),
            )
            rows = cur.fetchall()
        if not rows:
            break

        if columns is None:
            columns = list(rows[0].keys())

        placeholders = ", ".join(["%s"] * len(columns))
        column_sql = ", ".join(f"`{col}`" for col in columns)
        insert_sql = (
            f"INSERT INTO `{table}` ({column_sql}) VALUES ({placeholders})"
        )

        values = [tuple(row[col] for col in columns) for row in rows]
        with target.cursor() as cur:
            cur.executemany(insert_sql, values)

        batch_count = len(rows)
        total += batch_count
        offset += batch_count

        if batch_count < BATCH_SIZE:
            break

    return total


def verify_connection(
    label: str,
    config: dict[str, Any],
) -> pymysql.connections.Connection:
    endpoint = (
        f"{config['user']}@{config['host']}:"
        f"{config['port']}/{config['database']}"
    )
    print(f"Connecting to {label}: {endpoint}")
    conn = _connect(config)
    with conn.cursor() as cur:
        cur.execute("SELECT 1 AS ok")
        cur.fetchone()
    print(f"  {label} connection OK")
    return conn


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Migrate missing tables from dev DB to test DB "
            "(skip tables that already exist)."
        )
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print tables and row counts; do not modify the target database.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip confirmation before writing to the target database.",
    )
    parser.add_argument(
        "--tables",
        help="Comma-separated tables to migrate (default: all base tables).",
    )
    return parser.parse_args()


def main() -> int:
    require_db_password(SOURCE_DB, label="SOURCE (dev)", env_var="DEV_DB_PASSWORD")
    require_db_password(TARGET_DB, label="TARGET (test)", env_var="TEST_DB_PASSWORD")

    args = parse_args()

    source = verify_connection("SOURCE (dev)", SOURCE_DB)
    target = verify_connection("TARGET (test)", TARGET_DB)

    try:
        all_tables = get_base_tables(source, SOURCE_DB["database"])
        if args.tables:
            requested = {
                name.strip()
                for name in args.tables.split(",")
                if name.strip()
            }
            missing = requested - set(all_tables)
            if missing:
                print(f"Unknown source tables: {', '.join(sorted(missing))}")
                return 1
            tables = [table for table in all_tables if table in requested]
        else:
            tables = all_tables

        target_database = TARGET_DB["database"]
        to_create: list[str] = []
        to_skip: list[str] = []
        for table in tables:
            if table_exists(target, target_database, table):
                to_skip.append(table)
            else:
                to_create.append(table)

        print(f"\nFound {len(tables)} table(s) on source.")
        print(f"  Already on target (will skip): {len(to_skip)}")
        print(f"  Missing on target (will create): {len(to_create)}")

        if args.dry_run:
            print("\nDry run — no changes will be made:\n")
            if to_skip:
                print("Skip (already exists):")
                for table in to_skip:
                    print(f"  {table}")
            if to_create:
                print("\nCreate + copy data:")
                total_rows = 0
                for table in to_create:
                    rows = count_rows(source, table)
                    total_rows += rows
                    print(f"  {table}: {rows:,} row(s)")
                print(f"\nTotal rows to copy: {total_rows:,}")
            else:
                print("\nNothing to migrate — all tables already exist.")
            return 0

        if not to_create:
            print("\nNothing to migrate — all tables already exist on target.")
            return 0

        if not args.yes:
            print(
                f"\nWARNING: This will CREATE {len(to_create)} missing table(s) "
                f"on {TARGET_DB['host']}/{TARGET_DB['database']} "
                f"and copy data from dev."
            )
            answer = input("Type 'yes' to continue: ").strip().lower()
            if answer != "yes":
                print("Aborted.")
                return 1

        with target.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=0")

        migrated_rows = 0
        for index, table in enumerate(to_create, start=1):
            print(f"[{index}/{len(to_create)}] {table}...", end=" ", flush=True)
            create_table_from_source(source, target, table)
            rows_copied = copy_table_data(source, target, table)
            migrated_rows += rows_copied
            target.commit()
            print(f"created, {rows_copied:,} row(s) copied")

        with target.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=1")
        target.commit()

        print(
            f"\nMigration completed successfully "
            f"({len(to_create)} table(s) created, "
            f"{migrated_rows:,} row(s) copied, "
            f"{len(to_skip)} skipped)."
        )
        return 0
    except Exception as exc:
        target.rollback()
        print(f"\nMigration failed: {exc}", file=sys.stderr)
        return 1
    finally:
        source.close()
        target.close()


if __name__ == "__main__":
    raise SystemExit(main())
