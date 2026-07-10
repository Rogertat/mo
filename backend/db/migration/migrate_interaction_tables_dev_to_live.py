#!/usr/bin/env python3
"""
Dev -> Live migration for interaction configuration tables.

Preserves every row already on LIVE (matched by natural key) and inserts only
missing rows copied from DEV.

Tables (insert order respects dependencies):
  1. audit_interaction_filter_keys      — taxonomy master (parent)
  2. audit_interaction_filter_mappings  — resolver (target_key -> filter keys)
  3. heal_interaction_mappings          — heal bridge (independent config)

Phase 1 — schema (additive, existing live data preserved):
  - Compare every base table + column on DEV vs LIVE
  - CREATE missing tables on LIVE (DDL copied from DEV)
  - ALTER TABLE ADD COLUMN for every column present on DEV but missing on LIVE

Phase 2 — interaction config data (3 tables only):
  - Insert missing rows from DEV (natural-key idempotent)
  - Backfill taxonomy on existing filter keys where taxonomy_category_key IS NULL

Edit SOURCE_DB / TARGET_DB below for your environment.

Usage (from backend/):
  # Preview schema diff + data plan (no writes)
  python migrations/migrate_interaction_tables_dev_to_live.py --dry-run

  # Apply schema + interaction data
  python migrations/migrate_interaction_tables_dev_to_live.py --yes

  # Schema only (no row inserts)
  python migrations/migrate_interaction_tables_dev_to_live.py --yes --schema-only

  # Limit schema compare to specific tables
  python migrations/migrate_interaction_tables_dev_to_live.py --dry-run --tables audit_interaction_filter_keys,projects

  # Use hardcoded application defaults instead of reading DEV rows
  python migrations/migrate_interaction_tables_dev_to_live.py --yes --hardcoded
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pymysql
from pymysql.cursors import DictCursor

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from services.audit_interaction_filter_defaults import (  # noqa: E402
    default_filter_keys,
    default_audit_interaction_filter_mapping_rows,
)
from services.heal_interaction_defaults import (  # noqa: E402
    default_heal_interaction_mapping_rows,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Dev DB — source (from backend/.env)
SOURCE_DB: Dict[str, Any] = {
    "host": "10.100.21.222",
    "port": 3306,
    "user": "karthickvel",
    "password": "Kar#do@2506",
    "database": "acc_xdr",
}

# Live DB — target (edit for truemeasure.xerago.com production if different)
TARGET_DB: Dict[str, Any] = {
    "host": "10.100.21.234",
    "port": 3306,
    "user": "jothi",
    "password": "Xera$531",
    "database": "acc_xdr",
}

TABLE_FILTER_KEYS = "audit_interaction_filter_keys"
TABLE_FILTER_MAPPINGS = "audit_interaction_filter_mappings"
TABLE_HEAL_MAPPINGS = "heal_interaction_mappings"

INTERACTION_TABLES = (
    TABLE_FILTER_KEYS,
    TABLE_FILTER_MAPPINGS,
    TABLE_HEAL_MAPPINGS,
)

FILTER_KEY_TARGET_KINDS = frozenset(
    {
        "scenario_filter_key",
        "scenario_filter_key_prefix",
        "link_kind_filter_key",
        "placement_filter_key",
        "interaction_kind_filter_key",
        "logo_home_rule",
        "default_click_filter_key",
    }
)

TAXONOMY_BY_KEY = {item["key"]: item for item in default_filter_keys()}


@dataclass
class SchemaDiff:
    """Tables/columns on DEV that are missing on LIVE."""

    missing_tables: List[str] = field(default_factory=list)
    missing_columns: Dict[str, List[str]] = field(default_factory=dict)
    source_only_tables: List[str] = field(default_factory=list)
    target_only_tables: List[str] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(self.missing_tables or self.missing_columns)


def _table_list_key(database: str) -> str:
    return f"Tables_in_{database}"


def list_base_tables(
    conn: pymysql.connections.Connection,
    database: str,
) -> List[str]:
    with conn.cursor(DictCursor) as cur:
        cur.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
        key = _table_list_key(database)
        return sorted(row[key] for row in cur.fetchall())


def get_table_columns(
    conn: pymysql.connections.Connection,
    database: str,
    table: str,
) -> Dict[str, Dict[str, Any]]:
    with conn.cursor(DictCursor) as cur:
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


def fetch_create_table(
    conn: pymysql.connections.Connection,
    table: str,
) -> str:
    with conn.cursor(DictCursor) as cur:
        cur.execute(f"SHOW CREATE TABLE `{table}`")
        row = cur.fetchone()
    if not row:
        raise RuntimeError(f"Could not read CREATE TABLE for `{table}`")
    return row["Create Table"]


def _format_column_default(
    default: Any,
    column_type: str,
) -> Optional[str]:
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
    if any(token in lowered_type for token in ("int", "decimal", "float", "double", "bit")):
        return default_str
    escaped = default_str.replace("'", "''")
    return f"'{escaped}'"


def build_add_column_sql(table: str, col: Dict[str, Any]) -> str:
    name = col["COLUMN_NAME"]
    column_type = col["COLUMN_TYPE"]
    parts = [f"ALTER TABLE `{table}` ADD COLUMN `{name}` {column_type}"]
    nullable = col["IS_NULLABLE"] == "YES"
    default_sql = _format_column_default(col.get("COLUMN_DEFAULT"), column_type)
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
    tables: Optional[Sequence[str]] = None,
) -> SchemaDiff:
    source_tables = list_base_tables(source, source_db)
    target_tables = set(list_base_tables(target, target_db))
    compare_tables = list(tables) if tables else source_tables

    diff = SchemaDiff()
    diff.source_only_tables = sorted(set(source_tables) - target_tables)
    diff.target_only_tables = sorted(target_tables - set(source_tables))

    for table in compare_tables:
        if table not in source_tables:
            logger.warning("Source table not found, skipping schema compare: %s", table)
            continue
        if table not in target_tables:
            diff.missing_tables.append(table)
            continue

        source_cols = get_table_columns(source, source_db, table)
        target_cols = get_table_columns(target, target_db, table)
        missing = [
            name
            for name in source_cols
            if name not in target_cols
        ]
        if missing:
            diff.missing_columns[table] = missing

    diff.missing_tables.sort()
    return diff


def print_schema_report(diff: SchemaDiff) -> None:
    logger.info("=== Schema comparison (DEV -> LIVE) ===")
    if diff.missing_tables:
        logger.info("Missing tables on LIVE (%s): %s", len(diff.missing_tables), ", ".join(diff.missing_tables))
    else:
        logger.info("Missing tables on LIVE: none")

    if diff.missing_columns:
        logger.info("Tables with missing columns on LIVE (%s):", len(diff.missing_columns))
        for table, columns in sorted(diff.missing_columns.items()):
            logger.info("  %s: %s", table, ", ".join(columns))
    else:
        logger.info("Missing columns on LIVE: none")

    if diff.target_only_tables:
        logger.info(
            "Tables on LIVE only (not on DEV, left unchanged): %s",
            ", ".join(diff.target_only_tables),
        )


def apply_schema_diff(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
    diff: SchemaDiff,
    *,
    source_db: str,
    target_db: str,
    dry_run: bool,
) -> Dict[str, int]:
    counts = {"tables_created": 0, "columns_added": 0}
    if not diff.has_changes:
        logger.info("Schema is in sync — no DDL changes needed.")
        return counts

    with target.cursor() as cursor:
        for table in diff.missing_tables:
            ddl = fetch_create_table(source, table)
            if dry_run:
                logger.info("[dry-run] Would CREATE TABLE `%s`", table)
            else:
                cursor.execute(ddl)
                logger.info("Created table `%s`", table)
            counts["tables_created"] += 1

        for table, column_names in sorted(diff.missing_columns.items()):
            source_cols = get_table_columns(source, source_db, table)
            for column_name in column_names:
                col = source_cols[column_name]
                sql = build_add_column_sql(table, col)
                if dry_run:
                    logger.info("[dry-run] Would run: %s", sql)
                else:
                    cursor.execute(sql)
                    logger.info("Added column `%s`.`%s`", table, column_name)
                counts["columns_added"] += 1

    return counts


def resolve_schema_tables(
    source: pymysql.connections.Connection,
    source_db: str,
    tables_arg: Optional[str],
) -> Optional[List[str]]:
    if not tables_arg:
        return None
    all_tables = set(list_base_tables(source, source_db))
    requested = [name.strip() for name in tables_arg.split(",") if name.strip()]
    unknown = [name for name in requested if name not in all_tables]
    if unknown:
        logger.error("Unknown source tables: %s", ", ".join(unknown))
        return None
    return requested


def _connect(
    config: Dict[str, Any],
    *,
    dict_cursor: bool = False,
) -> pymysql.connections.Connection:
    cursor_class = DictCursor if dict_cursor else pymysql.cursors.Cursor
    return pymysql.connect(
        host=config["host"],
        port=config["port"],
        user=config["user"],
        password=config["password"],
        database=config["database"],
        charset="utf8mb4",
        cursorclass=cursor_class,
        autocommit=False,
    )


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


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


def backfill_taxonomy_on_target(
    cursor: pymysql.cursors.Cursor,
    dev_keys_by_key: Dict[str, Dict[str, Any]],
    *,
    dry_run: bool,
) -> int:
    """Fill taxonomy on existing LIVE rows without overwriting non-null values."""
    cursor.execute(
        f"""
        SELECT `key`, taxonomy_category_key
        FROM {TABLE_FILTER_KEYS}
        """
    )
    rows = cursor.fetchall()
    updated = 0
    now = _now()
    for key, existing_taxonomy in rows:
        if existing_taxonomy is not None:
            continue
        dev_row = dev_keys_by_key.get(key)
        defaults = dev_row or TAXONOMY_BY_KEY.get(key)
        if not defaults:
            continue
        if dry_run:
            updated += 1
            continue
        cursor.execute(
            f"""
            UPDATE {TABLE_FILTER_KEYS}
            SET taxonomy_category_key = %s,
                taxonomy_category_label = %s,
                taxonomy_category_sort_order = %s,
                execution_profile = %s,
                label = COALESCE(NULLIF(label, ''), %s),
                updated_at = %s
            WHERE `key` = %s AND taxonomy_category_key IS NULL
            """,
            (
                defaults.get("taxonomy_category_key"),
                defaults.get("taxonomy_category_label"),
                int(defaults.get("taxonomy_category_sort_order") or 0),
                defaults.get("execution_profile"),
                defaults.get("label"),
                now,
                key,
            ),
        )
        updated += cursor.rowcount
    logger.info(
        "Taxonomy backfill on LIVE: %s row(s) %s",
        updated,
        "would update" if dry_run else "updated",
    )
    return updated


def filter_key_exists(cursor: pymysql.cursors.Cursor, key: str) -> bool:
    cursor.execute(
        f"SELECT 1 FROM {TABLE_FILTER_KEYS} WHERE `key` = %s LIMIT 1",
        (key,),
    )
    return cursor.fetchone() is not None


def mapping_row_exists(
    cursor: pymysql.cursors.Cursor,
    table: str,
    mapping_kind: str,
    source_key: str,
    target_key: Optional[str],
    canonical_trigger: Optional[str],
) -> bool:
    cursor.execute(
        f"""
        SELECT 1 FROM {table}
        WHERE mapping_kind = %s
          AND source_key = %s
          AND ((target_key IS NULL AND %s IS NULL) OR target_key = %s)
          AND ((canonical_trigger IS NULL AND %s IS NULL) OR canonical_trigger = %s)
        LIMIT 1
        """,
        (
            mapping_kind,
            source_key,
            target_key,
            target_key,
            canonical_trigger,
            canonical_trigger,
        ),
    )
    return cursor.fetchone() is not None


def load_filter_keys_from_db(
    source: pymysql.connections.Connection,
) -> List[Dict[str, Any]]:
    with source.cursor() as cur:
        cur.execute(
            f"""
            SELECT `key`, label, description, engine_gate,
                   taxonomy_category_key, taxonomy_category_label,
                   taxonomy_category_sort_order, execution_profile,
                   is_active, sort_order, created_at, updated_at
            FROM {TABLE_FILTER_KEYS}
            ORDER BY sort_order, `key`
            """
        )
        columns = [col[0] for col in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def load_mappings_from_db(
    source: pymysql.connections.Connection,
    table: str,
) -> List[Dict[str, Any]]:
    with source.cursor() as cur:
        cur.execute(
            f"""
            SELECT mapping_kind, source_key, target_key, canonical_trigger,
                   is_active, sort_order, updated_at
            FROM {table}
            ORDER BY mapping_kind, source_key, target_key, canonical_trigger
            """
        )
        columns = [col[0] for col in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def hardcoded_filter_keys() -> List[Dict[str, Any]]:
    now = _now()
    rows: List[Dict[str, Any]] = []
    for item in default_filter_keys():
        rows.append(
            {
                "key": item["key"],
                "label": item["label"],
                "description": item.get("description"),
                "engine_gate": item.get("engine_gate"),
                "taxonomy_category_key": item.get("taxonomy_category_key"),
                "taxonomy_category_label": item.get("taxonomy_category_label"),
                "taxonomy_category_sort_order": int(
                    item.get("taxonomy_category_sort_order") or 0
                ),
                "execution_profile": item.get("execution_profile"),
                "is_active": True,
                "sort_order": int(item.get("sort_order") or 0),
                "created_at": now,
                "updated_at": now,
            }
        )
    return rows


def hardcoded_filter_mappings() -> List[Dict[str, Any]]:
    now = _now()
    return [
        {
            "mapping_kind": row["mapping_kind"],
            "source_key": row["source_key"],
            "target_key": row.get("target_key"),
            "canonical_trigger": row.get("canonical_trigger"),
            "is_active": bool(row.get("is_active", True)),
            "sort_order": int(row.get("sort_order") or 0),
            "updated_at": now,
        }
        for row in default_audit_interaction_filter_mapping_rows()
    ]


def hardcoded_heal_mappings() -> List[Dict[str, Any]]:
    now = _now()
    return [
        {
            "mapping_kind": row["mapping_kind"],
            "source_key": row["source_key"],
            "target_key": row.get("target_key"),
            "canonical_trigger": row.get("canonical_trigger"),
            "is_active": bool(row.get("is_active", True)),
            "sort_order": int(row.get("sort_order") or 0),
            "updated_at": now,
        }
        for row in default_heal_interaction_mapping_rows()
    ]


def insert_filter_key(
    cursor: pymysql.cursors.Cursor,
    row: Dict[str, Any],
    *,
    dry_run: bool,
) -> bool:
    key = str(row["key"])
    if filter_key_exists(cursor, key):
        return False
    if dry_run:
        return True
    cursor.execute(
        f"""
        INSERT INTO {TABLE_FILTER_KEYS} (
            `key`, label, description, engine_gate,
            taxonomy_category_key, taxonomy_category_label,
            taxonomy_category_sort_order, execution_profile,
            is_active, sort_order, created_at, updated_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            key,
            row["label"],
            row.get("description"),
            row.get("engine_gate"),
            row.get("taxonomy_category_key"),
            row.get("taxonomy_category_label"),
            int(row.get("taxonomy_category_sort_order") or 0),
            row.get("execution_profile"),
            int(row.get("is_active", 1)),
            int(row.get("sort_order") or 0),
            row.get("created_at") or _now(),
            row.get("updated_at") or _now(),
        ),
    )
    return True


