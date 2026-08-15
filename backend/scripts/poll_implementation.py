#!/usr/bin/env python3
import json, subprocess, sys, time, os
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
try:
    from dotenv import load_dotenv
    load_dotenv(BACKEND_ROOT / ".env")
except Exception:
    pass

base = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
impl = sys.argv[1] if len(sys.argv) > 1 else ""
email = os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com")
password = (os.getenv("DEFAULT_ADMIN_PASSWORD") or "").strip()
if not password:
    raise SystemExit("DEFAULT_ADMIN_PASSWORD is required")
max_wait = int(sys.argv[2]) if len(sys.argv) > 2 else 900

login = subprocess.check_output(
    ["curl.exe", "-sS", "-X", "POST", f"{base}/api/login", "-H", "Content-Type: application/json", "-d", json.dumps({"email": email, "password": password})],
    text=True, encoding="utf-8", errors="replace",
)
token = json.loads(login)["access_token"]
deadline = time.time() + max_wait
while time.time() < deadline:
    out = subprocess.check_output(
        ["curl.exe", "-sS", f"{base}/api/autotag/implementation-status/{impl}", "-H", f"Authorization: Bearer {token}"],
        text=True, encoding="utf-8", errors="replace",
    )
    data = json.loads(out)
    status = str(data.get("status") or "").lower()
    print(f"poll: {status} step={data.get('current_step')}/{data.get('total_steps')}", flush=True)
    if status in {"completed", "failed", "error"}:
        print(json.dumps({k: data.get(k) for k in ["status", "error_details", "completed_at"]}, indent=2))
        raise SystemExit(0 if status == "completed" else 1)
    time.sleep(8)
print("timeout")
raise SystemExit(1)
