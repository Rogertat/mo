"""Resolve or create GTM containers/workspaces during App Integrations / wizard setup."""

from __future__ import annotations

from typing import Any, Dict, Optional

import httpx


MIME_APPLICATION_JSON = "application/json"

GTM_API_BASE = "https://tagmanager.googleapis.com/tagmanager/v2"
MAX_GTM_WORKSPACES = 3


def _auth_headers(access_token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": MIME_APPLICATION_JSON,
    }


async def resolve_or_create_container(
    *,
    access_token: str,
    account_id: str,
    container_id: Optional[str] = None,
    container_name: Optional[str] = None,
    deploy_type: str = "client",
    tagging_server_url: Optional[str] = None,
    client: Optional[httpx.AsyncClient] = None,
) -> Dict[str, Any]:
    """Return ``{container_id, name, created}`` — reuse by id/name or create by name."""
    aid = str(account_id or "").strip()
    requested_id = str(container_id or "").strip()
    requested_name = str(container_name or "").strip()
    if not aid:
        raise ValueError("account_id is required")
    if not requested_id and not requested_name:
        raise ValueError("Either container ID or container name is required")

    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=30.0)
    try:
        containers_url = f"{GTM_API_BASE}/accounts/{aid}/containers"
        resp = await http.get(containers_url, headers=_auth_headers(access_token))
        if resp.status_code != 200:
            raise RuntimeError(f"Failed to fetch containers: {resp.status_code} {resp.text}")
        containers = (resp.json() or {}).get("container", []) or []

        if requested_id:
            match = next(
                (
                    c
                    for c in containers
                    if str(c.get("containerId", "")).strip() == requested_id
                ),
                None,
            )
            if not match:
                raise ValueError(
                    f"Provided container ID '{requested_id}' not found in selected account."
                )
            return {
                "container_id": requested_id,
                "name": str(match.get("name") or "").strip() or requested_id,
                "created": False,
            }

        existing = next(
            (
                c
                for c in containers
                if str(c.get("name", "")).strip().lower() == requested_name.lower()
            ),
            None,
        )
        if existing and existing.get("containerId"):
            cid = str(existing.get("containerId")).strip()
            return {
                "container_id": cid,
                "name": str(existing.get("name") or "").strip() or requested_name,
                "created": False,
            }

        payload: Dict[str, Any] = {
            "name": requested_name,
            "usageContext": ["server"] if deploy_type == "server" else ["web"],
        }
        tagging = str(tagging_server_url or "").strip()
        if deploy_type == "server" and tagging:
            payload["taggingServerUrls"] = [tagging]

        create_resp = await http.post(
            containers_url,
            headers=_auth_headers(access_token),
            json=payload,
        )
        if create_resp.status_code not in (200, 201):
            raise RuntimeError(
                f"Container creation failed: {create_resp.status_code} {create_resp.text}"
            )
        created = create_resp.json() if create_resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON) else {}
        cid = str(created.get("containerId") or "").strip()
        if not cid:
            raise RuntimeError("Container created but containerId missing in response")
        return {
            "container_id": cid,
            "name": str(created.get("name") or "").strip() or requested_name,
            "created": True,
        }
    finally:
        if owns_client:
            await http.aclose()


async def resolve_or_create_workspace(
    *,
    access_token: str,
    account_id: str,
    container_id: str,
    workspace_id: Optional[str] = None,
    workspace_name: Optional[str] = None,
    client: Optional[httpx.AsyncClient] = None,
) -> Dict[str, Any]:
    """Return ``{workspace_id, name, created}`` — reuse by id/name or create by name."""
    aid = str(account_id or "").strip()
    cid = str(container_id or "").strip()
    requested_id = str(workspace_id or "").strip()
    requested_name = str(workspace_name or "").strip()
    if not aid:
        raise ValueError("account_id is required")
    if not cid:
        raise ValueError("container_id is required")
    if not requested_id and not requested_name:
        raise ValueError("Either workspace ID or workspace name is required")

    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=30.0)
    try:
        ws_url = f"{GTM_API_BASE}/accounts/{aid}/containers/{cid}/workspaces"
        resp = await http.get(ws_url, headers=_auth_headers(access_token))
        if resp.status_code != 200:
            raise RuntimeError(f"Failed to fetch workspaces: {resp.status_code} {resp.text}")
        workspaces = (resp.json() or {}).get("workspace", []) or []

        if requested_id:
            match = next(
                (
                    w
                    for w in workspaces
                    if str(w.get("workspaceId", "")).strip() == requested_id
                ),
                None,
            )
            if not match:
                raise ValueError(
                    f"Provided workspace ID '{requested_id}' not found in the selected container."
                )
            return {
                "workspace_id": requested_id,
                "name": str(match.get("name") or "").strip() or requested_id,
                "created": False,
            }

        existing = next(
            (
                w
                for w in workspaces
                if str(w.get("name", "")).strip().lower() == requested_name.lower()
            ),
            None,
        )
        if existing and existing.get("workspaceId"):
            wid = str(existing.get("workspaceId")).strip()
            return {
                "workspace_id": wid,
                "name": str(existing.get("name") or "").strip() or requested_name,
                "created": False,
            }

        if len(workspaces) >= MAX_GTM_WORKSPACES:
            raise ValueError(
                "Workspace limit exceeded (maximum 3). "
                "Please delete any workspace from GTM and try again."
            )

        create_resp = await http.post(
            ws_url,
            headers=_auth_headers(access_token),
            json={
                "name": requested_name,
                "description": "Created by Auto Analytics GTM Integration",
            },
        )
        if create_resp.status_code not in (200, 201):
            raise RuntimeError(
                f"Workspace creation failed: {create_resp.status_code} {create_resp.text}"
            )
        created = (
            create_resp.json()
            if create_resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON)
            else {}
        )
        wid = str(created.get("workspaceId") or "").strip()
        if not wid:
            raise RuntimeError("Workspace created but workspaceId missing in response")
        return {
            "workspace_id": wid,
            "name": str(created.get("name") or "").strip() or requested_name,
            "created": True,
        }
    finally:
        if owns_client:
            await http.aclose()
