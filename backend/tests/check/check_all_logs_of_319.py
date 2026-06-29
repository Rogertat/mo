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
        
        # Count logs
        count = session.execute(text("SELECT COUNT(*) FROM audit_session_logs WHERE audit_session_id = :session_id"), {"session_id": session_id}).scalar()
        print(f"Total log rows for 319: {count}")
        
        # Get first 5
        firsts = session.execute(text("SELECT id, level, message, created_date FROM audit_session_logs WHERE audit_session_id = :session_id ORDER BY id ASC LIMIT 5"), {"session_id": session_id}).fetchall()
        print("\n--- FIRST 5 LOG ENTRIES ---")
        for r in firsts:
            print(f"[{r[0]}] [{r[3].strftime('%Y-%m-%d %H:%M:%S')}] [{r[1]}] {r[2]}")
            
        # Get last 5
        lasts = session.execute(text("SELECT id, level, message, created_date FROM audit_session_logs WHERE audit_session_id = :session_id ORDER BY id DESC LIMIT 5"), {"session_id": session_id}).fetchall()
        print("\n--- LAST 5 LOG ENTRIES ---")
        for r in reversed(lasts):
            print(f"[{r[0]}] [{r[3].strftime('%Y-%m-%d %H:%M:%S')}] [{r[1]}] {r[2]}")
            
except Exception as e:
    import traceback
    traceback.print_exc()
