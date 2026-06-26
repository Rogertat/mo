import sys
import os

backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from database import get_db_session
from sqlalchemy import text

try:
    with get_db_session() as session:
        # Get logs for audit 319
        session_id = "audit_fc84ee23-3111-413e-8b9d-3cb693f0bf2b"
        logs = session.execute(text("""
            SELECT id, level, message, created_date 
            FROM audit_session_logs 
            WHERE audit_session_id = :session_id
            ORDER BY id ASC
        """), {"session_id": session_id}).fetchall()
        
        print(f"Total log rows for 319: {len(logs)}")
        for r in logs:
            print(f"[{r[3].strftime('%H:%M:%S')}] [{r[1]}] {r[2]}")
except Exception as e:
    import traceback
    traceback.print_exc()
