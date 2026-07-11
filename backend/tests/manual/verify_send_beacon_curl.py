"""
Generate a bearer token and curl the Send Beacon preview endpoint.

Usage (from backend/):
  python tests/manual/verify_send_beacon_curl.py
  python tests/manual/verify_send_beacon_curl.py --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlmodel import select

from database import get_db
from middleware.jwt_auth import create_access_token
from models import UserDB

SAMPLE_PAYLOAD = {
    "project_data": {
        "goals": [
            {
                "goal_name": "Conversion",
                "kpi_categories": [
                    {
                        "kpi_category_name": "Form",
                        "kpis": [
                            {
                                "kpi_name": "Form KPI",
                                "metrics": [
                                    {
                                        "metric_name": "CTA Click",
                                        "events": [
                                            {
                                                "event_name": "event5",
                                                "event_id": "event5",
                                                "datalayer_event_name": "ctaClick",
                                                "event_trigger_type": "Click",
                                            }
                                        ],
                                    }
                                ],
                                "dimensions": [
                                    {
                                        "dimension_name": "Button Label",
                                        "evars": [
                                            {
                                                "evar_name": "eVar10",
                                                "data_layer_path": ["cta", "label"],
                                            }
                                        ],
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ]
    },
    "scenario_ids": ["button_tracking_summary"],
    "issue_types": ["Button / CTA"],
    "categories": ["Button / CTA Tracking"],
    "row_keys": [
        "https://example.com/pricing::Button / CTA Tracking::button_tracking_summary::0"
    ],
    "heal_rows": [
        {
            "scenario_id": "button_tracking_summary",
            "category": "Button / CTA Tracking",
            "scenario_title": "CTA click not tracked",
        }
    ],
}


def _resolve_user_id() -> int:
    db = next(get_db())
    user = db.exec(select(UserDB).where(UserDB.is_active == True)).first()  # noqa: E712
    if not user:
        user = db.exec(select(UserDB)).first()
    if not user:
        raise SystemExit("No user found in database. Create a user before running curl verification.")
    return int(user.id)


def main() -> int:
    parser = argparse.ArgumentParser(description="Curl Send Beacon preview endpoint")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--user-id", type=int, default=0, help="Override user id for JWT subject")
    args = parser.parse_args()

    user_id = args.user_id or _resolve_user_id()
    token = create_access_token(sub=str(user_id))
    url = f"{args.base_url.rstrip('/')}/api/autotag/adobe/heal/send-beacon-preview"
    body_path = BACKEND_ROOT / "scripts" / ".send_beacon_preview_body.json"
    body_path.write_text(json.dumps(SAMPLE_PAYLOAD, indent=2), encoding="utf-8")

    curl_cmd = [
        "curl",
        "-sS",
        "-X",
        "POST",
        url,
        "-H",
        f"Authorization: Bearer {token}",
        "-H",
        "Content-Type: application/json",
        "--data-binary",
        f"@{body_path}",
        "-w",
        "\nHTTP_STATUS:%{http_code}\n",
    ]

    print("Curl command:")
    print(" ".join(curl_cmd[:8]) + " ...")
    print()

    result = subprocess.run(curl_cmd, capture_output=True, text=True, check=False)
    stdout = result.stdout or ""
    stderr = result.stderr or ""

    if stderr.strip():
        print(stderr.strip())

    if "HTTP_STATUS:" in stdout:
        body, _, status_line = stdout.rpartition("HTTP_STATUS:")
        status = status_line.strip()
        print(f"HTTP {status}")
        print()
        try:
            parsed = json.loads(body.strip())
            print(json.dumps(parsed, indent=2))
            if status == "200" and parsed.get("ready"):
                print()
                print("PASS: Send Beacon preview is ready for deploy.")
                return 0
            if status == "200":
                print()
                print("WARN: Preview returned 200 but ready=false — check validation errors above.")
                return 1
        except json.JSONDecodeError:
            print(body.strip())
    else:
        print(stdout.strip())

    if result.returncode != 0:
        print(f"curl failed with exit code {result.returncode}")
        return result.returncode or 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
