#!/usr/bin/env python3
"""
Check database tables and data
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from database import create_connection_string, create_engine
from sqlmodel import text

def check_tables():
    """Check if tables exist and have data"""
    try:
        engine = create_engine(create_connection_string())
        
        with engine.connect() as conn:
            # Check audit_session_logs table
            print("Checking audit_session_logs table...")
            result = conn.execute(text("""
                SELECT COUNT(*) as count 
                FROM information_schema.tables 
                WHERE table_schema = DATABASE() 
                AND table_name = 'audit_session_logs'
            """))
            
            table_exists = result.fetchone()[0] > 0
            print(f"   Table exists: {table_exists}")
            
            if table_exists:
                # Check data in table
                result = conn.execute(text("SELECT COUNT(*) as count FROM audit_session_logs"))
                count = result.fetchone()[0]
                print(f"   Records in table: {count}")
                
                if count > 0:
                    # Show recent records
                    result = conn.execute(text("""
                        SELECT audit_session_id, level, message, created_date 
                        FROM audit_session_logs 
                        ORDER BY created_date DESC 
                        LIMIT 5
                    """))
                    
                    print("   Recent records:")
                    for row in result:
                        print(f"     {row[3]} [{row[1]}] {row[2]}")
            
            # Check analytics_presence_audits table
            print("\nChecking analytics_presence_audits table...")
            result = conn.execute(text("""
                SELECT COUNT(*) as count 
                FROM information_schema.tables 
                WHERE table_schema = DATABASE() 
                AND table_name = 'analytics_presence_audits'
            """))
            
            table_exists = result.fetchone()[0] > 0
            print(f"   Table exists: {table_exists}")
            
            if table_exists:
                result = conn.execute(text("SELECT COUNT(*) as count FROM analytics_presence_audits"))
                count = result.fetchone()[0]
                print(f"   Records in table: {count}")
                
                if count > 0:
                    # Show recent audit session IDs
                    result = conn.execute(text("""
                        SELECT audit_session_id, url, created_date 
                        FROM analytics_presence_audits 
                        ORDER BY created_date DESC 
                        LIMIT 5
                    """))
                    
                    print("   Recent audit sessions:")
                    for row in result:
                        print(f"     {row[2]} - {row[0]} - {row[1]}")
                        
    except Exception as e:
        print(f"Error checking database: {e}")

if __name__ == "__main__":
    check_tables()
