#!/usr/bin/env python3
"""End-to-end publish test using known data element ids from the property."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime, timezone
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

from core.deploy.orchestrator import AutotagService, resolve_adobe_credentials_from_storage, resolve_configured_launch_property_id
from database import engine
from models import AutotagConfigureDB

DATA_ELEMENT_IDS = [
    "DE0f3e374ed2eb4ba69d1e9155454268ec",
    "DE255c54c351e34bdd8977aad4dc2cd7dd",
    "DEe2c6d4aa1b8f4fe5859f2e69dc6dcea1",
    "DE62bbd7e20c27465eb9813c7698e6ec38",
    "DEc17c31376cb54beb8736954e7a77b095",
    "DE4eb02a1bef16441fab704fadf8edc196",
    "DE17b20b9f442c44efae41f2fa05966890",
    "DEd18f2df213e84cf9993ad6f7ef49f73c",
    "DEb96dfd043f1e4b7888deeae20b8420a1",
    "DEefe1349d4ac943bc8c4a91226fb95b91",
]


async def main() -> int:
    with Session(engine) as db:
        config = db.get(AutotagConfigureDB, 20)
        if not config:
            print("config 20 not found")
            return 1
        schema = json.loads(config.auto_tag_schema_details or "{}")
        creds = resolve_adobe_credentials_from_storage(schema)
        property_id = resolve_configured_launch_property_id(schema)

    service = AutotagService()
    token = await service.authenticate(creds)
    environments = await service.list_property_environments(token, creds, property_id)

    resources = {"rules": [], "data_elements": DATA_ELEMENT_IDS, "extensions": []}
    resources = await service.resolve_launch_library_extension_dependencies(token, creds, resources)
    print("resolved_resources:", json.dumps(resources, indent=2))

    library_name = f"Auto Heal Curl Test {datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    result = await service.publish_launch_library_to_staging(
        token,
        creds,
        property_id,
        environments,
        library_name,
        deploy_resource_ids=resources,
    )
    print("PASS:", json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
