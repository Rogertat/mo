"""Launch configure helpers (Phase 3.6 — extracted from adobe_aep_controller).

Autotag lookup, Reactor property listing, and Reactor property creation.
HTTPException behavior preserved for thin controller wrappers.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException
from sqlmodel import Session

from core.constants.adobe_aep import (
    ACCEPT_HEADER,
    BEARER_PREFIX,
    BEARER_TOKEN_EMPTY_ERROR,
    CONTENT_TYPE_HEADER,
    REACTOR_BASE_URL,
)
from core.constants.messages import AUTOTAG_CONFIG_NOT_FOUND
from models import AutotagDB

logger = logging.getLogger(__name__)


def get_autotag_config(autotag_id: int, db: Session) -> AutotagDB:
    """Get autotag configuration by ID"""
    config = db.get(AutotagDB, autotag_id)
    if not config:
        raise HTTPException(status_code=404, detail=AUTOTAG_CONFIG_NOT_FOUND)
    if not config.is_active:
        raise HTTPException(status_code=400, detail=f"Autotag configuration {autotag_id} is not active")
    return config


async def reactor_list_company_properties(
    company_id: str,
    token_val: str,
    api_key: str,
    ims_org: str,
) -> Dict[str, Any]:
    cid = (company_id or "").strip()
    if not cid:
        raise HTTPException(status_code=400, detail="company_id is required")

    t = (token_val or "").strip()
    if t.startswith(BEARER_PREFIX):
        t = t[len(BEARER_PREFIX) :].strip()
    if not t:
        raise HTTPException(status_code=400, detail=BEARER_TOKEN_EMPTY_ERROR)

    api_key = (api_key or "").strip()
    ims_org = (ims_org or "").strip()
    if not api_key or not ims_org:
        raise HTTPException(status_code=400, detail="api_key and ims_org are required")

    list_path = f"{REACTOR_BASE_URL}/companies/{cid}/properties"
    headers = {
        "Accept": ACCEPT_HEADER,
        "Content-Type": CONTENT_TYPE_HEADER,
        "Authorization": f"Bearer {t}",
        "X-Api-Key": api_key,
        "X-Gw-Ims-Org-Id": ims_org,
    }

    merged: List[Any] = []
    next_url: Optional[str] = None
    page_num = 0
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            while page_num < 80:
                page_num += 1
                if next_url:
                    r = await client.get(next_url, headers=headers)
                else:
                    r = await client.get(
                        list_path,
                        headers=headers,
                        params={"page[number]": 1, "page[size]": 100},
                    )
                if r.status_code != 200:
                    from core.deploy.orchestrator import format_reactor_api_error

                    logger.warning(
                        "Reactor list properties failed: status=%s body=%s",
                        r.status_code,
                        (r.text or "")[:800],
                    )
                    raise HTTPException(
                        status_code=r.status_code,
                        detail=format_reactor_api_error(
                            "Failed to list Adobe Launch properties", r.text or ""
                        ),
                    )
                try:
                    payload = r.json()
                except Exception as exc:
                    logger.error("Reactor list properties invalid JSON: %s", exc)
                    raise HTTPException(status_code=502, detail="Invalid JSON from Reactor")
                chunk = payload.get("data")
                if isinstance(chunk, list):
                    merged.extend(chunk)
                elif isinstance(chunk, dict) and chunk.get("id"):
                    merged.append(chunk)
                links_obj = payload.get("links") if isinstance(payload, dict) else None
                next_url = None
                if isinstance(links_obj, dict):
                    nxt = links_obj.get("next")
                    if isinstance(nxt, str) and nxt.strip():
                        next_url = nxt.strip()
                if not next_url:
                    logger.info(
                        "Reactor properties list merged: count=%s pages=%s",
                        len(merged),
                        page_num,
                    )
                    return {"data": merged, "meta": payload.get("meta"), "links": {}}
            logger.warning(
                "Reactor properties list hit page cap: count=%s pages=%s",
                len(merged),
                page_num,
            )
            return {"data": merged, "meta": {}, "links": {}}
    except HTTPException:
        raise
    except httpx.RequestError as exc:
        logger.error("Reactor list properties connection error: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))


async def create_reactor_property(
    company_id: str,
    bearer_token: str,
    api_key: str,
    name: str,
    domains: List[str],
    platform: str,
    ims_org: Optional[str] = None,
) -> Dict[str, Any]:
    """POST a new Launch property via Reactor. Caller owns session mutation."""
    api_url = f"https://reactor.adobe.io/companies/{company_id}/properties"

    headers = {
        "Authorization": f"Bearer {bearer_token}",
        "X-Api-Key": api_key,
        "Content-Type": CONTENT_TYPE_HEADER,
        "Accept": ACCEPT_HEADER,
    }

    if ims_org:
        headers["X-Gw-Ims-Org-Id"] = ims_org

    # Clean domains before sending to Adobe API
    from core.deploy.orchestrator import AutotagService
    cleaned_domains = [AutotagService.clean_domain(domain) for domain in domains]

    payload = {
        "data": {
            "attributes": {
                "name": name,
                "domains": cleaned_domains,
                "platform": platform,
            },
            "type": "properties",
        }
    }

    logger.info(f"Making request to Adobe API: {api_url}")
    logger.info(f"Headers: {headers}")
    logger.info(f"Payload: {payload}")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            api_url,
            headers=headers,
            json=payload,
            timeout=30.0,
        )

        logger.info(f"Adobe API response status: {response.status_code}")
        logger.info(f"Adobe API response: {response.text}")

        if response.status_code not in (200, 201):
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Adobe Launch API error: {response.text}",
            )

        return response.json()
