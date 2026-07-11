#!/usr/bin/env python3
"""Step-by-step Launch library publish diagnostic (prints curl equivalents)."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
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

import httpx
from sqlmodel import Session

from core.deploy.orchestrator import (
    AutotagService,
    LAUNCH_LIBRARY_RESOURCE_TYPES,
    collect_deploy_run_resource_ids,
    extract_reactor_data_resource_id,
    find_launch_environment_id,
    format_reactor_api_error,
    launch_library_display_name,
    launch_library_publishing_state,
    manifest_deploy_resource_ids,
    merge_launch_library_resource_ids,
    resolve_adobe_credentials_from_storage,
    resolve_configured_launch_property_id,
)
from database import SQLALCHEMY_DATABASE_URL, engine
from models import AutotagConfigureDB

REACTOR = "https://reactor.adobe.io"


def _print_curl(method: str, url: str, *, body: dict | None = None) -> None:
    print(f"\n# curl: {method} {url}")
    parts = [f'curl.exe -sS -X {method.upper()} "{url}"']
    parts.append('  -H "Authorization: Bearer <ACCESS_TOKEN>"')
    parts.append('  -H "x-api-key: <API_KEY>"')
    parts.append('  -H "x-gw-ims-org-id: <IMS_ORG>"')
    parts.append('  -H "Accept: application/vnd.api+json;revision=1"')
    if body is not None:
        parts.append('  -H "Content-Type: application/vnd.api+json"')
        parts.append(f"  -d '{json.dumps(body)}'")
    print(" \\\n".join(parts))


def _short_resource(item: dict) -> dict:
    attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
    return {
        "id": item.get("id"),
        "name": attrs.get("name"),
        "dirty": attrs.get("dirty"),
        "revision_number": attrs.get("revision_number"),
        "enabled": attrs.get("enabled"),
        "delegate_descriptor_id": attrs.get("delegate_descriptor_id"),
    }


async def _get_json(client: httpx.AsyncClient, url: str, headers: dict[str, str]) -> dict[str, Any]:
    response = await client.get(url, headers=headers)
    print(f"  -> {response.status_code}")
    if response.status_code != 200:
        print("  error:", format_reactor_api_error(url, response.text or ""))
        return {}
    return response.json()


async def _list_library_resources(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    library_id: str,
    resource_type: str,
) -> list[dict]:
    url = f"{REACTOR}/libraries/{library_id}/{resource_type}"
    _print_curl("GET", url)
    payload = await _get_json(client, url, headers)
    rows = payload.get("data") or []
    if isinstance(rows, dict):
        rows = [rows]
    return [_short_resource(row) for row in rows if isinstance(row, dict)]


async def inspect_failed_build(
    service: AutotagService,
    token: str,
    creds,
    *,
    build_id: str,
    library_id: str,
) -> None:
    headers = service._reactor_request_headers(token, creds)
    print("\n========== FAILED BUILD INSPECTION ==========")
    print("build_id:", build_id)
    print("library_id:", library_id)

    async with httpx.AsyncClient(timeout=60.0) as client:
        build_url = f"{REACTOR}/builds/{build_id}"
        _print_curl("GET", build_url)
        build_payload = await _get_json(client, build_url, headers)
        print("build_payload:", json.dumps(build_payload, indent=2)[:4000])

        if library_id:
            lib_url = f"{REACTOR}/libraries/{library_id}"
            _print_curl("GET", lib_url)
            lib_payload = await _get_json(client, lib_url, headers)
            print(
                "library:",
                json.dumps(
                    {
                        "id": extract_reactor_data_resource_id(lib_payload),
                        "name": launch_library_display_name(lib_payload),
                        "state": launch_library_publishing_state(lib_payload),
                        "meta": (lib_payload.get("data") or {}).get("meta"),
                    },
                    indent=2,
                ),
            )

            for resource_type in LAUNCH_LIBRARY_RESOURCE_TYPES:
                rows = await _list_library_resources(client, headers, library_id, resource_type)
                print(f"library_{resource_type}:", json.dumps(rows, indent=2))

            notes_url = f"{REACTOR}/libraries/{library_id}/notes"
            _print_curl("GET", notes_url)
            notes_payload = await _get_json(client, notes_url, headers)
            print("library_notes:", json.dumps(notes_payload, indent=2)[:3000])


async def run_publish_flow(config_id: int, *, execute: bool, build_id: str, library_id: str) -> int:
    print(
        "database:",
        SQLALCHEMY_DATABASE_URL.split("@")[-1]
        if "@" in SQLALCHEMY_DATABASE_URL
        else SQLALCHEMY_DATABASE_URL,
    )

    with Session(engine) as db:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            print(f"config_id {config_id} not found")
            return 1
        schema = json.loads(config.auto_tag_schema_details or "{}")
        creds = resolve_adobe_credentials_from_storage(schema)
        property_id = resolve_configured_launch_property_id(schema)

    if not property_id:
        print("No property_id in config")
        return 2

    service = AutotagService()
    token = await service.authenticate(creds)
    print("authenticated")

    if build_id or library_id:
        await inspect_failed_build(
            service, token, creds, build_id=build_id, library_id=library_id
        )
        if not execute:
            return 0

    print("\n========== STEP 1: LIST ENVIRONMENTS ==========")
    environments = await service.list_property_environments(token, creds, property_id)
    dev_env = find_launch_environment_id(environments, "development")
    stg_env = find_launch_environment_id(environments, "staging")
    print("development:", dev_env)
    print("staging:", stg_env)

    print("\n========== STEP 2: RELEASE ENVIRONMENTS ==========")
    await service.release_launch_environment(token, creds, dev_env)
    await service.release_launch_environment(token, creds, stg_env)
    print("environments released")

    print("\n========== STEP 3: RESOLVE LIBRARY RESOURCES ==========")
    deploy_manifest = (schema.get("adobe_deploy_manifest") or {}).get("latest") or {}
    if not deploy_manifest:
        deploy_manifest = schema.get("adobe_deploy_manifest") or {}
    resources = merge_launch_library_resource_ids(
        collect_deploy_run_resource_ids([], []),
        manifest_deploy_resource_ids(deploy_manifest),
    )
    print("resolved_resources:", json.dumps(resources, indent=2))

    print("\n========== STEP 4: LIST PROPERTY EXTENSIONS ==========")
    headers = service._reactor_request_headers(token, creds)
    async with httpx.AsyncClient(timeout=60.0) as client:
        ext_url = f"{REACTOR}/properties/{property_id}/extensions"
        _print_curl("GET", ext_url)
        ext_payload = await _get_json(client, ext_url, headers)
        extensions = ext_payload.get("data") or []
        if isinstance(extensions, dict):
            extensions = [extensions]
        ext_summary = [_short_resource(item) for item in extensions if isinstance(item, dict)]
        print("property_extensions:", json.dumps(ext_summary, indent=2))

    if not execute:
        print("\nDry run complete. Pass --execute to run publish_launch_library_to_staging.")
        return 0

    print("\n========== STEP 5: PUBLISH TO STAGING ==========")
    library_name = f"Auto Heal Test {datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    try:
        result = await service.publish_launch_library_to_staging(
            token,
            creds,
            property_id,
            environments,
            library_name,
            deploy_resource_ids=resources,
            deploy_manifest=deploy_manifest,
        )
        print("publish_result:", json.dumps(result, indent=2))
        print("\nresult: PASS")
        return 0
    except Exception as exc:
        detail = getattr(exc, "detail", str(exc))
        print("\nresult: FAIL")
        print("error:", detail)
        return 3


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-id", type=int, default=20)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--build-id", default="BL02edf9b62adb420ea09e7c69af2ddf39")
    parser.add_argument("--library-id", default="LBfa7ad9baaae9407bb11d6e6bf42c7e48")
    args = parser.parse_args()
    raise SystemExit(
        asyncio.run(
            run_publish_flow(
                args.config_id,
                execute=args.execute,
                build_id=args.build_id,
                library_id=args.library_id,
            )
        )
    )


if __name__ == "__main__":
    main()