def insert_mapping_row(
    cursor: pymysql.cursors.Cursor,
    table: str,
    row: Dict[str, Any],
    *,
    dry_run: bool,
) -> bool:
    kind = str(row["mapping_kind"])
    source = str(row["source_key"])
    target = row.get("target_key")
    trigger = row.get("canonical_trigger")
    if mapping_row_exists(cursor, table, kind, source, target, trigger):
        return False
    if dry_run:
        return True
    cursor.execute(
        f"""
        INSERT INTO {table} (
            mapping_kind, source_key, target_key, canonical_trigger,
            is_active, sort_order, updated_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            kind,
            source,
            target,
            trigger,
            int(row.get("is_active", 1)),
            int(row.get("sort_order") or 0),
            row.get("updated_at") or _now(),
        ),
    )
    return True


def validate_filter_mapping_dependencies(
    cursor: pymysql.cursors.Cursor,
    rows: Sequence[Dict[str, Any]],
) -> List[str]:
    warnings: List[str] = []
    for row in rows:
        kind = str(row.get("mapping_kind") or "")
        target = row.get("target_key")
        if kind not in FILTER_KEY_TARGET_KINDS or not target:
            continue
        if not filter_key_exists(cursor, str(target)):
            warnings.append(
                f"{kind}:{row.get('source_key')} -> missing filter key '{target}'"
            )
    return warnings


def migrate_table_batch(
    label: str,
    rows: Sequence[Dict[str, Any]],
    inserter,
    *,
    dry_run: bool,
) -> Tuple[int, int]:
    inserted = 0
    skipped = 0
    for row in rows:
        if inserter(row, dry_run=dry_run):
            inserted += 1
        else:
            skipped += 1
    logger.info(
        "%s: %s insert / %s skip (total %s)",
        label,
        inserted,
        skipped,
        len(rows),
    )
    return inserted, skipped


def verify_connection(
    label: str,
    config: Dict[str, Any],
) -> pymysql.connections.Connection:
    endpoint = (
        f"{config['user']}@{config['host']}:"
        f"{config['port']}/{config['database']}"
    )
    logger.info("Connecting to %s: %s", label, endpoint)
    conn = _connect(config)
    with conn.cursor() as cur:
        cur.execute("SELECT 1")
        cur.fetchone()
    logger.info("  %s connection OK", label)
    return conn


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migrate interaction configuration tables from dev to live."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report inserts/skips without writing to the live database.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip confirmation prompt before writing to live.",
    )
    parser.add_argument(
        "--hardcoded",
        action="store_true",
        help="Use application default seed rows instead of reading from dev.",
    )
    parser.add_argument(
        "--schema-only",
        action="store_true",
        help="Apply schema diff only; skip interaction data inserts.",
    )
    parser.add_argument(
        "--tables",
        help="Comma-separated tables for schema compare (default: all DEV base tables).",
    )
    return parser.parse_args()


def run_migration(args: argparse.Namespace) -> int:
    source = verify_connection("SOURCE (dev)", SOURCE_DB)
    target = verify_connection("TARGET (live)", TARGET_DB)

    schema_tables = resolve_schema_tables(source, SOURCE_DB["database"], args.tables)
    if schema_tables is not None and args.tables and schema_tables == []:
        return 1
    if args.tables and schema_tables is None:
        return 1

    try:
        schema_diff = compare_schemas(
            source,
            target,
            source_db=SOURCE_DB["database"],
            target_db=TARGET_DB["database"],
            tables=schema_tables,
        )
        print_schema_report(schema_diff)

        if args.dry_run:
            logger.info("Dry run — no changes will be committed.")

        schema_counts = apply_schema_diff(
            source,
            target,
            schema_diff,
            source_db=SOURCE_DB["database"],
            target_db=TARGET_DB["database"],
            dry_run=args.dry_run,
        )
        logger.info(
            "Schema sync: tables_created=%s columns_added=%s",
            schema_counts["tables_created"],
            schema_counts["columns_added"],
        )

        if args.schema_only:
            if not args.dry_run:
                target.commit()
                logger.info("Committed schema changes to %s", TARGET_DB["database"])
            return 0

        if args.hardcoded:
            filter_keys = hardcoded_filter_keys()
            filter_mappings = hardcoded_filter_mappings()
            heal_mappings = hardcoded_heal_mappings()
            dev_keys_by_key = {row["key"]: row for row in filter_keys}
            mode_label = "hardcoded defaults"
        else:
            for table in INTERACTION_TABLES:
                if not table_exists(source, SOURCE_DB["database"], table):
                    logger.error("Source table missing: %s", table)
                    return 1

            filter_keys = load_filter_keys_from_db(source)
            filter_mappings = load_mappings_from_db(source, TABLE_FILTER_MAPPINGS)
            heal_mappings = load_mappings_from_db(source, TABLE_HEAL_MAPPINGS)
            dev_keys_by_key = {row["key"]: row for row in filter_keys}
            mode_label = "dev snapshot"

        logger.info("Migration mode: %s", mode_label)
        logger.info(
            "Rows to process: keys=%s, filter_mappings=%s, heal_mappings=%s",
            len(filter_keys),
            len(filter_mappings),
            len(heal_mappings),
        )

        cursor = target.cursor()

        backfill_taxonomy_on_target(
            cursor,
            dev_keys_by_key,
            dry_run=args.dry_run,
        )

        stats: Dict[str, Tuple[int, int]] = {}

        stats[TABLE_FILTER_KEYS] = migrate_table_batch(
            TABLE_FILTER_KEYS,
            filter_keys,
            lambda row, dry_run: insert_filter_key(cursor, row, dry_run=dry_run),
            dry_run=args.dry_run,
        )

        dep_warnings = validate_filter_mapping_dependencies(cursor, filter_mappings)
        for warning in dep_warnings:
            logger.warning("Dependency check: %s", warning)

        stats[TABLE_FILTER_MAPPINGS] = migrate_table_batch(
            TABLE_FILTER_MAPPINGS,
            filter_mappings,
            lambda row, dry_run: insert_mapping_row(
                cursor, TABLE_FILTER_MAPPINGS, row, dry_run=dry_run
            ),
            dry_run=args.dry_run,
        )

        stats[TABLE_HEAL_MAPPINGS] = migrate_table_batch(
            TABLE_HEAL_MAPPINGS,
            heal_mappings,
            lambda row, dry_run: insert_mapping_row(
                cursor, TABLE_HEAL_MAPPINGS, row, dry_run=dry_run
            ),
            dry_run=args.dry_run,
        )

        if not args.dry_run:
            target.commit()
            logger.info("Committed changes to %s", TARGET_DB["database"])

        total_inserted = sum(pair[0] for pair in stats.values())
        total_skipped = sum(pair[1] for pair in stats.values())
        logger.info(
            "Done (%s): inserted=%s skipped=%s (existing live rows preserved)",
            mode_label,
            total_inserted,
            total_skipped,
        )
        for table, (inserted, skipped) in stats.items():
            logger.info("  %s: inserted=%s skipped=%s", table, inserted, skipped)
        return 0
    except Exception as exc:
        logger.error("Migration failed: %s", exc)
        target.rollback()
        raise
    finally:
        source.close()
        target.close()


def main() -> int:
    args = parse_args()

    if not args.dry_run and not args.yes:
        mode = "hardcoded defaults" if args.hardcoded else "dev snapshot"
        scope = args.tables or "all DEV base tables"
        phases = "schema only" if args.schema_only else "schema + interaction data"
        print(
            f"\nThis will sync {phases} to LIVE "
            f"({TARGET_DB['host']}/{TARGET_DB['database']}) using {mode}."
        )
        print(f"Schema compare scope: {scope}")
        print("Existing live rows (matched by natural key) will be kept.")
        print("Missing tables/columns from DEV will be added on LIVE.")
        if not args.schema_only:
            print("Only missing interaction config rows from DEV will be inserted.")
        answer = input("Type 'yes' to continue: ").strip().lower()
        if answer != "yes":
            print("Aborted.")
            return 1

    return run_migration(args)


if __name__ == "__main__":
    raise SystemExit(main())
