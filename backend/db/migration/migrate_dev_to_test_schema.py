"""
Copy database schema (no data) from dev (10.100.21.222) to test (10.100.21.234).

Migrates base tables, views, triggers, and stored routines using SHOW CREATE
statements from the source. The target schema is replaced: existing objects in
the selected scope are dropped before recreation.

Usage (from backend/):

    python migrations/migrate_dev_to_test_schema.py --dry-run
    python migrations/migrate_dev_to_test_schema.py --yes
    python migrations/migrate_dev_to_test_schema.py --yes --tables projects,users
    python migrations/migrate_dev_to_test_schema.py --yes --skip-routines
"""
from __future__ import annotations

import argparse
import re
import sys
from typing import Any

import pymysql
from pymysql.cursors import DictCursor

# Dev DB — source
SOURCE_DB: dict[str, Any] = {
    "host": "10.100.21.222",
    "port": 3306,
    "user": "karthickvel",
    "password": "Kar#do@2506",
    "database": "acc_xdr",
}

# Test DB — target
TARGET_DB: dict[str, Any] = {
    "host": "10.100.21.234",
    "port": 3306,
    "user": "jothi",
    "password": "Xera$531",
    "database": "acc_xdr",
}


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


def _strip_definer(sql: str) -> str:
    return re.sub(
        r"DEFINER\s*=\s*(?:`[^`]+`@`[^`]+`|'[^']+'@'[^']+')\s*",
        "",
        sql,
        flags=re.IGNORECASE,
    )


def verify_connection(label: str, config: dict[str, Any]) -> pymysql.connections.Connection:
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


def list_tables_by_type(
    conn: pymysql.connections.Connection,
    database: str,
    table_type: str,
) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SHOW FULL TABLES WHERE Table_type = %s",
            (table_type,),
        )
        rows = cur.fetchall()
    key = _table_list_key(database)
    return sorted(row[key] for row in rows)


def list_triggers(
    conn: pymysql.connections.Connection,
    database: str,
) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT TRIGGER_NAME
            FROM information_schema.TRIGGERS
            WHERE TRIGGER_SCHEMA = %s
            ORDER BY TRIGGER_NAME
            """,
            (database,),
        )
        rows = cur.fetchall()
    return [row["TRIGGER_NAME"] for row in rows]


def list_routines(
    conn: pymysql.connections.Connection,
    database: str,
) -> list[tuple[str, str]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT ROUTINE_NAME, ROUTINE_TYPE
            FROM information_schema.ROUTINES
            WHERE ROUTINE_SCHEMA = %s
            ORDER BY ROUTINE_TYPE, ROUTINE_NAME
            """,
            (database,),
        )
        rows = cur.fetchall()
    return [(row["ROUTINE_NAME"], row["ROUTINE_TYPE"]) for row in rows]


def fetch_create_table(conn: pymysql.connections.Connection, table: str) -> str:
    with conn.cursor() as cur:
        cur.execute(f"SHOW CREATE TABLE `{table}`")
        row = cur.fetchone()
    if not row:
        raise RuntimeError(f"Could not read CREATE TABLE for `{table}`")
    return row["Create Table"]


def fetch_create_view(conn: pymysql.connections.Connection, view: str) -> str:
    with conn.cursor() as cur:
        cur.execute(f"SHOW CREATE VIEW `{view}`")
        row = cur.fetchone()
    if not row:
        raise RuntimeError(f"Could not read CREATE VIEW for `{view}`")
    return row["Create View"]


def fetch_create_trigger(conn: pymysql.connections.Connection, trigger: str) -> str:
    with conn.cursor() as cur:
        cur.execute(f"SHOW CREATE TRIGGER `{trigger}`")
        row = cur.fetchone()
    if not row:
        raise RuntimeError(f"Could not read CREATE TRIGGER for `{trigger}`")
    return row["SQL Original Statement"]


def fetch_create_routine(
    conn: pymysql.connections.Connection,
    name: str,
    routine_type: str,
) -> str:
    statement = "PROCEDURE" if routine_type.upper() == "PROCEDURE" else "FUNCTION"
    with conn.cursor() as cur:
        cur.execute(f"SHOW CREATE {statement} `{name}`")
        row = cur.fetchone()
    if not row:
        raise RuntimeError(f"Could not read CREATE {statement} for `{name}`")
    key = f"Create {statement.title()}"
    return row[key]


def drop_target_objects(
    target: pymysql.connections.Connection,
    *,
    tables: list[str],
    views: list[str],
    routines: list[tuple[str, str]],
) -> None:
    with target.cursor() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS=0")

        for view in views:
            cur.execute(f"DROP VIEW IF EXISTS `{view}`")

        for table in tables:
            cur.execute(f"DROP TABLE IF EXISTS `{table}`")

        for name, routine_type in routines:
            statement = "PROCEDURE" if routine_type.upper() == "PROCEDURE" else "FUNCTION"
            cur.execute(f"DROP {statement} IF EXISTS `{name}`")

        cur.execute("SET FOREIGN_KEY_CHECKS=1")


