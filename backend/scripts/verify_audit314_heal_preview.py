#!/usr/bin/env python3
"""Verify audit 314 heal preview for phone / whatsapp / click_to_top."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlmodel import select

from database import get_db
from middleware.jwt_auth import create_access_token
from models import UserDB
from core.heal.launch.core.deploy_plan import build_adobe_deploy_plan
from core.heal.launch.core.metrics_matcher import (
    count_deployable_rules,
    list_metric_specs_from_goals,
)


LABEL_BUTTON_CTA = "Button / CTA"

TARGET_SCENARIOS = {
    "click_to_phone_tracking",
    "click_to_whatsapp_tracking",
    "click_to_top_tracking",
}


def fetch_json(url: str) -> dict:
    with urllib.request.urlopen(url) as response:
        return json.loads(response.read().decode())


def main() -> int:
    scenarios = fetch_json("http://localhost:8000/api/analytics-presence-audit/314/scenarios")
    heal_rows = []
    for scenario in scenarios:
        scenario_id = scenario.get("scenario_id")
        if scenario_id not in TARGET_SCENARIOS:
            continue
        heal_rows.append(
            {
                "scenario_id": scenario_id,
                "scenario_title": scenario.get("scenario_title"),
                "category": LABEL_BUTTON_CTA,
                "source_url": scenario.get("source_url"),
                "interaction_filter_key": scenario.get("interaction_filter_key"),
                "gap_code": scenario.get("gap_code"),
                "expected_contract": scenario.get("expected_contract"),
                "observed_contract": scenario.get("observed_contract"),
                "element_metadata": scenario.get("element_metadata"),
                "prescriptive_mode": True,
                "status": scenario.get("status"),
            }
        )

    plan = build_adobe_deploy_plan(
        {"goals": []},
        {
            "scenario_ids": [row["scenario_id"] for row in heal_rows],
            "heal_rows": heal_rows,
            "heal_url": "http://localhost:9000/about.html",
        },
    )
    scoped = plan.get("scoped_project_data") or {}
    specs = list_metric_specs_from_goals(scoped.get("goals") or [])

    print("=== Heal plan (local) ===")
    print("deployable_rules:", count_deployable_rules(scoped.get("goals") or []))
    for spec in specs:
        metric = spec.get("metric") or {}
        print(f"  {metric.get('metric_name')} -> {spec.get('event_name')}")

    for row in heal_rows:
        actions = [
            action
            for action in plan.get("contract_actions") or []
            if action.get("scenario_id") == row["scenario_id"]
        ]
        print(f"\n{row['scenario_id']} ({row['gap_code']}):")
        for action in actions:
            payload = action.get("payload") or {}
            data_elements = payload.get("data_elements")
            if data_elements:
                print("  data_elements:", [item["path"] for item in data_elements])
            else:
                print(
                    f"  {action.get('action_type')}: event={payload.get('datalayer_event_name')}"
                )

    db = next(get_db())
    user = db.exec(select(UserDB).where(UserDB.is_active == True)).first()  # noqa: E712
    if not user:
        print("No active user for JWT", file=sys.stderr)
        return 1

    token = create_access_token(sub=str(user.id))
    row_keys = [
        f"{row.get('source_url')}::Button / CTA::{row['scenario_id']}::0"
        for row in heal_rows
    ]
    preview_payload = {
        "project_data": scoped,
        "scoped_project_data": scoped,
        "scenario_ids": [row["scenario_id"] for row in heal_rows],
        "heal_rows": heal_rows,
        "issue_types": [LABEL_BUTTON_CTA],
        "categories": [LABEL_BUTTON_CTA],
        "row_keys": row_keys,
    }
    request = urllib.request.Request(
        "http://localhost:8000/api/autotag/adobe/heal/send-beacon-preview",
        data=json.dumps(preview_payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )

    print("\n=== Send Beacon preview API ===")
    try:
        with urllib.request.urlopen(request) as response:
            body = json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        print(f"HTTP {error.code}")
        print(error.read().decode())
        return 1

    print("ready:", body.get("ready"))
    print("validation_error:", body.get("validation_error"))
    previews = body.get("rule_previews") or []
    print("rule_previews:", len(previews))
    for preview in previews:
        name = preview.get("rule_name") or preview.get("name") or preview.get("metric_name")
        event = preview.get("event_name") or preview.get("datalayer_event_name")
        print(f"  {name} | event={event}")

    rule_count = count_deployable_rules(scoped.get("goals") or [])
    events = {spec.get("event_name") for spec in specs}
    ok = rule_count == 3 and events == {"internalcampaignClick"} and body.get("ready")
    print("\nRESULT:", "PASS" if ok else "CHECK MANUALLY")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
