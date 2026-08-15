"""Apply column type/nullable diffs from dev schema onto test (preserves data)."""
from __future__ import annotations

from pathlib import Path
import sys

_BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from db.migration.db_targets import source_db, target_db  # noqa: E402


import sys

import pymysql
from pymysql.cursors import DictCursor

SOURCE = source_db()
TARGET = target_db()


def _connect(cfg: dict) -> pymysql.connections.Connection:
    return pymysql.connect(
        **cfg,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


def _format_default(default: object) -> str | None:
    if default is None:
        return None
    if isinstance(default, bytes):
        default = default.decode()
    text = str(default)
    upper = text.upper()
    if upper.startswith("CURRENT_TIMESTAMP"):
        return f"DEFAULT {text}" if "(" in text else "DEFAULT CURRENT_TIMESTAMP"
    if upper == "NULL":
        return None
    escaped = text.replace("'", "''")
    return f"DEFAULT '{escaped}'"


def _format_extra(extra: str) -> str | None:
    extra = extra.strip()
    if not extra:
        return None
    lowered = extra.lower()
    if "default_generated" in lowered:
        return None
    if lowered.startswith("on update"):
        return extra
    if "auto_increment" in lowered:
        return extra
    return None


def build_modify_sql(
    table: str,
    column: str,
    row: dict,
) -> str:
    parts = [
        f"ALTER TABLE `{table}` MODIFY COLUMN `{column}` {row['COLUMN_TYPE']}",
        "NULL" if row["IS_NULLABLE"] == "YES" else "NOT NULL",
    ]
    default_sql = _format_default(row.get("COLUMN_DEFAULT"))
    if default_sql:
        parts.append(default_sql)
    extra = _format_extra(row.get("EXTRA") or "")
    if extra:
        parts.append(extra)
    return " ".join(parts)


def _fetch_columns(
    conn: pymysql.connections.Connection,
    database: str,
) -> dict[tuple[str, str], dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE,
                   COLUMN_DEFAULT, EXTRA
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s
            ORDER BY TABLE_NAME, ORDINAL_POSITION
            """,
            (database,),
        )
        return {
            (row["TABLE_NAME"], row["COLUMN_NAME"]): row
            for row in cur.fetchall()
        }


def find_type_diffs(
    source: pymysql.connections.Connection,
    target: pymysql.connections.Connection,
) -> list[tuple[str, str]]:
    src_cols = _fetch_columns(source, SOURCE["database"])
    tgt_cols = _fetch_columns(target, TARGET["database"])
    diffs: list[tuple[str, str]] = []
    for key, srow in sorted(src_cols.items()):
        trow = tgt_cols.get(key)
        if not trow:
            continue
        if (
            srow["COLUMN_TYPE"] != trow["COLUMN_TYPE"]
            or srow["IS_NULLABLE"] != trow["IS_NULLABLE"]
        ):
            diffs.append(key)
    return diffs


def main() -> int:
    dry_run = "--dry-run" in sys.argv

    source = _connect(SOURCE)
    target = _connect(TARGET)

    try:
        diffs = find_type_diffs(source, target)
        if not diffs:
            print("No column type diffs — test schema matches dev.")
            return 0

        print(f"Column type diffs to fix: {len(diffs)}")
        for table, column in diffs:
            with source.cursor() as cur:
                cur.execute(
                    """
                    SELECT COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, EXTRA
                    FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
                      AND COLUMN_NAME = %s
                    """,
                    (SOURCE["database"], table, column),
                )
                row = cur.fetchone()
            sql = build_modify_sql(table, column, row)
            if dry_run:
                print(f"  [dry-run] {sql}")
            else:
                print(f"  {sql}")
                with target.cursor() as cur:
                    cur.execute(sql)

        if not dry_run:
            target.commit()
            print(f"Applied {len(diffs)} column change(s) on test.")
        else:
            print("Dry run complete — no changes made.")
        return 0
    except Exception as exc:
        target.rollback()
        print(f"Failed: {exc}", file=sys.stderr)
        return 1
    finally:
        source.close()
        target.close()


if __name__ == "__main__":
    raise SystemExit(main())
