import sys
import os

backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from database import get_db_session
from sqlalchemy import text

try:
    with get_db_session() as session:
        # Get all audits created today
        rows = session.execute(text("""
            SELECT id, audit_session_id, overall_status, created_date 
            FROM analytics_presence_audits 
            ORDER BY id DESC
            LIMIT 10
        """)).fetchall()
        print(f"Latest 10 audits in database:")
        for r in rows:
            print(f"ID: {r[0]} | Session ID: {r[1]} | Status: {r[2]} | Created: {r[3]}")
except Exception as e:
    import traceback
    traceback.print_exc()
