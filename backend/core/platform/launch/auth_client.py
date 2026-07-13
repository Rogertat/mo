"""Launch IMS auth client (Phase 3.6 — extracted from adobe_aep_controller).

``AdobeAuthService`` remains the public name for existing call sites;
``LaunchAuthClient`` is the architecture §5 / Appendix F.3 alias.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict

import httpx
from fastapi import HTTPException

from models import AutotagDB

# In-memory token cache (shared with token-status routes via this module).
token_storage: Dict[str, Any] = {}


class LaunchAuthClient:
    """Fetch and cache Adobe IMS access tokens for Reactor / AEP configure flows."""

    @staticmethod
    async def get_access_token(autotag_config: AutotagDB) -> str:
        if LaunchAuthClient._is_token_valid(autotag_config.id):
            return token_storage[f"token_{autotag_config.id}"]["access_token"]
        return await LaunchAuthClient._fetch_new_token(autotag_config)

    @staticmethod
    async def get_access_token_dynamic(token_params: Any) -> str:
        token_key = f"dynamic_token_{token_params.api_key}"
        if LaunchAuthClient._is_dynamic_token_valid(token_key):
            return token_storage[token_key]["access_token"]
        return await LaunchAuthClient._fetch_new_token_dynamic(token_params)

    @staticmethod
    def _is_token_valid(config_id: int) -> bool:
        token_key = f"token_{config_id}"
        if token_key not in token_storage:
            return False
        expires_at = token_storage[token_key].get("expires_at")
        if not expires_at:
            return False
        return datetime.now() < expires_at

    @staticmethod
    def _is_dynamic_token_valid(token_key: str) -> bool:
        if token_key not in token_storage:
            return False
        expires_at = token_storage[token_key].get("expires_at")
        if not expires_at:
            return False
        return datetime.now() < expires_at

    @staticmethod
    async def _fetch_new_token(autotag_config: AutotagDB) -> str:
        params = {
            "grant_type": "client_credentials",
            "client_id": autotag_config.client_id,
            "client_secret": autotag_config.client_secret,
            "scope": autotag_config.scopes,
        }
        ims_url = "https://ims-na1.adobelogin.com/ims/token/v2"
        async with httpx.AsyncClient() as client:
            response = await client.post(
                ims_url,
                params=params,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if response.status_code != 200:
                raise HTTPException(
                    status_code=401,
                    detail=f"OAuth authentication failed: {response.text}",
                )
            token_data = response.json()
            expires_at = datetime.now() + timedelta(seconds=token_data["expires_in"] - 300)
            token_key = f"token_{autotag_config.id}"
            token_storage[token_key] = {
                "access_token": token_data["access_token"],
                "token_type": token_data["token_type"],
                "expires_in": token_data["expires_in"],
                "expires_at": expires_at,
            }
            return token_data["access_token"]

    @staticmethod
    async def _fetch_new_token_dynamic(token_params: Any) -> str:
        form_body = {
            "grant_type": "client_credentials",
            "client_id": token_params.api_key,
            "client_secret": token_params.client_secret,
            "scope": token_params.scopes,
        }
        ims_token_url = f"{token_params.ims}/ims/token/v3"
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                ims_token_url,
                data=form_body,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if response.status_code != 200:
                raise HTTPException(
                    status_code=401,
                    detail=f"OAuth authentication failed: {response.text}",
                )
            token_data = response.json()
            expires_at = datetime.now() + timedelta(seconds=token_data["expires_in"] - 300)
            token_key = f"dynamic_token_{token_params.api_key}"
            token_storage[token_key] = {
                "access_token": token_data["access_token"],
                "token_type": token_data["token_type"],
                "expires_in": token_data["expires_in"],
                "expires_at": expires_at,
                "client_id": token_params.api_key,
                "ims": token_params.ims,
            }
            return token_data["access_token"]


# Backward-compatible name used throughout adobe_aep_controller.
AdobeAuthService = LaunchAuthClient

__all__ = ["AdobeAuthService", "LaunchAuthClient", "token_storage"]
