#!/usr/bin/env python3
"""
Check logs for a specific audit session
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from database import create_connection_string, create_engine
from sqlmodel import text

def check_specific_logs():
    """Check logs for the most recent audit session"""
    try:
        engine = create_engine(create_connection_string())
        
        with engine.connect() as conn:
            # Get the most recent audit session ID
            result = conn.execute(text("""
                SELECT audit_session_id 
                FROM analytics_presence_audits 
                ORDER BY created_date DESC 
                LIMIT 1
            """))
            
            recent_session = result.fetchone()
            if recent_session:
                session_id = recent_session[0]
                print(f"Most recent audit session: {session_id}")
                
                # Check logs for this session
                result = conn.execute(text("""
                    SELECT level, message, created_date 
                    FROM audit_session_logs 
                    WHERE audit_session_id = :session_id
                    ORDER BY created_date DESC 
                    LIMIT 10
                """), {"session_id": session_id})
                
                logs = result.fetchall()
                print(f"Found {len(logs)} logs for this session:")
                
                for log in logs:
                    print(f"  [{log[2]}] {log[0]}: {log[1]}")
            else:
                print("No audit sessions found")
                        
    except Exception as e:
        print(f"Error checking logs: {e}")

if __name__ == "__main__":
    check_specific_logs()
