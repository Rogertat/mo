#!/usr/bin/env python3
"""Curl-style integration test for POST /api/autotag/adobe/trigger-implementation."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(BACKEND_ROOT / ".env")
except Exception:
    pass


def curl_json(
    method: str,
    url: str,
    *,
    token: str | None = None,
    body: dict | None = None,
    timeout_sec: int = 120,
) -> tuple[int, dict | str]:
    args = [
        "curl.exe",
        "-sS",
        "--max-time",
        str(timeout_sec),
        "-w",
        "\nHTTP_STATUS:%{http_code}",
        "-X",
        method,
        url,
    ]
    args.extend(["-H", "Content-Type: application/json"])
    if token:
        args.extend(["-H", f"Authorization: Bearer {token}"])
    if body is not None:
        args.extend(["-d", json.dumps(body)])
    print(f"\n### curl {method} {url}")
    if body is not None:
        print("body:", json.dumps(body, indent=2))
    out = subprocess.check_output(args, text=True, stderr=subprocess.STDOUT)
    if "HTTP_STATUS:" in out:
        payload, status_line = out.rsplit("HTTP_STATUS:", 1)
        status = int(status_line.strip())
    else:
        payload, status = out, 0
    payload = payload.strip()
    print("status:", status)
    try:
        data = json.loads(payload) if payload else {}
        print(json.dumps(data, indent=2)[:12000])
        return status, data
    except json.JSONDecodeError:
        print(payload[:4000])
        return status, payload


def poll_implementation(
    base_url: str,
    token: str,
    implementation_id: str,
    *,
    max_wait_sec: int = 600,
    interval_sec: int = 5,
) -> tuple[int, dict | str]:
    deadline = time.time() + max_wait_sec
    last_status = 0
    last_data: dict | str = {}
    while time.time() < deadline:
        last_status, last_data = curl_json(
            "GET",
            f"{base_url.rstrip('/')}/api/autotag/implementation-status/{implementation_id}",
            token=token,
            timeout_sec=30,
        )
        if last_status != 200 or not isinstance(last_data, dict):
            time.sleep(interval_sec)
            continue
        status = str(last_data.get("status") or "").lower()
        current_step = last_data.get("current_step")
        total_steps = last_data.get("total_steps")
        print(f"poll: status={status} step={current_step}/{total_steps}")
        if status in {"completed", "failed", "error"}:
            return last_status, last_data
        time.sleep(interval_sec)
    return last_status, last_data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("API_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--email", default=os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com"))
    parser.add_argument("--password", default=os.getenv("DEFAULT_ADMIN_PASSWORD", "Xera@123"))
    parser.add_argument("--config-id", type=int, default=23)
    parser.add_argument("--project-id", type=int, default=277)
    parser.add_argument("--scenario-id", default="button_click_tracking")
    parser.add_argument("--issue-type", default="Button / CTA")
    parser.add_argument("--publish-environment", default="development")
    parser.add_argument("--max-wait-sec", type=int, default=600)
    parser.add_argument("--no-poll", action="store_true")
    args = parser.parse_args()

    login_status, login_data = curl_json(
        "POST",
        f"{args.base_url.rstrip('/')}/api/login",
        body={"email": args.email, "password": args.password},
    )
    if login_status != 200 or not isinstance(login_data, dict):
        print("Login failed.")
        return 1
    token = str(login_data.get("access_token") or "").strip()
    if not token:
        print("Login response missing access_token.")
        return 1

    trigger_body = {
        "config_id": args.config_id,
        "project_id": args.project_id,
        "audit_type": "launch",
        "issue_types": [args.issue_type],
        "categories": [args.issue_type],
        "scenario_ids": [args.scenario_id],
        "deploy_all_goals": False,
        "row_keys": [],
        "heal_rows": [
            {
                "scenario_id": args.scenario_id,
                "category": args.issue_type,
                "scenario_title": "Button click tracking",
            }
        ],
        "auto_verify": False,
        "publish_environment": args.publish_environment,
    }
    trigger_status, trigger_data = curl_json(
        "POST",
        f"{args.base_url.rstrip('/')}/api/autotag/adobe/trigger-implementation",
        token=token,
        body=trigger_body,
        timeout_sec=120,
    )
    if trigger_status != 200 or not isinstance(trigger_data, dict):
        print("Trigger failed.")
        return 1

    implementation_id = str(trigger_data.get("implementation_id") or "").strip()
    if not implementation_id:
        print("Trigger response missing implementation_id.")
        return 1
    print("implementation_id:", implementation_id)

    if args.no_poll:
        return 0

    poll_status, poll_data = poll_implementation(
        args.base_url,
        token,
        implementation_id,
        max_wait_sec=args.max_wait_sec,
    )
    if poll_status != 200 or not isinstance(poll_data, dict):
        print("Polling failed.")
        return 1
    final_status = str(poll_data.get("status") or "").lower()
    if final_status != "completed":
        print("Implementation did not complete successfully:", final_status)
        print(json.dumps(poll_data, indent=2)[:12000])
        return 1
    print("Adobe heal deploy completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