def apply_schema(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    *,
    tables: list[str],
    views: list[str],
    triggers: list[str],
    routines: list[tuple[str, str]],
    include_views: bool,
    include_triggers: bool,
    include_routines: bool,
) -> dict[str, int]:
    counts = {
        "tables": 0,
        "views": 0,
        "triggers": 0,
        "routines": 0,
    }

    with target.cursor() as cur:
        cur.execute("SET FOREIGN_KEY_CHECKS=0")

        for table in tables:
            ddl = fetch_create_table(source, table)
            cur.execute(ddl)
            counts["tables"] += 1
            print(f"  table `{table}` created")

        if include_views:
            for view in views:
                ddl = _strip_definer(fetch_create_view(source, view))
                cur.execute(ddl)
                counts["views"] += 1
                print(f"  view `{view}` created")

        if include_triggers:
            for trigger in triggers:
                ddl = _strip_definer(fetch_create_trigger(source, trigger))
                cur.execute(ddl)
                counts["triggers"] += 1
                print(f"  trigger `{trigger}` created")

        if include_routines:
            for name, routine_type in routines:
                ddl = _strip_definer(fetch_create_routine(source, name, routine_type))
                cur.execute(ddl)
                counts["routines"] += 1
                print(f"  {routine_type.lower()} `{name}` created")

        cur.execute("SET FOREIGN_KEY_CHECKS=1")

    target.commit()
    return counts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migrate MySQL schema (no data) from source to target.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List objects that would be replaced; do not modify the target.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip confirmation before replacing target schema.",
    )
    parser.add_argument(
        "--tables",
        help="Comma-separated base tables to migrate (default: all source tables).",
    )
    parser.add_argument(
        "--skip-views",
        action="store_true",
        help="Do not migrate views.",
    )
    parser.add_argument(
        "--skip-triggers",
        action="store_true",
        help="Do not migrate triggers.",
    )
    parser.add_argument(
        "--skip-routines",
        action="store_true",
        help="Do not migrate stored procedures/functions.",
    )
    return parser.parse_args()


def _resolve_tables(all_tables: list[str], tables_arg: str | None) -> list[str] | None:
    if not tables_arg:
        return all_tables

    requested = {name.strip() for name in tables_arg.split(",") if name.strip()}
    missing = requested - set(all_tables)
    if missing:
        print(f"Unknown source tables: {', '.join(sorted(missing))}")
        return None
    return [table for table in all_tables if table in requested]


def main() -> int:
    args = parse_args()

    try:
        source = verify_connection("SOURCE (dev)", SOURCE_DB)
        target = verify_connection("TARGET (test)", TARGET_DB)
    except pymysql.MySQLError as exc:
        print(f"Connection error: {exc}", file=sys.stderr)
        return 1

    include_views = not args.skip_views
    include_triggers = not args.skip_triggers
    include_routines = not args.skip_routines

    try:
        source_db = SOURCE_DB["database"]
        target_db = TARGET_DB["database"]

        all_tables = list_tables_by_type(source, source_db, "BASE TABLE")
        tables = _resolve_tables(all_tables, args.tables)
        if tables is None:
            return 1

        source_views = list_tables_by_type(source, source_db, "VIEW") if include_views else []
        source_triggers = list_triggers(source, source_db) if include_triggers else []
        source_routines = list_routines(source, source_db) if include_routines else []

        target_tables = list_tables_by_type(target, target_db, "BASE TABLE")
        target_views = list_tables_by_type(target, target_db, "VIEW") if include_views else []
        target_routines = list_routines(target, target_db) if include_routines else []

        tables_to_drop = sorted(set(target_tables) & set(tables)) if args.tables else target_tables
        views_to_drop = target_views if include_views and not args.tables else []
        routines_to_drop = target_routines if include_routines and not args.tables else []

        print("\nSource schema objects:")
        print(f"  tables:    {len(tables)}")
        print(f"  views:     {len(source_views) if include_views and not args.tables else 0}")
        print(f"  triggers:  {len(source_triggers) if include_triggers and not args.tables else 0}")
        print(f"  routines:  {len(source_routines) if include_routines and not args.tables else 0}")

        print("\nTarget objects to drop:")
        print(f"  tables:    {len(tables_to_drop)}")
        print(f"  views:     {len(views_to_drop)}")
        print(f"  routines:  {len(routines_to_drop)}")

        if args.dry_run:
            print("\nDry run — no changes will be made.")
            if tables_to_drop:
                print("\nTables to drop on target:")
                for table in tables_to_drop:
                    print(f"  {table}")
            print("\nTables to create from source:")
            for table in tables:
                print(f"  {table}")
            if include_views and not args.tables and source_views:
                print("\nViews to create from source:")
                for view in source_views:
                    print(f"  {view}")
            if include_triggers and not args.tables and source_triggers:
                print("\nTriggers to create from source:")
                for trigger in source_triggers:
                    print(f"  {trigger}")
            if include_routines and not args.tables and source_routines:
                print("\nRoutines to create from source:")
                for name, routine_type in source_routines:
                    print(f"  {routine_type} {name}")
            return 0

        if not args.yes:
            print(
                f"\nWARNING: This will REPLACE schema objects on "
                f"{TARGET_DB['host']}/{target_db}. No row data will be copied."
            )
            answer = input("Type 'yes' to continue: ").strip().lower()
            if answer != "yes":
                print("Aborted.")
                return 1

        print("\nDropping existing target objects...")
        drop_target_objects(
            target,
            tables=tables_to_drop,
            views=views_to_drop,
            routines=routines_to_drop,
        )
        target.commit()

        print("\nCreating schema from source...")
        counts = apply_schema(
            source,
            target,
            tables=tables,
            views=source_views if include_views and not args.tables else [],
            triggers=source_triggers if include_triggers and not args.tables else [],
            routines=source_routines if include_routines and not args.tables else [],
            include_views=include_views and not args.tables,
            include_triggers=include_triggers and not args.tables,
            include_routines=include_routines and not args.tables,
        )

        print(
            "\nSchema migration completed successfully "
            f"({counts['tables']} table(s), {counts['views']} view(s), "
            f"{counts['triggers']} trigger(s), {counts['routines']} routine(s))."
        )
        return 0
    except Exception as exc:
        target.rollback()
        print(f"\nSchema migration failed: {exc}", file=sys.stderr)
        return 1
    finally:
        source.close()
        target.close()


if __name__ == "__main__":
    raise SystemExit(main())
