#!/usr/bin/env python3
"""Inspect Adobe Launch extensions via curl (uses config credentials from DB)."""

from __future__ import annotations

import argparse
import asyncio
import json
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

from sqlmodel import Session

from core.deploy.orchestrator import (
    AutotagService,
    describe_launch_resource_publish_state,
    launch_extension_revision_is_upstream_baseline,
    launch_resource_origin_id,
    resolve_adobe_credentials_from_storage,
    resolve_configured_launch_property_id,
)
from database import engine
from models import AutotagConfigureDB

REACTOR = "https://reactor.adobe.io"


def curl_get(url: str, headers: dict[str, str]) -> tuple[str, dict]:
    args = ["curl.exe", "-sS", "--globoff", "-w", "\nHTTP_STATUS:%{http_code}", url]
    for key, value in headers.items():
        args.extend(["-H", f"{key}: {value}"])
    print(f"\n### curl GET {url}")
    out = subprocess.check_output(args, text=True, stderr=subprocess.STDOUT)
    if "HTTP_STATUS:" in out:
        body, status_line = out.rsplit("HTTP_STATUS:", 1)
        status = status_line.strip()
    else:
        body, status = out, "?"
    print("status:", status)
    try:
        data = json.loads(body)
        print(json.dumps(data, indent=2)[:8000])
        return status, data
    except json.JSONDecodeError:
        print(body[:4000])
        return status, {}


async def run(
    config_id: int,
    *,
    build_id: str,
    library_id: str,
    ext_revision: str,
    ext_head: str,
    ext2_revision: str,
    ext2_head: str,
) -> int:
    with Session(engine) as db:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            print(f"config_id {config_id} not found")
            return 1
        schema = json.loads(config.auto_tag_schema_details or "{}")
        creds = resolve_adobe_credentials_from_storage(schema)
        property_id = resolve_configured_launch_property_id(schema)

    service = AutotagService()
    token = await service.authenticate(creds)
    headers = service._reactor_request_headers(token, creds)

    print("=== CONFIG ===")
    print("config_id:", config_id)
    print("property_id:", property_id)

    print("\n=== 1) PROPERTY EXTENSIONS ===")
    curl_get(f"{REACTOR}/properties/{property_id}/extensions?page%5Bsize%5D=50", headers)

    for label, ext_id in (
        ("analytics_revision", ext_revision),
        ("analytics_head", ext_head),
        ("datalayer_revision", ext2_revision),
        ("datalayer_head", ext2_head),
    ):
        print(f"\n=== 2) EXTENSION {label}: {ext_id} ===")
        _, payload = curl_get(f"{REACTOR}/extensions/{ext_id}", headers)
        data = payload.get("data") or {}
        attrs = data.get("attributes") or {}
        print(
            "summary:",
            json.dumps(
                {
                    "id": data.get("id"),
                    "name": attrs.get("name"),
                    "dirty": attrs.get("dirty"),
                    "revision_number": attrs.get("revision_number"),
                    "delegate_descriptor_id": attrs.get("delegate_descriptor_id"),
                    "enabled": attrs.get("enabled"),
                },
                indent=2,
            ),
        )

    for label, head_id in (("analytics", ext_head), ("datalayer", ext2_head)):
        print(f"\n=== 3) REVISIONS for {label} head {head_id} ===")
        curl_get(f"{REACTOR}/extensions/{head_id}/revisions", headers)

    if build_id:
        print(f"\n=== 4) BUILD {build_id} ===")
        curl_get(f"{REACTOR}/builds/{build_id}", headers)

    if library_id:
        print(f"\n=== 5) LIBRARY {library_id} ===")
        curl_get(f"{REACTOR}/libraries/{library_id}", headers)
        print(f"\n=== 6) LIBRARY EXTENSIONS ===")
        curl_get(f"{REACTOR}/libraries/{library_id}/extensions", headers)

    print("\n=== 7) UPSTREAM BASELINE CHECK (app logic) ===")
    for label, ext_id in (("analytics_revision", ext_revision), ("analytics_head", ext_head)):
        payload = await service.get_launch_resource(token, creds, "extensions", ext_id)
        data = payload.get("data") or {}
        head_id = launch_resource_origin_id(data)
        head_payload = payload
        if head_id != str(data.get("id") or "").strip():
            head_payload = await service.get_launch_resource(token, creds, "extensions", head_id)
        head_data = head_payload.get("data") or {}
        head_attrs = head_data.get("attributes") or {}
        existing = await service._launch_resource_existing_revisions_if_needed(
            token, creds, "extensions", head_id, head_attrs
        )
        state = describe_launch_resource_publish_state(head_data, existing_revisions=existing)
        upstream = launch_extension_revision_is_upstream_baseline(
            head_data, existing_revisions=existing
        )
        print(
            label,
            json.dumps(
                {"head_id": head_id, "upstream_baseline": upstream, "publish_state": state},
                indent=2,
            ),
        )

    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-id", type=int, default=23)
    parser.add_argument("--build-id", default="BL83ea23f67cf843c0891f5335c2a6d917")
    parser.add_argument("--library-id", default="LB8424e130f6d9475d98e1be60e738cffb")
    parser.add_argument("--ext-revision", default="EXaa3cf3dd4ea54aafaa5061292fc3c6bd")
    parser.add_argument("--ext-head", default="EX25cf627ffa7d45db9ec221521c4fa462")
    parser.add_argument("--ext2-revision", default="EXbd2bfec5b77744fcb73034b67988032f")
    parser.add_argument("--ext2-head", default="EXd2f574687291437fb13095e472679c7a")
    args = parser.parse_args()
    raise SystemExit(
        asyncio.run(
            run(
                args.config_id,
                build_id=args.build_id,
                library_id=args.library_id,
                ext_revision=args.ext_revision,
                ext_head=args.ext_head,
                ext2_revision=args.ext2_revision,
                ext2_head=args.ext2_head,
            )
        )
    )


if __name__ == "__main__":
    main()
