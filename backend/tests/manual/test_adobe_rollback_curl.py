#!/usr/bin/env python3
"""Curl-style integration test for POST /api/autotag/adobe/rollback."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(BACKEND_ROOT / ".env")
except Exception:
    pass

from sqlmodel import Session, select

from database import engine
from models import AutotagConfigureDB
from services.launch_auto_heal.core.history import (
    load_adobe_manifest_from_config,
    materialize_adobe_heal_manifest_from_completion,
)


def curl_json(
    method: str,
    url: str,
    *,
    token: str | None = None,
    body: dict | None = None,
) -> tuple[int, dict | str]:
    args = ["curl.exe", "-sS", "-w", "\nHTTP_STATUS:%{http_code}", "-X", method, url]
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


def discover_candidate(project_id: int | None) -> dict | None:
    with Session(engine) as db:
        query = select(AutotagConfigureDB).order_by(AutotagConfigureDB.updated_at.desc())
        configs = db.exec(query).all()
        for cfg in configs:
            if project_id is not None and cfg.project_id != project_id:
                continue
            try:
                schema = json.loads(cfg.auto_tag_schema_details or "{}")
            except json.JSONDecodeError:
                schema = {}
            for item in schema.get("adobe_heal_history") or []:
                impl_id = str((item or {}).get("implementation_id") or "").strip()
                manifest = (item or {}).get("heal_manifest")
                if not impl_id or not isinstance(manifest, dict):
                    continue
                if manifest.get("rolled_back"):
                    continue
                return {
                    "project_id": cfg.project_id,
                    "config_id": cfg.id,
                    "implementation_id": impl_id,
                    "source": "adobe_heal_history",
                    "created_rules": len((manifest.get("created") or {}).get("rules") or []),
                    "created_data_elements": len(
                        (manifest.get("created") or {}).get("data_elements") or []
                    ),
                }
            impl_col = str(cfg.implementation_id or "").strip()
            if impl_col.startswith("adobe_impl_"):
                manifest = materialize_adobe_heal_manifest_from_completion(cfg, impl_col)
                if manifest and not manifest.get("rolled_back"):
                    created = manifest.get("created") or {}
                    return {
                        "project_id": cfg.project_id,
                        "config_id": cfg.id,
                        "implementation_id": impl_col,
                        "source": "completion_details",
                        "created_rules": len(created.get("rules") or []),
                        "created_data_elements": len(created.get("data_elements") or []),
                    }
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("API_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--email", default=os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com"))
    parser.add_argument("--password", default=os.getenv("DEFAULT_ADMIN_PASSWORD", "Xera@123"))
    parser.add_argument("--project-id", type=int, default=None)
    parser.add_argument("--config-id", type=int, default=None)
    parser.add_argument("--implementation-id", default=None)
    parser.add_argument("--include-base", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Only print candidate; do not call rollback")
    args = parser.parse_args()

    if args.config_id and args.implementation_id and args.project_id:
        candidate = {
            "project_id": args.project_id,
            "config_id": args.config_id,
            "implementation_id": args.implementation_id,
            "source": "cli",
        }
    else:
        candidate = discover_candidate(args.project_id)
        if not candidate:
            print("No active Adobe heal rollback candidate found in DB.")
            return 1

    print("Rollback candidate:", json.dumps(candidate, indent=2))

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

    rollback_body = {
        "project_id": int(candidate["project_id"]),
        "config_id": int(candidate["config_id"]),
        "implementation_id": str(candidate["implementation_id"]),
        "include_base": bool(args.include_base),
    }
    if args.dry_run:
        print("\nDry run only — rollback request not sent.")
        return 0

    rollback_status, rollback_data = curl_json(
        "POST",
        f"{args.base_url.rstrip('/')}/api/autotag/adobe/rollback",
        token=token,
        body=rollback_body,
    )

    if rollback_status == 200 and isinstance(rollback_data, dict):
        status = rollback_data.get("adobe_rollback_status") or rollback_data.get("status")
        if status == "completed":
            print("\nRollback API test: PASS")
            return 0
        print("\nRollback API returned 200 but status is not completed.")
        return 1

    if rollback_status == 400 and isinstance(rollback_data, dict):
        detail = str(rollback_data.get("detail") or "")
        if "already rolled back" in detail.lower():
            print("\nRollback API test: PASS (already rolled back)")
            return 0

    print(f"\nRollback API test: FAIL (HTTP {rollback_status})")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
