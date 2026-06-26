#!/usr/bin/env python3
"""
Simple script to add xrapper columns using existing database connection
"""

import logging
import os
import sys
from dotenv import load_dotenv

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Load environment variables from .env file
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

def add_xrapper_columns():
    """Add xdr_excel_json and datalayer_json columns to projects table"""
    try:
        logger.info("🔧 Adding xrapper columns to projects table...")
        
        from sqlalchemy import create_engine, text
        
        # Create engine
        engine = create_engine(DATABASE_URL)
        
        with engine.connect() as connection:
            # Check existing columns
            result = connection.execute(text("DESCRIBE projects"))
            existing_columns = [row[0] for row in result.fetchall()]
            logger.info(f"📋 Found {len(existing_columns)} existing columns")
            
            # Add xdr_excel_json column if it doesn't exist
            if 'xdr_excel_json' not in existing_columns:
                connection.execute(text("ALTER TABLE projects ADD COLUMN xdr_excel_json JSON"))
                connection.commit()
                logger.info(" Added xdr_excel_json column (JSON type)")
            else:
                logger.info("- xdr_excel_json column already exists")
            
            # Add datalayer_json column if it doesn't exist
            if 'datalayer_json' not in existing_columns:
                connection.execute(text("ALTER TABLE projects ADD COLUMN datalayer_json JSON"))
                connection.commit()
                logger.info("Added datalayer_json column (JSON type)")
            else:
                logger.info("- datalayer_json column already exists")
            
            # Final verification
            result = connection.execute(text("DESCRIBE projects"))
            final_columns = [row[0] for row in result.fetchall()]
            
            if 'xdr_excel_json' in final_columns and 'datalayer_json' in final_columns:
                logger.info("🎉 All xrapper columns are now available!")
                return True
            else:
                logger.error("❌ Some columns are missing")
                return False
                
    except Exception as e:
        logger.error(f"❌ Error adding columns: {str(e)}")
        return False

if __name__ == "__main__":
    success = add_xrapper_columns()
    if success:
        logger.info("\n Migration completed successfully!")
        logger.info("🚀 You can now use the xrapper API!")
    else:
        logger.error("\n❌ Migration failed!")


        
         