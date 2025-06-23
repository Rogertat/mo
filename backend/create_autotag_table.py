#!/usr/bin/env python3

"""Script to ensure autotag table is created in the database"""

from models import AutotagDB
from database import create_db_and_tables, test_connection, engine
from sqlmodel import text, SQLModel

def check_and_create_autotag_table():
    """Check if autotag table exists and create it if needed"""
    
    print("🔍 Checking AutotagDB model...")
    print(f"✅ Model table name: {AutotagDB.__tablename__}")
    
    # Test database connection
    if not test_connection():
        print("❌ Database connection failed")
        return False
    
    try:
        with engine.connect() as conn:
            # Check if autotag table exists
            result = conn.execute(text("SHOW TABLES LIKE 'autotag'"))
            autotag_exists = result.fetchone()
            
            if autotag_exists:
                print("✅ Autotag table already exists!")
                
                # Show table structure
                result = conn.execute(text("DESCRIBE autotag"))
                columns = result.fetchall()
                print("📊 Autotag table structure:")
                for col in columns:
                    print(f"   - {col[0]} ({col[1]})")
                    
                return True
            else:
                print("❌ Autotag table not found. Creating...")
                
                # Create all tables (including autotag)
                SQLModel.metadata.create_all(engine)
                print("✅ Tables created successfully!")
                
                # Verify autotag table was created
                result = conn.execute(text("SHOW TABLES LIKE 'autotag'"))
                autotag_exists = result.fetchone()
                
                if autotag_exists:
                    print("✅ Autotag table created successfully!")
                    
                    # Show new table structure
                    result = conn.execute(text("DESCRIBE autotag"))
                    columns = result.fetchall()
                    print("📊 New autotag table structure:")
                    for col in columns:
                        print(f"   - {col[0]} ({col[1]})")
                        
                    return True
                else:
                    print("❌ Failed to create autotag table")
                    return False
                    
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = check_and_create_autotag_table()
    print(f"\n{'✅ Success!' if success else '❌ Failed!'}") 