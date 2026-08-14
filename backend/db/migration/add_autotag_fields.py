"""Add new fields to autotag table

This migration adds new fields to the autotag table:
- is_active (boolean, default True)
- analytics_extension_id (string, nullable)
- plugins_extension_id (string, nullable)
- datalayer_extension_id (string, nullable)
- status (string, default 'pending')
- progress (integer, default 0)
- data_elements_created (boolean, default False)
- rules_created (boolean, default False)
- logs (text, nullable)
- report_suites (text, nullable)
- bearer_token (string, nullable)
- client_id (string, nullable)
- org_id (string, nullable)
"""

from sqlalchemy import create_engine, MetaData, Table, Column, Boolean, String, Integer, Text
from sqlalchemy.sql import text
import os

def run_migration():
    # Get database URL from environment variable or use default
    database_url = os.getenv('DATABASE_URL', 'sqlite:///./analytics.db')
    
    # Create engine
    engine = create_engine(database_url)
    
    # Create MetaData instance
    metadata = MetaData()
    
    # Reflect existing table
    autotag = Table('autotag', metadata, autoload_with=engine)
    
    # Add new columns
    with engine.begin() as connection:
        # Add is_active column if it doesn't exist
        if 'is_active' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN is_active BOOLEAN DEFAULT TRUE
            """))
            print("Added is_active column to autotag table")
        
        # Add analytics_extension_id column if it doesn't exist
        if 'analytics_extension_id' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN analytics_extension_id VARCHAR(255)
            """))
            print("Added analytics_extension_id column to autotag table")
        
        # Add plugins_extension_id column if it doesn't exist
        if 'plugins_extension_id' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN plugins_extension_id VARCHAR(255)
            """))
            print("Added plugins_extension_id column to autotag table")
        
        # Add datalayer_extension_id column if it doesn't exist
        if 'datalayer_extension_id' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN datalayer_extension_id VARCHAR(255)
            """))
            print("Added datalayer_extension_id column to autotag table")
        
        # Add status column if it doesn't exist
        if 'status' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN status VARCHAR(50) DEFAULT 'pending'
            """))
            print("Added status column to autotag table")
        
        # Add progress column if it doesn't exist
        if 'progress' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN progress INTEGER DEFAULT 0
            """))
            print("Added progress column to autotag table")
        
        # Add data_elements_created column if it doesn't exist
        if 'data_elements_created' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN data_elements_created BOOLEAN DEFAULT FALSE
            """))
            print("Added data_elements_created column to autotag table")
        
        # Add rules_created column if it doesn't exist
        if 'rules_created' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN rules_created BOOLEAN DEFAULT FALSE
            """))
            print("Added rules_created column to autotag table")
        
        # Add logs column if it doesn't exist
        if 'logs' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN logs TEXT
            """))
            print("Added logs column to autotag table")
        
        # Add report_suites column if it doesn't exist
        if 'report_suites' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN report_suites TEXT
            """))
            print("Added report_suites column to autotag table")
        
        # Add bearer_token column if it doesn't exist
        if 'bearer_token' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN bearer_token VARCHAR(2000)
            """))
            print("Added bearer_token column to autotag table")
        
        # Add client_id column if it doesn't exist
        if 'client_id' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN client_id VARCHAR(255)
            """))
            print("Added client_id column to autotag table")
        
        # Add org_id column if it doesn't exist
        if 'org_id' not in autotag.columns:
            connection.execute(text("""
                ALTER TABLE autotag
                ADD COLUMN org_id VARCHAR(255)
            """))
            print("Added org_id column to autotag table")

if __name__ == "__main__":
    run_migration()
