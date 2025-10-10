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

def add_is_active_column():
    logger.info("Running migration: Adding is_active column")
    
    is_sqlite = SQLALCHEMY_DATABASE_URL.startswith("sqlite")
    
    with Session(engine) as session:
        try:
            # Check if the column already exists
            if is_sqlite:
                result = session.execute(text("PRAGMA table_info(projects)"))
                columns = [row[1] for row in result.fetchall()]
            else:
                result = session.execute(text("SHOW COLUMNS FROM projects LIKE 'is_active'"))
                columns = [row[0] for row in result.fetchall()]

            if 'is_active' not in columns:
                if is_sqlite:
                    session.execute(text("ALTER TABLE projects ADD COLUMN is_active BOOLEAN DEFAULT 1"))
                    session.commit()
                    logger.info("Added is_active column to projects table (SQLite)")
                else:
                    session.execute(text("ALTER TABLE projects ADD COLUMN is_active BOOLEAN DEFAULT TRUE"))
                    session.commit()
                    logger.info("Added is_active column to projects table")
            else:
                logger.info("is_active column already exists in projects table. Skipping.")
            
            session.commit()
            logger.info("Migration completed successfully")
        except OperationalError as e:
            logger.error(f"Database Operational Error during migration: {e}")
            session.rollback()
        except Exception as e:
            logger.error(f"An unexpected error occurred during migration: {e}")
            session.rollback()

if __name__ == "__main__":
    add_is_active_column()
