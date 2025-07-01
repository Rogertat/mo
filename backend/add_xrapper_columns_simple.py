#!/usr/bin/env python3
"""
Simple script to add xrapper columns using existing database connection
"""

from database import engine
from sqlalchemy import text

def add_xrapper_columns():
    """Add xdr_excel_json and datalayer_json columns to projects table"""
    try:
        print("🔧 Adding xrapper columns to projects table...")
        
        with engine.connect() as connection:
            # Check existing columns
            result = connection.execute(text("DESCRIBE projects"))
            existing_columns = [row[0] for row in result.fetchall()]
            print(f"📋 Found {len(existing_columns)} existing columns")
            
            # Add xdr_excel_json column if it doesn't exist
            if 'xdr_excel_json' not in existing_columns:
                connection.execute(text("ALTER TABLE projects ADD COLUMN xdr_excel_json JSON NULL"))
                connection.commit()
                print("✅ Added xdr_excel_json column (JSON type)")
            else:
                print("- xdr_excel_json column already exists")
            
            # Add datalayer_json column if it doesn't exist
            if 'datalayer_json' not in existing_columns:
                connection.execute(text("ALTER TABLE projects ADD COLUMN datalayer_json JSON NULL"))
                connection.commit()
                print("✅ Added datalayer_json column (JSON type)")
            else:
                print("- datalayer_json column already exists")
            
            # Verify columns were added
            result = connection.execute(text("DESCRIBE projects"))
            final_columns = [row[0] for row in result.fetchall()]
            
            if 'xdr_excel_json' in final_columns and 'datalayer_json' in final_columns:
                print("🎉 All xrapper columns are now available!")
                return True
            else:
                print("❌ Some columns are missing")
                return False
                
    except Exception as e:
        print(f"❌ Error adding columns: {str(e)}")
        return False

if __name__ == "__main__":
    success = add_xrapper_columns()
    if success:
        print("\n✅ Migration completed successfully!")
        print("🚀 You can now use the xrapper API!")
    else:
        print("\n❌ Migration failed!") 