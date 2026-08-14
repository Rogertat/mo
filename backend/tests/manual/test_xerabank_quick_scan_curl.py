#!/usr/bin/env python3
"""E2E curl test: quick analytics scan for xerabank.xerago.com."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(BACKEND_ROOT / ".env")
except Exception:
    pass

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com")
PASSWORD = (os.getenv("DEFAULT_ADMIN_PASSWORD") or "").strip()
DOMAIN = "xerabank.xerago.com"
SCAN_URL = f"https://{DOMAIN}/"
POLL_INTERVAL_S = 2
MAX_WAIT_S = 180


def curl_json(method: str, url: str, *, token: str | None = None, body: dict | None = None, timeout: int = 120):
    args = [
        "curl.exe",
        "-sS",
        "--max-time",
        str(timeout),
        "-w",
        "\nHTTP_STATUS:%{http_code}",
        "-X",
        method,
        url,
        "-H",
        "Content-Type: application/json",
    ]
    if token:
        args.extend(["-H", f"Authorization: Bearer {token}"])
    if body is not None:
        args.extend(["-d", json.dumps(body)])
    out = subprocess.check_output(args, text=True, encoding="utf-8", errors="replace")
    payload, status_line = out.rsplit("HTTP_STATUS:", 1)
    status = int(status_line.strip())
    data = json.loads(payload.strip()) if payload.strip() else {}
    return status, data


def main() -> int:
    print(f"API: {BASE_URL}")
    print(f"Target: {SCAN_URL}")
    print(f"Login as {EMAIL}")

    status, login = curl_json("POST", f"{BASE_URL}/api/login", body={"email": EMAIL, "password": PASSWORD})
    if status != 200:
        print("LOGIN FAILED", status, login)
        return 1
    token = login.get("access_token")
    if not token:
        print("LOGIN missing token", login)
        return 1
    print("Login OK")

    project_body = {
        "title": "Xerabank Quick Scan Curl Test",
        "project_name": "Xerabank Quick Scan Curl Test",
        "project_domain_url": DOMAIN,
        "project_platform": "Web",
        "project_type": "Web",
        "is_active": True,
    }
    status, project = curl_json("POST", f"{BASE_URL}/api/projects", token=token, body=project_body)
    if status not in (200, 201):
        print("CREATE PROJECT FAILED", status, project)
        return 1
    project_id = project.get("id")
    print(f"Created project id={project_id}")

    scan_body = {"project_id": project_id, "url": SCAN_URL}
    print("Starting quick analytics scan...")
    status, start = curl_json("POST", f"{BASE_URL}/api/quick-analytics-scan", token=token, body=scan_body)
    if status not in (200, 201):
        print("START SCAN FAILED", status, start)
        return 1
    session_id = start.get("scan_session_id")
    if not session_id:
        print("START SCAN missing session id", start)
        return 1
    print(f"Scan session id={session_id}")

    deadline = time.time() + MAX_WAIT_S
    last_progress = -1
    while time.time() < deadline:
        status, poll = curl_json(
            "GET",
            f"{BASE_URL}/api/quick-analytics-scan/{session_id}/status",
            token=token,
            timeout=30,
        )
        if status != 200:
            print("STATUS POLL FAILED", status, poll)
            time.sleep(POLL_INTERVAL_S)
            continue

        scan_status = poll.get("status")
        progress = poll.get("progress_percentage", 0)
        activity = poll.get("current_activity", "")
        if progress != last_progress:
            print(f"  [{progress:3d}%] {scan_status} — {activity}")
            last_progress = progress

        if scan_status == "COMPLETED":
            break
        if scan_status == "FAILED":
            print("SCAN FAILED", poll.get("error") or poll)
            return 1
        time.sleep(POLL_INTERVAL_S)
    else:
        print(f"TIMEOUT after {MAX_WAIT_S}s")
        return 1

    status, results = curl_json(
        "GET",
        f"{BASE_URL}/api/quick-analytics-scan/{session_id}/results",
        token=token,
        timeout=30,
    )
    if status != 200:
        print("RESULTS FAILED", status, results)
        return 1

    summary = {
        "url": results.get("url"),
        "success": results.get("success"),
        "from_cache": results.get("from_cache"),
        "duration": results.get("scan_duration_formatted"),
        "gtm_detected": results.get("gtm_detected"),
        "ga_detected": results.get("ga_detected"),
        "launch_container_detected": results.get("launch_container_detected"),
        "websdk_detected": results.get("websdk_detected"),
        "tealium_detected": results.get("tealium_detected"),
        "beacon_count": results.get("beacon_count"),
        "js_objects": results.get("js_objects"),
    }
    print("\n=== QUICK SCAN RESULTS ===")
    print(json.dumps(summary, indent=2))

    any_tool = any(
        [
            summary["gtm_detected"],
            summary["ga_detected"],
            summary["launch_container_detected"],
            summary["websdk_detected"],
            summary["tealium_detected"],
            (summary["beacon_count"] or 0) > 0,
        ]
    )
    if any_tool:
        print("\nRESULT: Analytics detected on site.")
    else:
        print("\nRESULT: No analytics implementation detected (matches UI message).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
