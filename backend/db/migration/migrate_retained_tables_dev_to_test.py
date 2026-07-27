#!/usr/bin/env python3
"""
Migrate retained reference / operational tables from DEV -> TEST.

Source of truth for "keep" tables:
  scripts/reset_db_keep_required_seed.py :: KEEP_WITH_DATA_TABLES

Plus operational config used daily:
  white_label_configs, app_integration_connections

Transactional / ephemeral tables are intentionally excluded
(projects, audits, logs, autotag*, map_*, events, etc.).

Strategy:
  - FK checks off during truncate + copy (preserves PK/FK IDs)
  - TRUNCATE target then INSERT from source (no duplicates)
  - Verify row counts match after commit

Usage (from backend/):
  python db/migration/migrate_retained_tables_dev_to_test.py --dry-run
  python db/migration/migrate_retained_tables_dev_to_test.py --yes
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

import pymysql
from pymysql.cursors import DictCursor

BATCH_SIZE = 500

# Dev — source (backend/.env active block)
SOURCE_DB: dict[str, Any] = {
    "host": "10.100.21.222",
    "port": 3306,
    "user": "karthickvel",
    "password": "Kar#do@2506",
    "database": "acc_xdr",
}

# Test — target (backend/.env commented block)
TARGET_DB: dict[str, Any] = {
    "host": "10.100.21.234",
    "port": 3306,
    "user": "jothi",
    "password": "Xera$531",
    "database": "acc_xdr",
}

# Order respects logical dependencies (FK checks disabled during copy).
RETAINED_TABLES: tuple[str, ...] = (
    # Auth / org
    "users",
    "industries",
    # KPI taxonomy masters
    "goals",
    "kpi_categories",
    "kpis",
    "types",
    "metrics",
    "dimensions",
    "evars",
    "properties",
    # Audit / heal / blueprint config
    "audit_interaction_filter_keys",
    "audit_interaction_filter_mappings",
    "heal_interaction_mappings",
    "tracking_blueprint_registry",
    # Operational branding / integrations
    "white_label_configs",
    "app_integration_connections",
)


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


def verify_connection(label: str, config: dict[str, Any]) -> pymysql.connections.Connection:
    endpoint = f"{config['user']}@{config['host']}:{config['port']}/{config['database']}"
    print(f"Connecting to {label}: {endpoint}")
    conn = _connect(config)
    with conn.cursor() as cur:
        cur.execute("SELECT 1 AS ok")
        cur.fetchone()
    print(f"  {label} connection OK")
    return conn


def table_exists(conn: pymysql.connections.Connection, database: str, table: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
            LIMIT 1
            """,
            (database, table),
        )
        return cur.fetchone() is not None


def count_rows(conn: pymysql.connections.Connection, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS cnt FROM `{table}`")
        row = cur.fetchone()
    return int(row["cnt"]) if row else 0


def column_names(
    conn: pymysql.connections.Connection,
    database: str,
    table: str,
) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT COLUMN_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
            ORDER BY ORDINAL_POSITION
            """,
            (database, table),
        )
        return [row["COLUMN_NAME"] for row in cur.fetchall()]


def common_columns(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    *,
    source_db: str,
    target_db: str,
    table: str,
) -> list[str]:
    source_cols = column_names(source, source_db, table)
    target_cols = set(column_names(target, target_db, table))
    return [name for name in source_cols if name in target_cols]


def copy_table(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    table: str,
    columns: list[str],
    *,
    dry_run: bool,
) -> int:
    source_count = count_rows(source, table)
    if dry_run:
        target_count = count_rows(target, table)
        print(
            f"  [dry-run] `{table}`: source={source_count:,} "
            f"target={target_count:,} -> would TRUNCATE + copy"
        )
        return source_count

    with target.cursor() as cur:
        cur.execute(f"TRUNCATE TABLE `{table}`")

    if source_count == 0:
        return 0

    total = 0
    offset = 0
    column_sql = ", ".join(f"`{col}`" for col in columns)
    placeholders = ", ".join(["%s"] * len(columns))
    insert_sql = f"INSERT INTO `{table}` ({column_sql}) VALUES ({placeholders})"

    while True:
        with source.cursor() as cur:
            cur.execute(
                f"SELECT {column_sql} FROM `{table}` LIMIT %s OFFSET %s",
                (BATCH_SIZE, offset),
            )
            rows = cur.fetchall()
        if not rows:
            break

        values = [tuple(row[col] for col in columns) for row in rows]
        with target.cursor() as cur:
            cur.executemany(insert_sql, values)

        batch_count = len(rows)
        total += batch_count
        offset += batch_count
        if batch_count < BATCH_SIZE:
            break

    return total


def verify_counts(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    tables: list[str],
) -> list[str]:
    mismatches: list[str] = []
    print("\n=== Verification (row counts) ===")
    for table in tables:
        src = count_rows(source, table)
        tgt = count_rows(target, table)
        status = "OK" if src == tgt else "MISMATCH"
        print(f"  [{status}] `{table}`: source={src:,} target={tgt:,}")
        if src != tgt:
            mismatches.append(table)
    return mismatches


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migrate retained reference/operational tables DEV -> TEST",
    )
    parser.add_argument("--dry-run", action="store_true", help="Plan only")
    parser.add_argument("--yes", "-y", action="store_true", help="Apply migration")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.dry_run and not args.yes:
        print("Pass --dry-run or --yes", file=sys.stderr)
        return 1

    try:
        source = verify_connection("SOURCE (dev)", SOURCE_DB)
        target = verify_connection("TARGET (test)", TARGET_DB)
    except pymysql.MySQLError as exc:
        print(f"Connection error: {exc}", file=sys.stderr)
        return 1

    source_db = SOURCE_DB["database"]
    target_db = TARGET_DB["database"]

    try:
        tables: list[str] = []
        for table in RETAINED_TABLES:
            if not table_exists(source, source_db, table):
                print(f"ERROR: missing on source: `{table}`", file=sys.stderr)
                return 1
            if not table_exists(target, target_db, table):
                print(f"ERROR: missing on target: `{table}`", file=sys.stderr)
                return 1
            tables.append(table)

        print(f"\nRetained tables to migrate ({len(tables)}):")
        for table in tables:
            print(f"  - {table}")

        if not args.dry_run:
            with target.cursor() as cur:
                cur.execute("SET FOREIGN_KEY_CHECKS=0")

        copied = 0
        print("\n=== Data migration ===")
        for index, table in enumerate(tables, start=1):
            columns = common_columns(
                source,
                target,
                source_db=source_db,
                target_db=target_db,
                table=table,
            )
            if not columns:
                print(f"ERROR: no common columns for `{table}`", file=sys.stderr)
                return 1

            print(f"[{index}/{len(tables)}] `{table}`...", end=" ", flush=True)
            rows = copy_table(source, target, table, columns, dry_run=args.dry_run)
            copied += rows
            if args.dry_run:
                print("planned")
            else:
                target.commit()
                print(f"copied {rows:,} row(s)")

        if not args.dry_run:
            with target.cursor() as cur:
                cur.execute("SET FOREIGN_KEY_CHECKS=1")
            target.commit()

            mismatches = verify_counts(source, target, tables)
            if mismatches:
                print(
                    f"\nFAILED verification for: {', '.join(mismatches)}",
                    file=sys.stderr,
                )
                return 1
            print(f"\nMigration completed successfully ({copied:,} row(s) copied).")
        else:
            print("\nDry run complete — no changes were made.")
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
