"""
Full dev -> test MySQL migration: schema sync + all row data.

Phase 1 — schema (additive):
  - CREATE missing tables on test (DDL from dev)
  - ALTER TABLE ADD COLUMN for columns present on dev but missing on test

Phase 2 — data:
  - TRUNCATE each selected base table on test (default: all dev tables)
  - Copy every row from dev in batches

Edit SOURCE_DB / TARGET_DB below, or set DEV_DB_* / TEST_DB_* env vars.

Usage (from backend/):

    python migrations/migrate_dev_to_test_full.py --dry-run
    python migrations/migrate_dev_to_test_full.py --yes
    python migrations/migrate_dev_to_test_full.py --yes --tables projects,users
    python migrations/migrate_dev_to_test_full.py --yes --schema-only
    python migrations/migrate_dev_to_test_full.py --yes --data-only
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field
from typing import Any

import pymysql
from pymysql.cursors import DictCursor

BATCH_SIZE = 500

# Dev DB — source
SOURCE_DB: dict[str, Any] = {
    "host": os.getenv("DEV_DB_HOST", "10.100.21.222"),
    "port": int(os.getenv("DEV_DB_PORT", "3306")),
    "user": os.getenv("DEV_DB_USER", "karthickvel"),
    "password": os.getenv("DEV_DB_PASSWORD", "Kar#do@2506"),
    "database": os.getenv("DEV_DB_NAME", "acc_xdr"),
}

# Test DB — target
TARGET_DB: dict[str, Any] = {
    "host": os.getenv("TEST_DB_HOST", "10.100.21.234"),
    "port": int(os.getenv("TEST_DB_PORT", "3306")),
    "user": os.getenv("TEST_DB_USER", "jothi"),
    "password": os.getenv("TEST_DB_PASSWORD", "Xera$531"),
    "database": os.getenv("TEST_DB_NAME", "acc_xdr"),
}


@dataclass
class SchemaDiff:
    missing_tables: list[str] = field(default_factory=list)
    missing_columns: dict[str, list[str]] = field(default_factory=dict)
    target_only_tables: list[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(self.missing_tables or self.missing_columns)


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


def list_base_tables(
    conn: pymysql.connections.Connection,
    database: str,
) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
        rows = cur.fetchall()
    key = _table_list_key(database)
    return sorted(row[key] for row in rows)


def get_table_columns(
    conn: pymysql.connections.Connection,
    database: str,
    table: str,
) -> dict[str, dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT COLUMN_NAME, ORDINAL_POSITION, COLUMN_TYPE, IS_NULLABLE,
                   COLUMN_DEFAULT, EXTRA
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
            ORDER BY ORDINAL_POSITION
            """,
            (database, table),
        )
        return {row["COLUMN_NAME"]: row for row in cur.fetchall()}


def fetch_create_table(conn: pymysql.connections.Connection, table: str) -> str:
    with conn.cursor() as cur:
        cur.execute(f"SHOW CREATE TABLE `{table}`")
        row = cur.fetchone()
    if not row:
        raise RuntimeError(f"Could not read CREATE TABLE for `{table}`")
    return row["Create Table"]


def _format_column_default(default: Any, column_type: str) -> str | None:
    if default is None:
        return None
    if isinstance(default, bytes):
        default = default.decode()
    default_str = str(default)
    upper = default_str.upper()
    if upper in {"CURRENT_TIMESTAMP", "CURRENT_TIMESTAMP()"}:
        return "CURRENT_TIMESTAMP"
    if upper == "NULL":
        return None
    lowered_type = (column_type or "").lower()
    numeric_tokens = ("int", "decimal", "float", "double", "bit")
    if any(token in lowered_type for token in numeric_tokens):
        return default_str
    escaped = default_str.replace("'", "''")
    return f"'{escaped}'"


def build_add_column_sql(table: str, col: dict[str, Any]) -> str:
    name = col["COLUMN_NAME"]
    column_type = col["COLUMN_TYPE"]
    parts = [f"ALTER TABLE `{table}` ADD COLUMN `{name}` {column_type}"]
    nullable = col["IS_NULLABLE"] == "YES"
    default_sql = _format_column_default(
        col.get("COLUMN_DEFAULT"),
        column_type,
    )
    extra = (col.get("EXTRA") or "").strip()

    if not nullable:
        parts.append("NOT NULL")
    if default_sql is not None:
        parts.append(f"DEFAULT {default_sql}")
    elif nullable:
        parts.append("NULL")

    if extra and "auto_increment" not in extra.lower():
        parts.append(extra)

    return " ".join(parts)


