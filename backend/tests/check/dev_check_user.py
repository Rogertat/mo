"""
Dev helper: check whether a given user exists in the DB.

Usage (Windows):
  venv\\Scripts\\python.exe scripts\\dev_check_user.py tkadmin@xerago.com
"""

import sys
from pathlib import Path

# Ensure backend root is on sys.path when running from scripts/
BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlmodel import select

from database import get_db
from models import UserDB


def main() -> int:
    email = sys.argv[1] if len(sys.argv) > 1 else "tkadmin@xerago.com"
    db = next(get_db())
    user = db.exec(select(UserDB).where(UserDB.email == email)).first()
    print("FOUND" if user else "NOT_FOUND")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


