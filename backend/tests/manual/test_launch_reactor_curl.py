#!/usr/bin/env python3
"""Exercise Adobe IMS + Reactor with saved autotag config (curl-equivalent)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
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

import httpx
from sqlmodel import Session, select

from core.deploy.orchestrator import (
    AutotagService,
    format_reactor_api_error,
    resolve_adobe_credentials_from_storage,
    resolve_configured_launch_property_id,
)
from database import SQLALCHEMY_DATABASE_URL, engine
from models import AutotagConfigureDB


def _redact(value: str, keep: int = 8) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) <= keep:
        return text
    return f"{text[:keep]}..."


def _print_curl(method: str, url: str, headers: dict[str, str], body: str | None = None) -> None:
    print(f"\n# curl equivalent\n# {method} {url}")
    parts = [f"curl.exe -s -X {method.upper()} \"{url}\""]
    for key, val in headers.items():
        if key.lower() == "authorization":
            parts.append(f"  -H \"{key}: Bearer <ACCESS_TOKEN>\"")
        else:
            parts.append(f"  -H \"{key}: {val}\"")
    if body is not None:
        parts.append(f"  --data-urlencode \"grant_type=client_credentials\"")
        parts.append(f"  --data-urlencode \"client_id=<CLIENT_ID>\"")
        parts.append(f"  --data-urlencode \"client_secret=<CLIENT_SECRET>\"")
        parts.append(f"  --data-urlencode \"scope=<SCOPES>\"")
    print(" \\\n".join(parts))


async def run(config_id: int) -> int:
    print("database:", SQLALCHEMY_DATABASE_URL.split("@")[-1] if "@" in SQLALCHEMY_DATABASE_URL else SQLALCHEMY_DATABASE_URL)

    with Session(engine) as db:
        config = db.get(AutotagConfigureDB, config_id)
        if not config:
            rows = db.exec(select(AutotagConfigureDB).order_by(AutotagConfigureDB.id.desc()).limit(5)).all()
            print(f"config_id {config_id} not found")
            if rows:
                print("latest configs:")
                for row in rows:
                    print(f"  id={row.id} project_id={row.project_id} implementation_id={row.implementation_id}")
            return 1
        schema = json.loads(config.auto_tag_schema_details or "{}")
        creds = resolve_adobe_credentials_from_storage(schema)
        property_id = resolve_configured_launch_property_id(schema)

    print("\n=== Saved configuration (redacted) ===")
    print("config_id:", config_id)
    print("project_id:", config.project_id)
    print("property_id:", property_id)
    print("client_id:", _redact(creds.api_key))
    print("ims_org:", creds.ims_org)
    print("company_id:", creds.company_id)
    print("ims_host:", creds.ims)
    print("has_client_secret:", bool(creds.client_secret))

    ims_url = f"https://{creds.ims}/ims/token/v3"
    print("\n=== 1) IMS token ===")
    _print_curl("POST", ims_url, {"Content-Type": "application/x-www-form-urlencoded"}, body="1")
    async with httpx.AsyncClient(timeout=60.0) as client:
        token_resp = await client.post(
            ims_url,
            data={
                "grant_type": "client_credentials",
                "client_id": creds.api_key,
                "client_secret": creds.client_secret,
                "scope": creds.scopes,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
    print("status:", token_resp.status_code)
    if token_resp.status_code != 200:
        print("body:", (token_resp.text or "")[:800])
        return 2

    token = (token_resp.json() or {}).get("access_token", "")
    print("access_token:", _redact(token, 16))
    if not token:
        print("missing access_token")
        return 2

    reactor_headers = {
        "Accept": "application/vnd.api+json;revision=1",
        "Authorization": f"Bearer {token}",
        "X-Api-Key": creds.api_key,
        "X-Gw-Ims-Org-Id": creds.ims_org,
    }

    print("\n=== 2) GET /companies ===")
    companies_url = "https://reactor.adobe.io/companies"
    _print_curl("GET", companies_url, reactor_headers)
    async with httpx.AsyncClient(timeout=60.0) as client:
        companies_resp = await client.get(companies_url, headers=reactor_headers)
    print("status:", companies_resp.status_code)
    if companies_resp.status_code != 200:
        print("error:", format_reactor_api_error("companies", companies_resp.text or ""))
    else:
        rows = (companies_resp.json() or {}).get("data") or []
        if isinstance(rows, dict):
            rows = [rows]
        print("company_count:", len(rows))
        for row in rows[:5]:
            if isinstance(row, dict):
                attrs = row.get("attributes") if isinstance(row.get("attributes"), dict) else {}
                print(
                    " -",
                    row.get("id"),
                    "| org_id:",
                    attrs.get("org_id"),
                    "| name:",
                    attrs.get("name"),
                )

    print("\n=== 3) GET /companies/{company_id}/properties (old deploy path) ===")
    list_url = (
        f"https://reactor.adobe.io/companies/{creds.company_id}/properties"
        "?page[size]=1&page[number]=1"
    )
    _print_curl("GET", list_url, reactor_headers)
    async with httpx.AsyncClient(timeout=60.0) as client:
        list_resp = await client.get(list_url, headers=reactor_headers)
    print("status:", list_resp.status_code)
    if list_resp.status_code != 200:
        print("error:", format_reactor_api_error("company properties", list_resp.text or ""))
    else:
        chunk = (list_resp.json() or {}).get("data")
        count = len(chunk) if isinstance(chunk, list) else (1 if chunk else 0)
        print("properties_on_first_page:", count)

    if property_id:
        print("\n=== 4) GET /properties/{property_id} (new deploy path) ===")
        prop_url = f"https://reactor.adobe.io/properties/{property_id}"
        _print_curl("GET", prop_url, reactor_headers)
        async with httpx.AsyncClient(timeout=60.0) as client:
            prop_resp = await client.get(prop_url, headers=reactor_headers)
        print("status:", prop_resp.status_code)
        if prop_resp.status_code != 200:
            print("error:", format_reactor_api_error("property", prop_resp.text or ""))
        else:
            pdata = (prop_resp.json() or {}).get("data") or {}
            attrs = pdata.get("attributes") if isinstance(pdata.get("attributes"), dict) else {}
            rel = pdata.get("relationships") if isinstance(pdata.get("relationships"), dict) else {}
            company_rel = rel.get("company") if isinstance(rel.get("company"), dict) else {}
            company_data = company_rel.get("data") if isinstance(company_rel.get("data"), dict) else {}
            print("property_name:", attrs.get("name"))
            print("property_company:", company_data.get("id"))

    print("\n=== 5) verify_launch_deploy_access (app preflight) ===")
    service = AutotagService()
    try:
        await service.verify_launch_deploy_access(creds, property_id=property_id or None)
        print("result: PASS")
        return 0
    except Exception as exc:
        detail = getattr(exc, "detail", str(exc))
        print("result: FAIL")
        print("detail:", detail)
        return 3


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-id", type=int, default=20)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.config_id)))


if __name__ == "__main__":
    main()