def compare_schemas(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    *,
    source_db: str,
    target_db: str,
    tables: list[str],
) -> SchemaDiff:
    source_tables = set(list_base_tables(source, source_db))
    target_tables = set(list_base_tables(target, target_db))

    diff = SchemaDiff()
    diff.target_only_tables = sorted(target_tables - source_tables)

    for table in tables:
        if table not in source_tables:
            raise RuntimeError(f"Source table not found: `{table}`")
        if table not in target_tables:
            diff.missing_tables.append(table)
            continue

        source_cols = get_table_columns(source, source_db, table)
        target_cols = get_table_columns(target, target_db, table)
        missing = [name for name in source_cols if name not in target_cols]
        if missing:
            diff.missing_columns[table] = missing

    diff.missing_tables.sort()
    return diff


def apply_schema_diff(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    diff: SchemaDiff,
    *,
    source_db: str,
    dry_run: bool,
) -> dict[str, int]:
    counts = {"tables_created": 0, "columns_added": 0}
    if not diff.has_changes:
        print("Schema is in sync — no DDL changes needed.")
        return counts

    with target.cursor() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS=0")

        for table in diff.missing_tables:
            ddl = fetch_create_table(source, table)
            if dry_run:
                print(f"  [dry-run] Would CREATE TABLE `{table}`")
            else:
                cur.execute(ddl)
                print(f"  Created table `{table}`")
            counts["tables_created"] += 1

        for table, column_names in sorted(diff.missing_columns.items()):
            source_cols = get_table_columns(source, source_db, table)
            for column_name in column_names:
                sql = build_add_column_sql(table, source_cols[column_name])
                if dry_run:
                    print(f"  [dry-run] Would run: {sql}")
                else:
                    cur.execute(sql)
                    print(f"  Added column `{table}`.`{column_name}`")
                counts["columns_added"] += 1

        cur.execute("SET FOREIGN_KEY_CHECKS=1")

    if not dry_run:
        target.commit()

    return counts


def count_rows(conn: pymysql.connections.Connection, table: str) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS cnt FROM `{table}`")
        row = cur.fetchone()
    return int(row["cnt"]) if row else 0


def common_columns(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    *,
    source_db: str,
    target_db: str,
    table: str,
) -> list[str]:
    source_cols = get_table_columns(source, source_db, table)
    target_cols = get_table_columns(target, target_db, table)
    return [
        name
        for name in source_cols
        if name in target_cols
    ]


def truncate_table(
    target: pymysql.connections.Connection,
    table: str,
    *,
    dry_run: bool,
) -> None:
    if dry_run:
        print(f"  [dry-run] Would TRUNCATE `{table}`")
        return
    with target.cursor() as cur:
        cur.execute(f"TRUNCATE TABLE `{table}`")


def copy_table_data(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    table: str,
    columns: list[str],
    *,
    dry_run: bool,
) -> int:
    if not columns:
        raise RuntimeError(f"No common columns to copy for `{table}`")

    source_count = count_rows(source, table)
    if dry_run:
        print(f"  [dry-run] Would copy {source_count:,} row(s) into `{table}`")
        return source_count

    total = 0
    offset = 0
    column_sql = ", ".join(f"`{col}`" for col in columns)
    placeholders = ", ".join(["%s"] * len(columns))
    insert_sql = (
        f"INSERT INTO `{table}` ({column_sql}) VALUES ({placeholders})"
    )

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


