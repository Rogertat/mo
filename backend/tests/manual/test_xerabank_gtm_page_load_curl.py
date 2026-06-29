#!/usr/bin/env python3
"""E2E curl test: Xerabank GTM audit with page_load-only interaction scope."""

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

from services.audit_interaction_scope import (
    is_click_tracking_scenario_id,
    is_scroll_tracking_scenario_id,
)

BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
EMAIL = os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com")
PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD", "Xera@123")
DOMAIN = "xerabank.xerago.com"
AUDIT_URL = f"https://{DOMAIN}/"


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
        "title": "Xerabank GTM PageLoad Test",
        "project_name": "Xerabank GTM PageLoad Test",
        "project_domain_url": DOMAIN,
        "project_analytics_tool": "Google Tag Manager",
        "tag_management_type": "Manual",
        "is_active": True,
    }
    status, project = curl_json("POST", f"{BASE_URL}/api/projects", token=token, body=project_body)
    if status not in (200, 201):
        print("CREATE PROJECT FAILED", status, project)
        return 1
    project_id = project.get("id")
    print(f"Created project id={project_id}")

    audit_body = {
        "project_id": project_id,
        "url": AUDIT_URL,
        "audit_depth": "single",
        "audit_type": "gtm",
        "interaction_scope": ["page_load"],
        "show_infrastructure_issues": True,
        "enable_proxy_rotation": False,
        "max_concurrent": 1,
    }
    print("Starting GTM audit (page_load only)...")
    status, run = curl_json(
        "POST",
        f"{BASE_URL}/api/analytics-presence-audit/run",
        token=token,
        body=audit_body,
        timeout=60,
    )
    if status != 200:
        print("AUDIT START FAILED", status, run)
        return 1

    audit_id = run.get("audit_id")
    session_id = run.get("audit_session_id")
    print(f"Audit started audit_id={audit_id} session={session_id}")

    deadline = time.time() + 300
    audit_row = {}
    while time.time() < deadline:
        status, audit_row = curl_json(
            "GET",
            f"{BASE_URL}/api/analytics-presence-audit/by-id/{audit_id}",
            token=token,
        )
        if status != 200:
            print("POLL FAILED", status, audit_row)
            return 1
        overall = str(audit_row.get("overall_status") or "").upper()
        print(f"  status={overall} health={audit_row.get('health_score')} scenarios={audit_row.get('total_scenarios')}")
        if overall in {"COMPLETED", "WARN", "FAIL", "PASS"}:
            break
        time.sleep(5)
    else:
        print("TIMEOUT waiting for audit")
        return 1

    status, scenarios = curl_json(
        "GET",
        f"{BASE_URL}/api/analytics-presence-audit/{audit_id}/scenarios",
        token=token,
    )
    if status != 200:
        print("SCENARIOS FETCH FAILED", status, scenarios)
        return 1

    scenario_ids = [s.get("scenario_id") for s in scenarios]
    click_rows = [sid for sid in scenario_ids if is_click_tracking_scenario_id(str(sid or ""))]
    scroll_rows = [sid for sid in scenario_ids if is_scroll_tracking_scenario_id(str(sid or ""))]

    print("\n=== RESULT ===")
    print(f"Project ID: {project_id}")
    print(f"Audit ID: {audit_id}")
    print(f"Session: {session_id}")
    print(f"Health: {audit_row.get('health_score')}%")
    print(f"Total scenarios: {len(scenario_ids)}")
    print(f"Scenario IDs: {scenario_ids}")
    print(f"Click/CTA rows: {click_rows or 'NONE (expected)'}")
    print(f"Scroll rows: {scroll_rows or 'NONE (expected)'}")

    ok = not click_rows and not scroll_rows
    if ok:
        print("\nPASS: No click/scroll scenario rows for page_load-only GTM audit.")
        return 0
    print("\nFAIL: Unexpected click/scroll rows present.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
