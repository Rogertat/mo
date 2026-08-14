#!/usr/bin/env python3
"""Disable all Adobe Launch rules and data elements for a property.

Credentials (pick one):
  --config-id N          Load OAuth creds from autotag_configure row N
  env ADOBE_ACCESS_TOKEN + ADOBE_API_KEY + ADOBE_IMS_ORG
  env ADOBE_CLIENT_ID + ADOBE_CLIENT_SECRET + ADOBE_IMS_ORG (token fetched via IMS)

Property:
  --property-id PR...    Launch property id (default: ADOBE_PROPERTY_ID env)

Examples:
  py tests/manual/disable_launch_property_resources.py --config-id 20 --dry-run
  py tests/manual/disable_launch_property_resources.py --property-id PR94f6bbf9688149f1b609a7fb8610cbeb
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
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
    AdobeCredentials,
    AutotagService,
    DEFAULT_ADOBE_OAUTH_SCOPES,
    resolve_adobe_credentials_from_storage,
    resolve_configured_launch_property_id,
)
from database import engine
from models import AutotagConfigureDB

REACTOR = "https://reactor.adobe.io"
DEFAULT_XERA21_PROPERTY_ID = "PR94f6bbf9688149f1b609a7fb8610cbeb"
RESOURCE_TYPES = ("rules", "data_elements")


def _credentials_from_env() -> tuple[AdobeCredentials, str | None]:
    token = (os.getenv("ADOBE_ACCESS_TOKEN") or "").strip() or None
    api_key = (os.getenv("ADOBE_API_KEY") or os.getenv("ADOBE_CLIENT_ID") or "").strip()
    client_secret = (os.getenv("ADOBE_CLIENT_SECRET") or "").strip()
    ims_org = (os.getenv("ADOBE_IMS_ORG") or "").strip()
    company_id = (os.getenv("ADOBE_COMPANY_ID") or "").strip()
    ims = (os.getenv("ADOBE_IMS_HOST") or "ims-na1.adobelogin.com").strip()
    scopes = (os.getenv("ADOBE_OAUTH_SCOPES") or DEFAULT_ADOBE_OAUTH_SCOPES).strip()

    if not api_key or not ims_org:
        return AdobeCredentials(
            client_secret=client_secret,
            api_key=api_key,
            ims_org=ims_org,
            technical_account_id="",
            company_id=company_id,
            ims=ims,
            scopes=scopes,
        ), token

    creds = AdobeCredentials(
        client_secret=client_secret,
        api_key=api_key,
        ims_org=ims_org,
        technical_account_id="",
        company_id=company_id,
        ims=ims,
        scopes=scopes,
    )
    return creds, token


def _credentials_from_config(config_id: int) -> tuple[AdobeCredentials, str | None]:
    with Session(engine) as db:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            raise SystemExit(f"config_id {config_id} not found")
        schema = json.loads(config.auto_tag_schema_details or "{}")
    return resolve_adobe_credentials_from_storage(schema), None


async def _list_property_resources(
    service: AutotagService,
    token: str,
    creds: AdobeCredentials,
    property_id: str,
    resource_type: str,
) -> list[dict[str, Any]]:
    headers = service._reactor_request_headers(token, creds)
    url = f"{REACTOR}/properties/{property_id}/{resource_type}"
    rows: list[dict[str, Any]] = []
    page_number = 1

    async with httpx.AsyncClient(timeout=60.0) as client:
        while True:
            response = await service._reactor_request(
                client,
                "GET",
                url,
                headers=headers,
                params={"page[number]": page_number, "page[size]": 100},
            )
            if response.status_code != 200:
                raise SystemExit(
                    f"Failed to list {resource_type}: HTTP {response.status_code}\n"
                    f"{(response.text or '')[:2000]}"
                )
            payload = response.json()
            batch = payload.get("data") or []
            if isinstance(batch, dict):
                batch = [batch]
            rows.extend(item for item in batch if isinstance(item, dict))

            pagination = (payload.get("meta") or {}).get("pagination") or {}
            next_page = pagination.get("next_page")
            if next_page in (None, ""):
                break
            if isinstance(next_page, int):
                page_number = next_page
            elif isinstance(next_page, str) and next_page.isdigit():
                page_number = int(next_page)
            else:
                break
    return rows


def _resource_summary(item: dict[str, Any]) -> dict[str, Any]:
    attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}
    return {
        "id": item.get("id"),
        "type": item.get("type"),
        "name": attrs.get("name"),
        "enabled": attrs.get("enabled"),
        "dirty": attrs.get("dirty"),
    }


async def run(args: argparse.Namespace) -> int:
    property_id = (
        (args.property_id or "").strip()
        or (os.getenv("ADOBE_PROPERTY_ID") or "").strip()
        or DEFAULT_XERA21_PROPERTY_ID
    )
    if not property_id:
        raise SystemExit("Set --property-id or ADOBE_PROPERTY_ID.")

    token_override: str | None = None
    if args.config_id is not None:
        creds, token_override = _credentials_from_config(args.config_id)
        if not (args.property_id or os.getenv("ADOBE_PROPERTY_ID")):
            with Session(engine) as db:
                config = db.get(AutotagConfigureDB, args.config_id)
                schema = json.loads((config.auto_tag_schema_details or "{}") if config else "{}")
            configured_property = resolve_configured_launch_property_id(schema)
            if configured_property:
                property_id = configured_property
    else:
        creds, token_override = _credentials_from_env()

    if not creds.api_key or not creds.ims_org:
        raise SystemExit(
            "Missing Adobe credentials. Use --config-id or set ADOBE_API_KEY/ADOBE_CLIENT_ID "
            "and ADOBE_IMS_ORG (and ADOBE_CLIENT_SECRET unless ADOBE_ACCESS_TOKEN is set)."
        )

    service = AutotagService()
    token = token_override or await service.authenticate(creds)

    print("property_id:", property_id)
    print("ims_org:", creds.ims_org)
    print("dry_run:", args.dry_run)
    print()

    disabled = 0
    skipped = 0
    failed = 0

    for resource_type in RESOURCE_TYPES:
        print(f"=== {resource_type} ===")
        resources = await _list_property_resources(
            service, token, creds, property_id, resource_type
        )
        print(f"found: {len(resources)}")

        for item in resources:
            summary = _resource_summary(item)
            resource_id = str(summary.get("id") or "").strip()
            name = str(summary.get("name") or "").strip()
            enabled = summary.get("enabled")

            if not resource_id:
                continue
            if enabled is False:
                print(f"  SKIP (already disabled): {name} ({resource_id})")
                skipped += 1
                continue

            if args.dry_run:
                print(f"  WOULD DISABLE: {name} ({resource_id})")
                disabled += 1
                continue

            try:
                revision_id = await service.disable_launch_resource_for_rollback(
                    token, creds, resource_type, resource_id
                )
                print(f"  DISABLED: {name} ({resource_id}) -> revision {revision_id}")
                disabled += 1
            except Exception as exc:
                detail = getattr(exc, "detail", str(exc))
                print(f"  FAILED: {name} ({resource_id}) -> {detail}")
                failed += 1

        print()

    print("=== summary ===")
    print("disabled:", disabled)
    print("skipped:", skipped)
    print("failed:", failed)
    if not args.dry_run and disabled:
        print()
        print(
            "Note: changes are saved in Launch but not live until you build and publish "
            "a library to an environment."
        )
    return 1 if failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--property-id",
        default=None,
        help=f"Launch property id (default: ADOBE_PROPERTY_ID or {DEFAULT_XERA21_PROPERTY_ID})",
    )
    parser.add_argument(
        "--config-id",
        type=int,
        default=None,
        help="Load Adobe OAuth credentials from autotag_configure",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List resources that would be disabled without calling Reactor PATCH",
    )
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args)))


if __name__ == "__main__":
    main()
