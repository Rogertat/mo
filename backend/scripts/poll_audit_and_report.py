#!/usr/bin/env python3
"""Poll analytics-presence audit and print scenario results."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path


CURL_EXE = "curl.exe"

BACKEND_ROOT = Path(__file__).resolve().parents[1]
try:
    from dotenv import load_dotenv
    load_dotenv(BACKEND_ROOT / ".env")
except Exception:
    pass

base = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
email = os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com")
password = (os.getenv("DEFAULT_ADMIN_PASSWORD") or "").strip()
if not password:
    raise SystemExit("DEFAULT_ADMIN_PASSWORD is required")
session = sys.argv[1]
audit_id = sys.argv[2]
max_wait = int(sys.argv[3]) if len(sys.argv) > 3 else 600

login = subprocess.check_output(
    [CURL_EXE, "-sS", "-X", "POST", f"{base}/api/login", "-H", "Content-Type: application/json", "-d", json.dumps({"email": email, "password": password})],
    text=True, encoding="utf-8", errors="replace",
)
token = json.loads(login)["access_token"]

deadline = time.time() + max_wait
data: dict = {}
while time.time() < deadline:
    out = subprocess.check_output(
        [CURL_EXE, "-sS", f"{base}/api/analytics-presence-audit/{session}", "-H", f"Authorization: Bearer {token}"],
        text=True, encoding="utf-8", errors="replace",
    )
    data = json.loads(out)
    status = str(data.get("overall_status") or data.get("status") or "").upper()
    print(
        f"audit poll: {status} score={data.get('health_score')} "
        f"passed={data.get('passed_scenarios')} failed={data.get('failed_scenarios')}",
        flush=True,
    )
    if status in {"COMPLETED", "FAILED", "CANCELLED"}:
        break
    time.sleep(15)

sc_out = subprocess.check_output(
    [CURL_EXE, "-sS", f"{base}/api/analytics-presence-audit/{audit_id}/scenarios", "-H", f"Authorization: Bearer {token}"],
    text=True, encoding="utf-8", errors="replace",
)
scenarios = json.loads(sc_out)

print(f"\n=== Audit {audit_id} summary ===")
print(f"health_score: {data.get('health_score')}")
print(f"passed: {data.get('passed_scenarios')}  failed: {data.get('failed_scenarios')}  warnings: {data.get('warning_scenarios')}")
print("\nScenario status:")
for s in scenarios:
    st = s.get("status")
    sid = s.get("scenario_id")
    title = s.get("scenario_title")
    if st in ("FAIL", "WARN"):
        print(f"  [{st}] {sid} — {title}")
    else:
        print(f"  [{st}] {sid}")

fails = [s for s in scenarios if s.get("status") in ("FAIL", "WARN")]
raise SystemExit(0 if not fails else 1)
