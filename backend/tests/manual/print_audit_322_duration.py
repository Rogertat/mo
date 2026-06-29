import sys
import os

backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from database import get_db_session
from sqlalchemy import text

try:
    with get_db_session() as session:
        session_id = "audit_3b47e687-3a45-46eb-8c8c-a1864aca4683"
        
        logs = session.execute(text("""
            SELECT id, level, message, created_date 
            FROM audit_session_logs 
            WHERE audit_session_id = :session_id
            ORDER BY id ASC
        """), {"session_id": session_id}).fetchall()
        
        print(f"Audit Session: {session_id}")
        print(f"Total Log Entries: {len(logs)}")
        print("\n--- TIMELINE ANALYSIS ---")
        
        import datetime
        prev_time = None
        for r in logs:
            curr_time = r[3]
            diff_str = ""
            if prev_time:
                diff = curr_time - prev_time
                if diff.total_seconds() > 1.0:
                    diff_str = f" (+{diff.total_seconds():.1f}s)"
            print(f"[{curr_time.strftime('%M:%S')}]{diff_str} [{r[1]}] {r[2][:90]}")
            prev_time = curr_time
            
except Exception as e:
    import traceback
    traceback.print_exc()
