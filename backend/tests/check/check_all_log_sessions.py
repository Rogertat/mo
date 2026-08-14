#!/usr/bin/env python3
"""
Check all audit session IDs in the logs table
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from database import create_connection_string, create_engine
from sqlmodel import text

def check_all_log_sessions():
    """Check all audit session IDs in the logs table"""
    try:
        engine = create_engine(create_connection_string())
        
        with engine.connect() as conn:
            # Get all unique session IDs from logs
            result = conn.execute(text("""
                SELECT DISTINCT audit_session_id, COUNT(*) as log_count
                FROM audit_session_logs 
                GROUP BY audit_session_id
                ORDER BY log_count DESC
            """))
            
            sessions = result.fetchall()
            print(f"Found {len(sessions)} unique audit sessions in logs:")
            
            for session in sessions:
                print(f"  {session[0]} - {session[1]} logs")
                
            # Get all unique session IDs from audits
            result = conn.execute(text("""
                SELECT DISTINCT audit_session_id, COUNT(*) as audit_count
                FROM analytics_presence_audits 
                GROUP BY audit_session_id
                ORDER BY audit_count DESC
            """))
            
            audit_sessions = result.fetchall()
            print(f"\nFound {len(audit_sessions)} unique audit sessions in audits table:")
            
            for session in audit_sessions:
                print(f"  {session[0]} - {session[1]} audits")
                        
    except Exception as e:
        print(f"Error checking sessions: {e}")

if __name__ == "__main__":
    check_all_log_sessions()
