#!/usr/bin/env python3
"""
Truncate all transactional DB data and reseed required reference tables.

Keeps (re-seeded from bundled defaults after wipe):
  users, industries, goals, kpi_categories, kpis, types, metrics, dimensions,
  evars, properties, heal_interaction_mappings, audit_interaction_filter_keys,
  audit_interaction_filter_mappings, tracking_blueprint_registry

Clears (schema preserved):
  projects, events, autotag*, map_*, kpi_structured_details,
  analytics_presence_*, audits*, audit_schedules, activity_logs,
  signup_requests, integration_settings, and legacy tables.

Usage (from backend/):
  python scripts/reset_db_keep_required_seed.py --yes
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import text

from database import DatabaseSessionManager, create_db_and_tables, engine
from models import (
    DimensionDB,
    EvarDB,
    GoalDB,
    KpiCategoryDB,
    KpiDB,
    MetricDB,
    PropertyDB,
    TypeDB,
)
from controllers.base_controller import (
    init_admin_user,
    init_entity_table,
    init_industries,
)
from services.audit_interaction_filter_service import (
    bootstrap_audit_interaction_filters,
)
from services.heal_interaction_config_service import (
    bootstrap_heal_interaction_mappings,
)
from services.tracking_blueprint_service import (
    bootstrap_tracking_blueprint_registry,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# Documented reference tables — re-seeded after truncate.
KEEP_WITH_DATA_TABLES = frozenset(
    {
        "users",
        "industries",
        "goals",
        "kpi_categories",
        "kpis",
        "types",
        "metrics",
        "dimensions",
        "evars",
        "properties",
        "heal_interaction_mappings",
        "audit_interaction_filter_keys",
        "audit_interaction_filter_mappings",
        "tracking_blueprint_registry",
    }
)

# Documented transactional / legacy tables — cleared by this script.
KEEP_EMPTY_TABLES = frozenset(
    {
        "projects",
        "events",
        "autotag",
        "autotag_configure",
        "kpi_structured_details",
        "kpi_structured_details_backup",
        "project_complete_details",
        "map_goal_kpi",
        "map_goal_kpi_category",
        "map_kpi_category_kpi",
        "map_kpi_metric",
        "map_kpi_dimension",
        "map_metric_event",
        "map_dimension_evar",
        "map_dimension_property",
        "map_goal_kpi_category_kpi",
        "map_goal_industry",
        "map_textspec_event",
        "analytics_presence_audits",
        "analytics_presence_scenarios",
        "audits",
        "audit_schedules",
        "audit_logs",
        "audit_session_logs",
        "activity_logs",
        "signup_requests",
        "integration_settings",
        # Legacy / unused
        "calls",
        "deploy_requests",
        "login_otps",
        "textspec",
        "quick_scan_sessions",
        "implementation_status",
    }
)


def list_database_tables() -> list[str]:
    with engine.connect() as conn:
        dialect = conn.dialect.name
        if dialect == "mysql":
            rows = conn.execute(text("SHOW TABLES")).fetchall()
        elif dialect == "sqlite":
            rows = conn.execute(
                text(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            ).fetchall()
        else:
            raise RuntimeError(f"Unsupported database dialect: {dialect}")
    return sorted(row[0] for row in rows)


def truncate_all_tables() -> list[str]:
    tables = list_database_tables()
    if not tables:
        logger.warning("No tables found in database.")
        return []

    with engine.connect() as conn:
        dialect = conn.dialect.name
        if dialect == "mysql":
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        elif dialect == "sqlite":
            conn.execute(text("PRAGMA foreign_keys = OFF"))

        for table in tables:
            if dialect == "mysql":
                conn.execute(text(f"TRUNCATE TABLE `{table}`"))
            else:
                conn.execute(text(f'DELETE FROM "{table}"'))
            logger.info("Truncated %s", table)

        if dialect == "mysql":
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        elif dialect == "sqlite":
            conn.execute(text("PRAGMA foreign_keys = ON"))
        conn.commit()

    return tables


def seed_required_reference_data() -> None:
    """Repopulate tables listed in KEEP_WITH_DATA_TABLES."""
    heal_rows = bootstrap_heal_interaction_mappings()
    filter_rows = bootstrap_audit_interaction_filters()
    blueprint_rows = bootstrap_tracking_blueprint_registry()
    logger.info(
        "Registry seed: heal=%s, audit_filters=%s, blueprints=%s",
        heal_rows,
        filter_rows,
        blueprint_rows,
    )

    with DatabaseSessionManager() as db:
        init_admin_user(db)
        init_industries(db)
        init_entity_table(db, GoalDB, "goals")
        init_entity_table(db, KpiCategoryDB, "kpi_categories")
        init_entity_table(db, KpiDB, "kpis")
        init_entity_table(db, TypeDB, "type")
        init_entity_table(db, MetricDB, "metrics")
        init_entity_table(db, DimensionDB, "dimension")
        init_entity_table(db, EvarDB, "eVar")
        init_entity_table(db, PropertyDB, "property")

    logger.info("Reference metadata and admin user seeded.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Truncate all DB data, then reseed required reference tables "
            f"({len(KEEP_WITH_DATA_TABLES)} tables)."
        )
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip confirmation prompt.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    tables = list_database_tables()
    logger.info("Database has %s table(s).", len(tables))
    unknown = sorted(set(tables) - KEEP_WITH_DATA_TABLES - KEEP_EMPTY_TABLES)
    if unknown:
        logger.info(
            "Tables not in documented lists (will still be truncated): %s",
            ", ".join(unknown),
        )

    if not args.yes:
        print(
            "This will DELETE ALL ROWS from every table, then reseed:\n"
            f"  {', '.join(sorted(KEEP_WITH_DATA_TABLES))}\n"
        )
        answer = input("Type 'yes' to continue: ").strip().lower()
        if answer != "yes":
            print("Aborted.")
            return 1

    create_db_and_tables()
    truncated = truncate_all_tables()
    seed_required_reference_data()

    logger.info(
        "Reset complete. Truncated %s table(s). "
        "Restart the API to refresh in-memory caches.",
        len(truncated),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
