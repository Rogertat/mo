import sys
import os

backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from database import get_db_session
from sqlalchemy import text

try:
    with get_db_session() as session:
        # Get the latest audit
        row = session.execute(text("SELECT id, audit_session_id, created_date FROM analytics_presence_audits ORDER BY id DESC LIMIT 1")).fetchone()
        if not row:
            print("No audits found")
            sys.exit(0)
            
        audit_id, session_id, audit_created = row
        print(f"Latest Audit ID: {audit_id}")
        print(f"Session ID: {session_id}")
        print(f"Audit Created Date in DB (naive): {audit_created}")
        
        # Get a sample of the logs for this audit session
        logs = session.execute(text("""
            SELECT id, message, created_date 
            FROM audit_session_logs 
            WHERE audit_session_id = :session_id
            ORDER BY id ASC
        """), {"session_id": session_id}).fetchall()
        
        print(f"\nTotal log rows: {len(logs)}")
        if logs:
            print("\nFirst log entry:")
            print(f"  Message: {logs[0][1]}")
            print(f"  Created Date in DB (naive): {logs[0][2]}")
            
            print("\nLast log entry:")
            print(f"  Message: {logs[-1][1]}")
            print(f"  Created Date in DB (naive): {logs[-1][2]}")
            
except Exception as e:
    import traceback
    traceback.print_exc()
