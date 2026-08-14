"""
This migration adds new fields to the autotag_configure table to support
the library building and validation workflow.

- library_id: Stores the ID of the created Adobe Launch library.
- build_id: Stores the ID of the triggered build.
- build_status: Tracks the status of the build (e.g., pending, building, succeeded, failed).
- deployment_status: Tracks the status of the deployment.
- library_url: Stores the final, accessible URL of the built library artifact.
"""

from sqlalchemy import create_engine, MetaData, Table
from sqlalchemy.sql import text
import os
import sys

# Add backend directory to path to allow module imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from database import SQLALCHEMY_DATABASE_URL

def run_migration():
    """Applies the database schema migration."""
    database_url = SQLALCHEMY_DATABASE_URL
    
    if "sqlite" in database_url:
        print("Skipping migration for SQLite database.")
        return
        
    engine = create_engine(database_url)
    metadata = MetaData()

    try:
        with engine.connect() as connection:
            autotag_configure = Table('autotag_configure', metadata, autoload_with=engine)
            
            columns_to_add = {
                'library_id': "ALTER TABLE autotag_configure ADD COLUMN library_id VARCHAR(255) DEFAULT NULL",
                'build_id': "ALTER TABLE autotag_configure ADD COLUMN build_id VARCHAR(255) DEFAULT NULL",
                'build_status': "ALTER TABLE autotag_configure ADD COLUMN build_status VARCHAR(50) NOT NULL DEFAULT 'pending'",
                'deployment_status': "ALTER TABLE autotag_configure ADD COLUMN deployment_status VARCHAR(50) NOT NULL DEFAULT 'pending'",
                'library_url': "ALTER TABLE autotag_configure ADD COLUMN library_url TEXT DEFAULT NULL"
            }

            trans = connection.begin()
            try:
                for col_name, alter_statement in columns_to_add.items():
                    if col_name not in autotag_configure.c:
                        connection.execute(text(alter_statement))
                        print(f"Added column '{col_name}' to 'autotag_configure' table.")
                    else:
                        print(f"Column '{col_name}' already exists in 'autotag_configure' table.")
                
                trans.commit()
                print("\nMigration completed successfully.")
            except Exception as e:
                print(f"An error occurred during migration, rolling back: {e}")
                trans.rollback()
                raise

    except Exception as e:
        print(f"An error occurred connecting to the database: {e}")

if __name__ == "__main__":
    run_migration() 