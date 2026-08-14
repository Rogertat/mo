#!/usr/bin/env python3
import json, subprocess, sys, os
from pathlib import Path
BACKEND_ROOT = Path(__file__).resolve().parents[1]
try:
    from dotenv import load_dotenv
    load_dotenv(BACKEND_ROOT / ".env")
except Exception:
    pass
base = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
impl = sys.argv[1]
password = (os.getenv("DEFAULT_ADMIN_PASSWORD") or "").strip()
if not password:
    raise SystemExit("DEFAULT_ADMIN_PASSWORD is required")
login = json.loads(subprocess.check_output(
    ["curl.exe", "-sS", "-X", "POST", f"{base}/api/login", "-H", "Content-Type: application/json",
     "-d", json.dumps({"email": os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com"),
                       "password": password})],
    text=True, encoding="utf-8"))
token = login["access_token"]
out = subprocess.check_output(
    ["curl.exe", "-sS", f"{base}/api/autotag/implementation-status/{impl}", "-H", f"Authorization: Bearer {token}"],
    text=True, encoding="utf-8", errors="replace")
data = json.loads(out)
print(json.dumps({k: data.get(k) for k in ["status", "current_step", "total_steps", "completed_at", "error_details"]}, indent=2))
for s in data.get("steps") or []:
    print(f"[{s.get('status')}] {s.get('id')}: {s.get('name')}")
    if s.get("id") == "library_build" and isinstance(s.get("result"), dict):
        print(json.dumps(s["result"], indent=2)[:2000])
