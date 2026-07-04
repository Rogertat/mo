#!/usr/bin/env python3
"""Verify audit_group_id schema migration and grouped audit rows."""

from __future__ import annotations

import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import inspect, text
from sqlmodel import create_engine

from database import create_connection_string
from services.legacy_audit_group_backfill import (
    extract_audit_type_from_details,
    parse_technical_details,
)


def main() -> int:
    engine = create_engine(create_connection_string())
    with engine.connect() as conn:
        insp = inspect(conn)
        table = "analytics_presence_audits"
        if table not in insp.get_table_names():
            print(f"FAIL: {table} table not found")
            return 1

        columns = {c["name"] for c in insp.get_columns(table)}
        indexes = {i["name"] for i in insp.get_indexes(table)}

        print("=== SCHEMA CHECK ===")
        ok = True
        if "audit_group_id" in columns:
            print("OK  audit_group_id column exists")
        else:
            print("FAIL audit_group_id column missing")
            ok = False

        if "ix_analytics_presence_audit_group" in indexes:
            print("OK  ix_analytics_presence_audit_group index exists")
        else:
            print("FAIL ix_analytics_presence_audit_group index missing")
            ok = False

        print("\n=== GROUPED AUDITS ===")
        grouped = conn.execute(
            text(
                f"""
                SELECT audit_group_id, COUNT(*) AS cnt
                FROM {table}
                WHERE audit_group_id IS NOT NULL AND audit_group_id != ''
                GROUP BY audit_group_id
                HAVING COUNT(*) > 1
                ORDER BY cnt DESC
                """
            )
        ).fetchall()

        if not grouped:
            print("(no multi-platform groups found)")
        for group_id, count in grouped:
            members = conn.execute(
                text(
                    f"""
                    SELECT id, project_id, url, technical_details
                    FROM {table}
                    WHERE audit_group_id = :group_id
                    ORDER BY id
                    """
                ),
                {"group_id": group_id},
            ).fetchall()
            types = []
            for member in members:
                td = parse_technical_details(member[3])
                audit_type = extract_audit_type_from_details(td) or "unknown"
                types.append(audit_type)
            print(f"group={group_id} rows={count} types={types} project={members[0][1]}")

        print("\n=== UNGROUPED AUDITS ===")
        ungrouped = conn.execute(
            text(
                f"""
                SELECT id, project_id, created_date, technical_details
                FROM {table}
                WHERE audit_group_id IS NULL OR audit_group_id = ''
                ORDER BY created_date DESC
                LIMIT 10
                """
            )
        ).fetchall()
        if not ungrouped:
            print("(none)")
        for row in ungrouped:
            td = parse_technical_details(row[3])
            audit_type = extract_audit_type_from_details(td) or "unknown"
            print(f"id={row[0]} project={row[1]} type={audit_type} created={row[2]}")

        print("\n=== RESULT ===")
        if ok:
            print("Migration schema verification passed.")
            return 0
        print("Migration schema verification failed.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
