"""Unit tests for GTM container/workspace resolve-or-create helpers."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from core.platform.gtm.resource_resolve import (
    resolve_or_create_container,
    resolve_or_create_workspace,
)


def _json_response(status: int, payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status
    resp.text = str(payload)
    resp.headers = {"content-type": "application/json"}
    resp.json.return_value = payload
    return resp


@pytest.mark.asyncio
async def test_resolve_workspace_creates_when_name_missing():
    list_resp = _json_response(200, {"workspace": [{"workspaceId": "1", "name": "Default Workspace"}]})
    create_resp = _json_response(200, {"workspaceId": "99", "name": "Auto Analytics GTM Integration"})

    client = AsyncMock()
    client.get = AsyncMock(return_value=list_resp)
    client.post = AsyncMock(return_value=create_resp)

    result = await resolve_or_create_workspace(
        access_token="token",
        account_id="acc",
        container_id="ctr",
        workspace_name="Auto Analytics GTM Integration",
        client=client,
    )

    assert result["workspace_id"] == "99"
    assert result["created"] is True
    client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_resolve_workspace_reuses_existing_name():
    list_resp = _json_response(
        200,
        {
            "workspace": [
                {"workspaceId": "1", "name": "Default Workspace"},
                {"workspaceId": "42", "name": "Auto Analytics GTM Integration"},
            ]
        },
    )
    client = AsyncMock()
    client.get = AsyncMock(return_value=list_resp)
    client.post = AsyncMock()

    result = await resolve_or_create_workspace(
        access_token="token",
        account_id="acc",
        container_id="ctr",
        workspace_name="auto analytics gtm integration",
        client=client,
    )

    assert result["workspace_id"] == "42"
    assert result["created"] is False
    client.post.assert_not_called()


@pytest.mark.asyncio
async def test_resolve_workspace_limit_error():
    list_resp = _json_response(
        200,
        {
            "workspace": [
                {"workspaceId": "1", "name": "A"},
                {"workspaceId": "2", "name": "B"},
                {"workspaceId": "3", "name": "C"},
            ]
        },
    )
    client = AsyncMock()
    client.get = AsyncMock(return_value=list_resp)

    with pytest.raises(ValueError, match="Workspace limit exceeded"):
        await resolve_or_create_workspace(
            access_token="token",
            account_id="acc",
            container_id="ctr",
            workspace_name="New One",
            client=client,
        )


@pytest.mark.asyncio
async def test_resolve_container_creates_when_missing():
    list_resp = _json_response(200, {"container": []})
    create_resp = _json_response(201, {"containerId": "777", "name": "Web Container"})
    client = AsyncMock()
    client.get = AsyncMock(return_value=list_resp)
    client.post = AsyncMock(return_value=create_resp)

    result = await resolve_or_create_container(
        access_token="token",
        account_id="acc",
        container_name="Web Container",
        deploy_type="client",
        client=client,
    )

    assert result["container_id"] == "777"
    assert result["created"] is True
