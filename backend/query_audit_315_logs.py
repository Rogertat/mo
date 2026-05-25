import sys
import os

# Add backend directory to sys.path so we can import database and models
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from database import get_db_session
from sqlalchemy import text

try:
    with get_db_session() as session:
        # Get the latest audit session ID, ID and overall_status
        row = session.execute(text("SELECT id, audit_session_id, overall_status FROM analytics_presence_audits ORDER BY id DESC LIMIT 1")).fetchone()
        if not row:
            print("No audits found in analytics_presence_audits")
            sys.exit(1)
        
        audit_id, session_id, overall_status = row
        print("Audit ID:", audit_id)
        print("Session ID:", session_id)
        print("Overall status:", overall_status)
        
        # Get last 40 log entries for this session
        logs = session.execute(text("""
            SELECT id, level, message, created_date 
            FROM audit_session_logs 
            WHERE audit_session_id = :session_id
            ORDER BY id ASC
        """), {"session_id": session_id}).fetchall()
        
        print(f"\nTotal log rows: {len(logs)}")
        print("--- LAST 45 LOG ENTRIES ---")
        for r in logs[-45:]:
            print(f"[{r[3].strftime('%H:%M:%S')}] [{r[1]}] {r[2]}")
            
except Exception as e:
    import traceback
    print("Error querying database:")
    traceback.print_exc()
