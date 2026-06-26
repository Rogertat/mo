#!/usr/bin/env python3
"""
Dev -> Test migration for interaction configuration tables.

Tables (insert order respects logical dependencies):
  1. audit_interaction_filter_keys      — taxonomy master (parent)
  2. audit_interaction_filter_mappings  — resolver (target_key -> filter keys)
  3. heal_interaction_mappings          — heal bridge (independent config)

Modes:
  --hardcoded (default)  Apply the application default seed snapshot to TEST.
  --from-dev             Copy live rows from SOURCE (dev) into TARGET (test).

Every insert is idempotent: rows are skipped when the natural key already exists.

Usage (from backend/):
  python migrations/migrate_interaction_tables_dev_to_test.py --dry-run
  python migrations/migrate_interaction_tables_dev_to_test.py --yes
  python migrations/migrate_interaction_tables_dev_to_test.py --yes --from-dev
"""

from __future__ import annotations

import argparse
import logging
import sys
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

# Dev DB — source (edit for your environment)
SOURCE_DB: Dict[str, Any] = {
    "host": "10.100.21.222",
    "port": 3306,
    "user": "karthickvel",
    "password": "Kar#do@2506",
    "database": "acc_xdr",
}

# Test DB — target (edit for your environment)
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

# Mapping kinds whose target_key references audit_interaction_filter_keys.key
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


def create_tables_if_not_exist(cursor: pymysql.cursors.Cursor) -> None:
    cursor.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {TABLE_FILTER_KEYS} (
            id INT AUTO_INCREMENT PRIMARY KEY,
            `key` VARCHAR(32) NOT NULL,
            label VARCHAR(128) NOT NULL,
            description TEXT NULL,
            engine_gate VARCHAR(64) NULL,
            taxonomy_category_key VARCHAR(64) NULL,
            taxonomy_category_label VARCHAR(128) NULL,
            taxonomy_category_sort_order INT NOT NULL DEFAULT 0,
            execution_profile VARCHAR(16) NULL,
            is_active TINYINT(1) NOT NULL DEFAULT 1,
            sort_order INT NOT NULL DEFAULT 0,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            UNIQUE KEY uq_{TABLE_FILTER_KEYS}_key (`key`),
            KEY ix_{TABLE_FILTER_KEYS}_taxonomy_category_key (taxonomy_category_key),
            KEY ix_{TABLE_FILTER_KEYS}_is_active (is_active)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )
    cursor.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {TABLE_FILTER_MAPPINGS} (
            id INT AUTO_INCREMENT PRIMARY KEY,
            mapping_kind VARCHAR(64) NOT NULL,
            source_key VARCHAR(128) NOT NULL,
            target_key VARCHAR(32) NULL,
            canonical_trigger VARCHAR(64) NULL,
            is_active TINYINT(1) NOT NULL DEFAULT 1,
            sort_order INT NOT NULL DEFAULT 0,
            updated_at DATETIME NOT NULL,
            UNIQUE KEY uq_audit_interaction_filter_mapping (
                mapping_kind, source_key, target_key, canonical_trigger
            ),
            KEY ix_{TABLE_FILTER_MAPPINGS}_mapping_kind (mapping_kind),
            KEY ix_{TABLE_FILTER_MAPPINGS}_source_key (source_key),
            KEY ix_{TABLE_FILTER_MAPPINGS}_is_active (is_active)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )
    cursor.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {TABLE_HEAL_MAPPINGS} (
            id INT AUTO_INCREMENT PRIMARY KEY,
            mapping_kind VARCHAR(64) NOT NULL,
            source_key VARCHAR(128) NOT NULL,
            target_key VARCHAR(128) NULL,
            canonical_trigger VARCHAR(64) NULL,
            is_active TINYINT(1) NOT NULL DEFAULT 1,
            sort_order INT NOT NULL DEFAULT 0,
            updated_at DATETIME NOT NULL,
            UNIQUE KEY uq_heal_interaction_mapping (
                mapping_kind, source_key, target_key, canonical_trigger
            ),
            KEY ix_{TABLE_HEAL_MAPPINGS}_mapping_kind (mapping_kind),
            KEY ix_{TABLE_HEAL_MAPPINGS}_source_key (source_key),
            KEY ix_{TABLE_HEAL_MAPPINGS}_is_active (is_active)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )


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


def load_filter_keys_from_dev(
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


def load_mappings_from_dev(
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
    """Ensure mapping target_keys that reference filter keys exist in the master table."""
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
        "%s: %s would insert / %s skip (total %s)",
        label,
        inserted,
        skipped,
        len(rows),
    )
    return inserted, skipped


def verify_connection(label: str, config: Dict[str, Any]) -> pymysql.connections.Connection:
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
        description="Migrate interaction configuration tables from dev to test."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report inserts/skips without writing to the target database.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip confirmation prompt before writing to test.",
    )
    parser.add_argument(
        "--from-dev",
        action="store_true",
        help="Read live rows from SOURCE_DB instead of hardcoded defaults.",
    )
    return parser.parse_args()


def run_migration(args: argparse.Namespace) -> int:
    source: Optional[pymysql.connections.Connection] = None
    target = verify_connection("TARGET (test)", TARGET_DB)

    try:
        if args.from_dev:
            source = verify_connection("SOURCE (dev)", SOURCE_DB)
            for table in INTERACTION_TABLES:
                if not table_exists(source, SOURCE_DB["database"], table):
                    logger.error("Source table missing: %s", table)
                    return 1

            filter_keys = load_filter_keys_from_dev(source)
            filter_mappings = load_mappings_from_dev(source, TABLE_FILTER_MAPPINGS)
            heal_mappings = load_mappings_from_dev(source, TABLE_HEAL_MAPPINGS)
            mode_label = "live dev snapshot"
        else:
            filter_keys = hardcoded_filter_keys()
            filter_mappings = hardcoded_filter_mappings()
            heal_mappings = hardcoded_heal_mappings()
            mode_label = "hardcoded defaults"

        logger.info("Migration mode: %s", mode_label)
        logger.info(
            "Rows to process: keys=%s, filter_mappings=%s, heal_mappings=%s",
            len(filter_keys),
            len(filter_mappings),
            len(heal_mappings),
        )

        if args.dry_run:
            logger.info("Dry run — no changes will be committed.")

        cursor = target.cursor()
        create_tables_if_not_exist(cursor)

        stats: Dict[str, Tuple[int, int]] = {}

        stats[TABLE_FILTER_KEYS] = migrate_table_batch(
            TABLE_FILTER_KEYS,
            filter_keys,
            lambda row, dry_run: insert_filter_key(cursor, row, dry_run=dry_run),
            dry_run=args.dry_run,
        )

        dep_warnings = validate_filter_mapping_dependencies(cursor, filter_mappings)
        if dep_warnings:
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
            "Done (%s): inserted=%s skipped=%s",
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
        if source:
            source.close()
        target.close()


def main() -> int:
    args = parse_args()

    if not args.dry_run and not args.yes:
        mode = "live dev" if args.from_dev else "hardcoded defaults"
        print(
            f"\nThis will migrate interaction tables to "
            f"{TARGET_DB['host']}/{TARGET_DB['database']} using {mode}."
        )
        print("Existing rows (matched by natural key) will be skipped.")
        answer = input("Type 'yes' to continue: ").strip().lower()
        if answer != "yes":
            print("Aborted.")
            return 1

    return run_migration(args)


if __name__ == "__main__":
    raise SystemExit(main())