def resolve_tables(
    all_tables: list[str],
    tables_arg: str | None,
) -> list[str] | None:
    if not tables_arg:
        return all_tables

    requested = {
        name.strip()
        for name in tables_arg.split(",")
        if name.strip()
    }
    missing = requested - set(all_tables)
    if missing:
        print(f"Unknown source tables: {', '.join(sorted(missing))}")
        return None
    return [table for table in all_tables if table in requested]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Migrate schema and all row data from dev MySQL to test MySQL."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned DDL and row counts; do not modify the target.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip confirmation before writing to the target database.",
    )
    parser.add_argument(
        "--tables",
        help=(
            "Comma-separated base tables to migrate "
            "(default: all dev tables)."
        ),
    )
    parser.add_argument(
        "--schema-only",
        action="store_true",
        help="Apply schema changes only; do not truncate or copy data.",
    )
    parser.add_argument(
        "--data-only",
        action="store_true",
        help="Copy data only; skip schema DDL.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.schema_only and args.data_only:
        print(
            "Use at most one of --schema-only and --data-only.",
            file=sys.stderr,
        )
        return 1

    run_schema = not args.data_only
    run_data = not args.schema_only

    try:
        source = verify_connection("SOURCE (dev)", SOURCE_DB)
        target = verify_connection("TARGET (test)", TARGET_DB)
    except pymysql.MySQLError as exc:
        print(f"Connection error: {exc}", file=sys.stderr)
        return 1

    source_db = SOURCE_DB["database"]
    target_db = TARGET_DB["database"]

    try:
        all_tables = list_base_tables(source, source_db)
        tables = resolve_tables(all_tables, args.tables)
        if tables is None:
            return 1

        print(f"\nTables selected for migration: {len(tables)}")

        schema_counts = {"tables_created": 0, "columns_added": 0}
        if run_schema:
            print("\n=== Phase 1: schema sync ===")
            diff = compare_schemas(
                source,
                target,
                source_db=source_db,
                target_db=target_db,
                tables=tables,
            )
            if diff.target_only_tables:
                print(
                    "Tables on test only (left unchanged): "
                    + ", ".join(diff.target_only_tables)
                )
            if diff.missing_tables:
                print(
                    f"Missing tables on test ({len(diff.missing_tables)}): "
                    + ", ".join(diff.missing_tables)
                )
            if diff.missing_columns:
                col_count = len(diff.missing_columns)
                print(f"Tables with missing columns ({col_count}):")
                for table, columns in sorted(diff.missing_columns.items()):
                    print(f"  {table}: {', '.join(columns)}")
            if not diff.has_changes:
                print("No schema changes required.")

            schema_counts = apply_schema_diff(
                source,
                target,
                diff,
                source_db=source_db,
                dry_run=args.dry_run,
            )

        copied_rows = 0
        if run_data:
            print("\n=== Phase 2: data copy ===")
            if not args.dry_run and not args.yes:
                print(
                    f"\nWARNING: This will TRUNCATE and REPLACE data in "
                    f"{len(tables)} table(s) on "
                    f"{TARGET_DB['host']}/{target_db}."
                )
                answer = input("Type 'yes' to continue: ").strip().lower()
                if answer != "yes":
                    print("Aborted.")
                    return 1

            with target.cursor() as cur:
                if not args.dry_run:
                    cur.execute("SET FOREIGN_KEY_CHECKS=0")

            for index, table in enumerate(tables, start=1):
                source_rows = count_rows(source, table)
                print(
                    f"[{index}/{len(tables)}] `{table}` "
                    f"({source_rows:,} source row(s))...",
                    end=" ",
                    flush=True,
                )

                columns = common_columns(
                    source,
                    target,
                    source_db=source_db,
                    target_db=target_db,
                    table=table,
                )
                truncate_table(target, table, dry_run=args.dry_run)
                rows = copy_table_data(
                    source,
                    target,
                    table,
                    columns,
                    dry_run=args.dry_run,
                )
                copied_rows += rows

                if not args.dry_run:
                    target.commit()
                    print(f"truncated, {rows:,} row(s) copied")
                else:
                    print("planned")

            if not args.dry_run:
                with target.cursor() as cur:
                    cur.execute("SET FOREIGN_KEY_CHECKS=1")
                target.commit()

        if args.dry_run:
            print("\nDry run complete — no changes were made.")
        else:
            print(
                "\nMigration completed successfully "
                f"({schema_counts['tables_created']} table(s) created, "
                f"{schema_counts['columns_added']} column(s) added, "
                f"{copied_rows:,} row(s) copied)."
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
