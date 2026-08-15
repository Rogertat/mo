#!/usr/bin/env python3
"""
End-to-end curl integration test for Xerabank (project 277) Adobe Launch Auto-Heal.

Flow:
  1. Login
  2. Load Auto-Tag config (config_id 23)
  3. Load latest analytics-presence audit + scenarios
  4. Discover FAIL/WARN rows eligible for Auto-Heal
  5. Cross-check adobe_heal_history for prior heals
  6. Print original curl commands (app API + Adobe IMS + Reactor)
  7. Optionally trigger scoped Adobe Launch heal and poll to completion

Xerabank Adobe Launch credentials are loaded from env or the saved autotag schema:
  XERABANK_CLIENT_ID / ADOBE_CLIENT_ID
  XERABANK_CLIENT_SECRET / ADOBE_CLIENT_SECRET
  XERABANK_ORG_ID / ADOBE_IMS_ORG
  XERABANK_COMPANY_ID / ADOBE_COMPANY_ID
  XERABANK_PROPERTY_ID / ADOBE_PROPERTY_ID
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(BACKEND_ROOT / ".env")
except Exception:
    pass

from core.heal.launch.core.scenario_registry import scenario_to_issue_types
from core.audit.issue_counting import map_scenario_to_category

# Xerabank defaults (IDs/secrets come from env — never commit live credentials)
XERABANK_PROJECT_ID = int(os.getenv("XERABANK_PROJECT_ID", "277"))
XERABANK_CONFIG_ID = int(os.getenv("XERABANK_CONFIG_ID", "23"))
XERABANK_DOMAIN = os.getenv("XERABANK_DOMAIN", "xerabank.xerago.com")
XERABANK_CLIENT_ID = (os.getenv("XERABANK_CLIENT_ID") or os.getenv("ADOBE_CLIENT_ID") or "").strip()
XERABANK_ORG_ID = (os.getenv("XERABANK_ORG_ID") or os.getenv("ADOBE_IMS_ORG") or "").strip()
XERABANK_COMPANY_ID = (os.getenv("XERABANK_COMPANY_ID") or os.getenv("ADOBE_COMPANY_ID") or "").strip()
XERABANK_PROPERTY_ID = (os.getenv("XERABANK_PROPERTY_ID") or os.getenv("ADOBE_PROPERTY_ID") or "").strip()
XERABANK_EXTENSION_ID = (os.getenv("XERABANK_EXTENSION_ID") or "").strip()
XERABANK_RSID = (os.getenv("XERABANK_RSID") or "").strip()
ADOBE_OAUTH_SCOPE = (
    "AdobeID,openid,read_organizations,additional_info.job_function,"
    "additional_info.projectedProductContext,additional_info.roles"
)
IMS_TOKEN_URL = "https://ims-na1.adobelogin.com/ims/token/v3"
REACTOR_BASE = "https://reactor.adobe.io"


@dataclass
class HealRow:
    url: str
    scenario_id: str
    scenario_title: str
    category: str
    status: str
    iteration_index: int
    issue_types: list[str] = field(default_factory=list)
    row_key: str = ""
    storage_key: str = ""
    prior_heal_at: str | None = None

    def __post_init__(self) -> None:
        if not self.category:
            self.category = map_scenario_to_category(self.scenario_title, self.scenario_id)
        if not self.issue_types:
            self.issue_types = scenario_to_issue_types(self.scenario_id) or [self.category]
        inner = f"{self.category}::{self.scenario_id}::{self.iteration_index}"
        self.row_key = inner
        self.storage_key = f"{self.url}::{inner}"


def print_curl(
    method: str,
    url: str,
    *,
    token: str | None = None,
    body: dict | None = None,
    extra_headers: dict[str, str] | None = None,
    form: dict[str, str] | None = None,
) -> None:
    """Print a copy-paste curl command."""
    print(f"\n# curl {method} {url}")
    parts = ["curl.exe", "-sS", "-X", method, f'"{url}"']
    if form is not None:
        for key, value in form.items():
            parts.extend(["-d", f'"{key}={value}"'])
    else:
        parts.extend(['-H', '"Content-Type: application/json"'])
    if token:
        parts.extend(['-H', f'"Authorization: Bearer {token}"'])
    if extra_headers:
        for key, value in extra_headers.items():
            parts.extend(['-H', f'"{key}: {value}"'])
    if body is not None:
        parts.extend(["-d", json.dumps(body)])
    print(" ".join(parts))


def curl_json(
    method: str,
    url: str,
    *,
    token: str | None = None,
    body: dict | None = None,
    extra_headers: dict[str, str] | None = None,
    form: dict[str, str] | None = None,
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
    if form is not None:
        for key, value in form.items():
            args.extend(["-d", f"{key}={value}"])
    else:
        args.extend(["-H", "Content-Type: application/json"])
    if token:
        args.extend(["-H", f"Authorization: Bearer {token}"])
    if extra_headers:
        for key, value in extra_headers.items():
            args.extend(["-H", f"{key}: {value}"])
    if body is not None:
        args.extend(["-d", json.dumps(body)])

    print(f"\n### curl {method} {url}")
    if body is not None:
        print("body:", json.dumps(body, indent=2)[:8000])
    out = subprocess.check_output(args, text=True, encoding="utf-8", errors="replace")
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


def login(base_url: str, email: str, password: str) -> str:
    print_curl("POST", f"{base_url.rstrip('/')}/api/login", body={"email": email, "password": password})
    status, data = curl_json(
        "POST",
        f"{base_url.rstrip('/')}/api/login",
        body={"email": email, "password": password},
    )
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"Login failed (HTTP {status})")
    token = str(data.get("access_token") or "").strip()
    if not token:
        raise RuntimeError("Login response missing access_token")
    return token


def fetch_autotag_config(base_url: str, token: str, project_id: int) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/api/autotag/by-project/{project_id}"
    print_curl("GET", url, token=token)
    status, data = curl_json("GET", url, token=token)
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"Failed to load autotag config (HTTP {status})")
    return data


def select_config(config_payload: dict[str, Any], config_id: int) -> dict[str, Any]:
    for cfg in config_payload.get("configurations") or []:
        if int(cfg.get("id") or 0) == config_id:
            return cfg
    raise RuntimeError(f"Config {config_id} not found for project")


def completed_heal_map(schema: dict[str, Any]) -> dict[str, str]:
    """scenario_id -> latest completed_at from adobe_heal_history."""
    result: dict[str, str] = {}
    for item in schema.get("adobe_heal_history") or []:
        if not item or not item.get("completed_at"):
            continue
        completed_at = str(item["completed_at"])
        for sid in item.get("scenario_ids") or []:
            sid_text = str(sid).strip()
            if sid_text:
                result[sid_text] = completed_at
    return result


def fetch_latest_audit(base_url: str, token: str, project_id: int) -> dict[str, Any]:
    url = f"{base_url.rstrip('/')}/api/projects/{project_id}/analytics-presence-audits?limit=1"
    print_curl("GET", url, token=token)
    status, data = curl_json("GET", url, token=token)
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"Failed to load audits (HTTP {status})")
    audits = data.get("audits") or []
    if not audits:
        raise RuntimeError(f"No analytics-presence audits found for project {project_id}")
    return audits[0]


def fetch_scenarios(base_url: str, token: str, audit_id: int) -> list[dict[str, Any]]:
    url = f"{base_url.rstrip('/')}/api/analytics-presence-audit/{audit_id}/scenarios"
    print_curl("GET", url, token=token)
    status, data = curl_json("GET", url, token=token, timeout_sec=180)
    if status != 200 or not isinstance(data, list):
        raise RuntimeError(f"Failed to load scenarios (HTTP {status})")
    return data


def discover_healable_rows(
    scenarios: list[dict[str, Any]],
    prior_heals: dict[str, str],
    *,
    only_unhealed: bool,
) -> list[HealRow]:
    """Group scenarios by (url, category, scenario_id) and assign iteration indices."""
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for scenario in scenarios:
        status = str(scenario.get("status") or "").upper()
        if status not in {"FAIL", "WARN"}:
            continue
        url = str(scenario.get("source_url") or f"https://{XERABANK_DOMAIN}/").strip()
        sid = str(scenario.get("scenario_id") or "").strip()
        title = str(scenario.get("scenario_title") or sid).strip()
        category = map_scenario_to_category(title, sid)
        key = (url, category, sid)
        grouped.setdefault(key, []).append(scenario)

    rows: list[HealRow] = []
    for (url, category, sid), items in sorted(grouped.items()):
        for idx, scenario in enumerate(items):
            row = HealRow(
                url=url,
                scenario_id=sid,
                scenario_title=str(scenario.get("scenario_title") or sid),
                category=category,
                status=str(scenario.get("status") or ""),
                iteration_index=idx,
                prior_heal_at=prior_heals.get(sid),
            )
            if only_unhealed and row.prior_heal_at:
                continue
            rows.append(row)
    return rows


def print_adobe_curl_reference(schema: dict[str, Any], client_secret: str | None) -> str | None:
    """Print Adobe IMS + Reactor curl commands; return access token if fetched."""
    client_id = str(schema.get("client_id") or XERABANK_CLIENT_ID)
    org_id = str(schema.get("organization_id") or XERABANK_ORG_ID)
    property_id = str(schema.get("property_id") or XERABANK_PROPERTY_ID)
    secret = client_secret or str(schema.get("client_secret") or os.getenv("XERABANK_CLIENT_SECRET") or "")

    print("\n" + "=" * 72)
    print("ADOBE IMS — service token (client credentials)")
    print("=" * 72)
    form = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": secret,
        "scope": ADOBE_OAUTH_SCOPE,
    }
    print_curl("POST", IMS_TOKEN_URL, form=form)

    access_token: str | None = None
    if secret:
        status, data = curl_json("POST", IMS_TOKEN_URL, form=form, timeout_sec=60)
        if status == 200 and isinstance(data, dict):
            access_token = str(data.get("access_token") or "").strip() or None

    print("\n" + "=" * 72)
    print("ADOBE REACTOR — property, extensions, environments")
    print("=" * 72)
    reactor_headers = {
        "Authorization": "Bearer <ACCESS_TOKEN>",
        "x-api-key": client_id,
        "x-gw-ims-org-id": org_id,
        "Accept": "application/vnd.api+json;revision=1",
    }
    endpoints = [
        ("GET", f"{REACTOR_BASE}/properties/{property_id}"),
        ("GET", f"{REACTOR_BASE}/properties/{property_id}/extensions"),
        ("GET", f"{REACTOR_BASE}/extensions/{XERABANK_EXTENSION_ID}"),
        ("GET", f"{REACTOR_BASE}/properties/{property_id}/environments"),
        ("GET", f"{REACTOR_BASE}/companies/{XERABANK_COMPANY_ID}/properties"),
    ]
    for method, url in endpoints:
        print_curl(method, url, extra_headers=reactor_headers)

    if access_token:
        live_headers = {
            "Authorization": f"Bearer {access_token}",
            "x-api-key": client_id,
            "x-gw-ims-org-id": org_id,
            "Accept": "application/vnd.api+json;revision=1",
        }
        print("\n--- Live Reactor probe (extensions on Xerabank property) ---")
        curl_json("GET", f"{REACTOR_BASE}/properties/{property_id}/extensions", extra_headers=live_headers, timeout_sec=60)

    print("\nReport suites configured:")
    print(f"  dev:     {schema.get('report_suite_dev', XERABANK_RSID)}")
    print(f"  staging: {schema.get('report_suite_staging', XERABANK_RSID)}")
    print(f"  prod:    {schema.get('report_suite_prod', XERABANK_RSID)}")
    return access_token


def build_trigger_body(
    config_id: int,
    project_id: int,
    rows: list[HealRow],
    *,
    publish_environment: str,
    auto_verify: bool,
) -> dict[str, Any]:
    scenario_ids = list(dict.fromkeys(r.scenario_id for r in rows))
    issue_types = list(dict.fromkeys(t for r in rows for t in r.issue_types))
    categories = list(dict.fromkeys(r.category for r in rows))
    return {
        "config_id": config_id,
        "project_id": project_id,
        "audit_type": "launch",
        "issue_types": issue_types,
        "categories": categories,
        "scenario_ids": scenario_ids,
        "deploy_all_goals": False,
        "row_keys": [r.storage_key for r in rows],
        "heal_rows": [
            {
                "scenario_id": r.scenario_id,
                "category": r.category,
                "scenario_title": r.scenario_title,
            }
            for r in rows
        ],
        "auto_verify": auto_verify,
        "publish_environment": publish_environment,
    }


def poll_implementation(
    base_url: str,
    token: str,
    implementation_id: str,
    *,
    max_wait_sec: int,
    interval_sec: int = 5,
) -> tuple[int, dict | str]:
    url = f"{base_url.rstrip('/')}/api/autotag/implementation-status/{implementation_id}"
    print_curl("GET", url, token=token)
    deadline = time.time() + max_wait_sec
    last_status = 0
    last_data: dict | str = {}
    while time.time() < deadline:
        last_status, last_data = curl_json("GET", url, token=token, timeout_sec=30)
        if last_status != 200 or not isinstance(last_data, dict):
            time.sleep(interval_sec)
            continue
        status = str(last_data.get("status") or "").lower()
        print(
            f"poll: status={status} step={last_data.get('current_step')}/{last_data.get('total_steps')}"
        )
        if status in {"completed", "failed", "error"}:
            return last_status, last_data
        time.sleep(interval_sec)
    return last_status, last_data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("API_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--email", default=os.getenv("DEFAULT_ADMIN_EMAIL", "tkadmin@xerago.com"))
    parser.add_argument("--password", default=os.getenv("DEFAULT_ADMIN_PASSWORD") or "")
    parser.add_argument("--project-id", type=int, default=XERABANK_PROJECT_ID)
    parser.add_argument("--config-id", type=int, default=XERABANK_CONFIG_ID)
    parser.add_argument(
        "--publish-environment",
        default="development",
        choices=["development", "staging", "production"],
    )
    parser.add_argument(
        "--only-unhealed",
        action="store_true",
        help="Skip scenarios that already have a completed adobe_heal_history entry",
    )
    parser.add_argument(
        "--scenario-id",
        action="append",
        default=[],
        help="Limit heal to specific scenario_id (repeatable)",
    )
    parser.add_argument("--heal", action="store_true", help="Trigger Adobe Launch Auto-Heal deploy")
    parser.add_argument("--auto-verify", action="store_true", help="Enable post-heal auto verification")
    parser.add_argument("--max-wait-sec", type=int, default=900)
    parser.add_argument("--no-poll", action="store_true")
    parser.add_argument(
        "--client-secret",
        default=os.getenv("XERABANK_CLIENT_SECRET", ""),
        help="Adobe client secret for live IMS/Reactor curl probe",
    )
    args = parser.parse_args()

    print("=" * 72)
    print(f"Xerabank Adobe Launch Auto-Heal E2E — project {args.project_id}, config {args.config_id}")
    print("=" * 72)

    token = login(args.base_url, args.email, args.password)
    config_payload = fetch_autotag_config(args.base_url, token, args.project_id)
    config = select_config(config_payload, args.config_id)
    schema = config.get("auto_tag_schema_details") or {}
    prior_heals = completed_heal_map(schema)

    print("\n--- Saved Auto-Tag schema (Xerabank) ---")
    print(json.dumps(
        {
            "config_id": config.get("id"),
            "project_id": config.get("project_id"),
            "domain": schema.get("domain", XERABANK_DOMAIN),
            "property_id": schema.get("property_id", XERABANK_PROPERTY_ID),
            "company_id": schema.get("company_id", XERABANK_COMPANY_ID),
            "organization_id": schema.get("organization_id", XERABANK_ORG_ID),
            "client_id": schema.get("client_id", XERABANK_CLIENT_ID),
            "report_suite_dev": schema.get("report_suite_dev", XERABANK_RSID),
            "report_suite_staging": schema.get("report_suite_staging", XERABANK_RSID),
            "report_suite_prod": schema.get("report_suite_prod", XERABANK_RSID),
            "prior_healed_scenarios": prior_heals,
        },
        indent=2,
    ))

    audit = fetch_latest_audit(args.base_url, token, args.project_id)
    audit_id = int(audit["id"])
    print(f"\nLatest audit: id={audit_id} session={audit.get('audit_session_id')} "
          f"score={audit.get('health_score')} status={audit.get('overall_status')}")

    scenarios = fetch_scenarios(args.base_url, token, audit_id)
    healable = discover_healable_rows(scenarios, prior_heals, only_unhealed=args.only_unhealed)

    if args.scenario_id:
        allowed = {s.strip().lower() for s in args.scenario_id}
        healable = [r for r in healable if r.scenario_id.lower() in allowed]

    print("\n--- Healable audit rows (FAIL/WARN) ---")
    if not healable:
        print("No healable rows found for current filters.")
    for row in healable:
        prior = f" prior_heal={row.prior_heal_at}" if row.prior_heal_at else ""
        print(
            f"  [{row.status}] {row.scenario_id} | {row.category} | {row.issue_types}{prior}\n"
            f"    row_key: {row.storage_key}"
        )

    print_adobe_curl_reference(schema, args.client_secret or None)

    if not args.heal:
        print("\nDiscovery complete. Re-run with --heal to trigger Adobe Launch Auto-Heal.")
        return 0 if healable else 1

    if not healable:
        print("\nNothing to heal.")
        return 1

    trigger_body = build_trigger_body(
        args.config_id,
        args.project_id,
        healable,
        publish_environment=args.publish_environment,
        auto_verify=args.auto_verify,
    )
    trigger_url = f"{args.base_url.rstrip('/')}/api/autotag/adobe/trigger-implementation"
    print_curl("POST", trigger_url, token=token, body=trigger_body)
    trigger_status, trigger_data = curl_json(
        "POST", trigger_url, token=token, body=trigger_body, timeout_sec=120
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
        return 1
    print("\nXerabank Adobe heal deploy completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
