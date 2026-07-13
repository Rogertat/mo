#!/usr/bin/env python3
"""Verify Launch environment release + assign flow (prints curl equivalents)."""

from __future__ import annotations

import argparse
import asyncio
import json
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

from core.deploy.orchestrator import (
    AutotagService,
    extract_reactor_data_resource_id,
    find_launch_environment_id,
    launch_library_display_name,
    launch_library_publishing_state,
    resolve_adobe_credentials_from_storage,
    resolve_configured_launch_property_id,
)
from database import SQLALCHEMY_DATABASE_URL, engine
from models import AutotagConfigureDB

REACTOR = "https://reactor.adobe.io"


def _print_curl(method: str, url: str, *, body: dict | None = None) -> None:
    print(f"\n# curl equivalent: {method} {url}")
    parts = [f'curl.exe -sS -X {method.upper()} "{url}"']
    parts.append('  -H "Authorization: Bearer <ACCESS_TOKEN>"')
    parts.append('  -H "x-api-key: <API_KEY>"')
    parts.append('  -H "x-gw-ims-org-id: <IMS_ORG>"')
    parts.append('  -H "Accept: application/vnd.api+json;revision=1"')
    if body is not None:
        parts.append('  -H "Content-Type: application/vnd.api+json"')
        parts.append(f"  -d '{json.dumps(body)}'")
    print(" \\\n".join(parts))


def _summarize_library(payload: dict) -> dict:
    library_id = extract_reactor_data_resource_id(payload)
    if not library_id:
        return {"occupied": False}
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    return {
        "occupied": True,
        "library_id": library_id,
        "name": launch_library_display_name(payload),
        "state": launch_library_publishing_state(payload),
        "currently_live": bool(meta.get("currently_live")),
    }


async def run(config_id: int, *, release: bool) -> int:
    print(
        "database:",
        SQLALCHEMY_DATABASE_URL.split("@")[-1]
        if "@" in SQLALCHEMY_DATABASE_URL
        else SQLALCHEMY_DATABASE_URL,
    )

    with Session(engine) as db:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            rows = db.exec(
                select(AutotagConfigureDB).order_by(AutotagConfigureDB.id.desc()).limit(5)
            ).all()
            print(f"config_id {config_id} not found")
            for row in rows:
                print(f"  id={row.id} project_id={row.project_id}")
            return 1
        schema = json.loads(config.auto_tag_schema_details or "{}")
        creds = resolve_adobe_credentials_from_storage(schema)
        property_id = resolve_configured_launch_property_id(schema)

    if not property_id:
        print("No Launch property_id in saved config.")
        return 2

    service = AutotagService()
    print("\n=== 1) IMS authenticate (AutotagService.authenticate) ===")
    token = await service.authenticate(creds)
    print("access_token: acquired")

    print("\n=== 2) List property environments ===")
    _print_curl("GET", f"{REACTOR}/properties/{property_id}/environments")
    environments = await service.list_property_environments(token, creds, property_id)
    print(f"environment_count: {len(environments)}")
    for env in environments:
        env_data = env.get("data") if isinstance(env.get("data"), dict) else env
        attrs = env_data.get("attributes") if isinstance(env_data, dict) else {}
        env_id = str((env_data or {}).get("id") or "")
        stage = str((attrs or {}).get("stage") or "")
        print(f"  - {env_id} stage={stage}")

    stages = ("development", "staging")
    stage_env_ids = {
        stage: find_launch_environment_id(environments, stage) for stage in stages
    }
    missing = [stage for stage, env_id in stage_env_ids.items() if not env_id]
    if missing:
        print(f"Missing environments for stages: {', '.join(missing)}")
        return 3

    print("\n=== 3) GET /environments/{id}/library (before release) ===")
    before: dict[str, dict] = {}
    for stage, env_id in stage_env_ids.items():
        _print_curl("GET", f"{REACTOR}/environments/{env_id}/library")
        payload = await service.get_launch_environment_library(token, creds, env_id)
        summary = _summarize_library(payload)
        before[stage] = summary
        print(f"{stage} ({env_id}): {json.dumps(summary)}")

    if not release:
        print("\nDry run only (pass --release to execute release_launch_environment).")
        return 0

    print("\n=== 4) release_launch_environment (dev + staging) ===")
    displaced: dict[str, str] = {}
    for stage, env_id in stage_env_ids.items():
        occupying = before[stage].get("library_id", "")
        if occupying:
            _print_curl(
                "DELETE",
                f"{REACTOR}/libraries/{occupying}/relationships/environment",
                body={"data": {"id": env_id, "type": "environments"}},
            )
        displaced[stage] = await service.release_launch_environment(token, creds, env_id)
        print(f"{stage}: displaced_library={displaced[stage] or '(none)'}")

    print("\n=== 5) GET /environments/{id}/library (after release) ===")
    all_clear = True
    for stage, env_id in stage_env_ids.items():
        payload = await service.get_launch_environment_library(token, creds, env_id)
        summary = _summarize_library(payload)
        print(f"{stage} ({env_id}): {json.dumps(summary)}")
        if summary.get("occupied"):
            all_clear = False

    if all_clear:
        print("\nresult: PASS — development and staging environments are free.")
        return 0

    print("\nresult: FAIL — at least one environment is still occupied.")
    return 4


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-id", type=int, default=20)
    parser.add_argument(
        "--release",
        action="store_true",
        help="Execute release_launch_environment (default is inspect-only).",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.config_id, release=args.release)))


if __name__ == "__main__":
    main()
