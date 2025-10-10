import sys
import os
from sqlmodel import SQLModel, create_engine, Session, text
from sqlalchemy.exc import OperationalError
import time
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Add the backend directory to the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from database import engine, SQLALCHEMY_DATABASE_URL

def add_json_columns():
    logger.info("Running migration: Adding JSON columns")
    
    is_sqlite = SQLALCHEMY_DATABASE_URL.startswith("sqlite")
    
    with Session(engine) as session:
        try:
            # Check if the columns already exist
            if is_sqlite:
                result = session.execute(text("PRAGMA table_info(projects)"))
                columns = [row[1] for row in result.fetchall()]
            else:
                result = session.execute(text("SHOW COLUMNS FROM projects"))
                columns = [row[0] for row in result.fetchall()]

            # Add xdr_excel_json column
            if 'xdr_excel_json' not in columns:
                if is_sqlite:
                    session.execute(text("ALTER TABLE projects ADD COLUMN xdr_excel_json TEXT"))
                    session.commit()
                    logger.info("Added xdr_excel_json column to projects table (SQLite)")
                else:
                    session.execute(text("ALTER TABLE projects ADD COLUMN xdr_excel_json JSON"))
                    session.commit()
                    logger.info("Added xdr_excel_json column to projects table")
            else:
                logger.info("xdr_excel_json column already exists in projects table. Skipping.")

            # Add datalayer_json column
            if 'datalayer_json' not in columns:
                if is_sqlite:
                    session.execute(text("ALTER TABLE projects ADD COLUMN datalayer_json TEXT"))
                    session.commit()
                    logger.info("Added datalayer_json column to projects table (SQLite)")
                else:
                    session.execute(text("ALTER TABLE projects ADD COLUMN datalayer_json JSON"))
                    session.commit()
                    logger.info("Added datalayer_json column to projects table")
            else:
                logger.info("datalayer_json column already exists in projects table. Skipping.")
            
            session.commit()
            logger.info("Migration completed successfully")
        except OperationalError as e:
            logger.error(f"Database Operational Error during migration: {e}")
            session.rollback()
        except Exception as e:
            logger.error(f"An unexpected error occurred during migration: {e}")
            session.rollback()

if __name__ == "__main__":
    add_json_columns()
