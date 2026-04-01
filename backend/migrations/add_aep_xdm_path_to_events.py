"""
Adds aep_xdm_path to events for AEP / Web SDK XDM field documentation in Define Goals UI.
Run once against MySQL after deploying model changes: python -m migrations.add_aep_xdm_path_to_events
"""
import logging
import os
import sys

from sqlalchemy import create_engine, text

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database import SQLALCHEMY_DATABASE_URL

logger = logging.getLogger(__name__)


def run_migration() -> None:
    database_url = SQLALCHEMY_DATABASE_URL
    if "sqlite" in database_url.lower():
        logger.info("SQLite: add column manually if needed, or recreate DB with create_db_and_tables.")
        return

    engine = create_engine(database_url)
    ddl = (
        "ALTER TABLE events ADD COLUMN aep_xdm_path "
        "VARCHAR(512) NULL COMMENT 'AEP Web SDK XDM path for this event'"
    )
    with engine.connect() as connection:
        try:
            chk = connection.execute(
                text(
                    """
                    SELECT COUNT(*) AS c FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'events'
                      AND COLUMN_NAME = 'aep_xdm_path'
                    """
                )
            )
            row = chk.fetchone()
            if row and int(row[0]) > 0:
                logger.info("Column events.aep_xdm_path already exists, skipping.")
                return
        except Exception as exc:
            logger.warning("Could not verify column via information_schema: %s", exc)

    with engine.begin() as connection:
        connection.execute(text(ddl))
        logger.info("Added column events.aep_xdm_path")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_migration()
