"""GTM workspace resolution and entity lookup helpers (deploy / rollback)."""

from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx


MIME_APPLICATION_JSON = "application/json"

WORKSPACE_ID_RE = re.compile(r"/workspaces/(\d+)")
DEFAULT_AUTO_WORKSPACE_NAME = "Auto Analytics Workspace"
MAX_GTM_WORKSPACES = 3


def parse_workspace_id_from_path(path: str) -> Optional[str]:
    raw = str(path or "").strip()
    if not raw:
        return None
    match = WORKSPACE_ID_RE.search(raw)
    if match:
        return match.group(1)
    if raw.isdigit():
        return raw
    return None


def workspace_api_base(account_id: str, container_id: str, workspace_id: str) -> str:
    return (
        "https://tagmanager.googleapis.com/tagmanager/v2/"
        f"accounts/{account_id}/containers/{container_id}/workspaces/{workspace_id}"
    )


def container_api_base(account_id: str, container_id: str) -> str:
    return (
        "https://tagmanager.googleapis.com/tagmanager/v2/"
        f"accounts/{account_id}/containers/{container_id}"
    )


def get_live_container_version_id(
    client: httpx.Client,
    headers: Dict[str, str],
    account_id: str,
    container_id: str,
) -> Optional[str]:
    """Return the currently live/published container version id, if any."""
    base = container_api_base(account_id, container_id)
    live_resp = client.get(f"{base}/environments/live", headers=headers)
    if live_resp.status_code == 200:
        data = (
            live_resp.json()
            if live_resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON)
            else {}
        )
        version_id = str(
            data.get("containerVersionId")
            or ((data.get("containerVersion") or {}).get("containerVersionId"))
            or ""
        ).strip()
        if version_id:
            return version_id

    headers_resp = client.get(f"{base}/version_headers", headers=headers)
    if headers_resp.status_code != 200:
        return None
    payload = (
        headers_resp.json()
        if headers_resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON)
        else {}
    )
    best_id = None
    best_num = -1
    for item in payload.get("containerVersionHeader") or []:
        if not isinstance(item, dict) or item.get("deleted"):
            continue
        version_id = str(item.get("containerVersionId") or "").strip()
        if not version_id:
            continue
        try:
            num = int(item.get("num") or 0)
        except (TypeError, ValueError):
            num = 0
        if num >= best_num:
            best_num = num
            best_id = version_id
    return best_id


def republish_container_version(
    client: httpx.Client,
    headers: Dict[str, str],
    account_id: str,
    container_id: str,
    version_id: str,
) -> str:
    """Republish an existing container version (Option B / pre_snapshot restore)."""
    version_id = str(version_id or "").strip()
    if not version_id:
        raise RuntimeError("GTM pre_snapshot version_id is required to republish")
    publish_path = f"accounts/{account_id}/containers/{container_id}/versions/{version_id}"
    publish_resp = client.post(
        f"https://tagmanager.googleapis.com/tagmanager/v2/{publish_path}:publish",
        headers=headers,
        json={},
    )
    if publish_resp.status_code not in (200, 201):
        raise RuntimeError(
            f"GTM version republish failed: {publish_resp.status_code} {publish_resp.text}"
        )
    return version_id


def apply_workspace_to_schema(schema: Dict[str, Any], workspace_id: str) -> Dict[str, Any]:
    wid = str(workspace_id or "").strip()
    if wid:
        schema["gtm_workspace_id"] = wid
    return schema


def extract_post_publish_workspace_id(version_data: Dict[str, Any]) -> Optional[str]:
    if not isinstance(version_data, dict):
        return None
    new_ws = str(version_data.get("newWorkspacePath") or "").strip()
    return parse_workspace_id_from_path(new_ws)


def list_container_workspaces(
    client: httpx.Client,
    headers: Dict[str, str],
    account_id: str,
    container_id: str,
) -> List[Dict[str, Any]]:
    url = f"{container_api_base(account_id, container_id)}/workspaces"
    resp = client.get(url, headers=headers)
    if resp.status_code != 200:
        return []
    data = resp.json() if resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON) else {}
    items = data.get("workspace", []) if isinstance(data, dict) else []
    return items if isinstance(items, list) else []


def workspace_is_editable(
    client: httpx.Client,
    headers: Dict[str, str],
    account_id: str,
    container_id: str,
    workspace_id: str,
) -> bool:
    base = workspace_api_base(account_id, container_id, workspace_id)
    ws_resp = client.get(base, headers=headers)
    if ws_resp.status_code != 200:
        return False

    tags_resp = client.get(f"{base}/tags", headers=headers, params={"pageSize": 1})
    if tags_resp.status_code == 200:
        return True
    if tags_resp.status_code in (403, 404):
        return False
    text = tags_resp.text.lower()
    if tags_resp.status_code == 400 and "submitted" in text:
        return False
    return False


def resolve_editable_workspace_id(
    client: httpx.Client,
    headers: Dict[str, str],
    account_id: str,
    container_id: str,
    preferred_ids: Optional[List[str]] = None,
) -> str:
    seen: set = set()
    candidates: List[str] = []

    for raw in preferred_ids or []:
        wid = str(raw or "").strip()
        if wid and wid not in seen:
            seen.add(wid)
            candidates.append(wid)

    workspaces = list_container_workspaces(client, headers, account_id, container_id)

    def sort_key(item: Dict[str, Any]) -> int:
        try:
            return int(str(item.get("workspaceId") or "0"))
        except ValueError:
            return 0

    default_workspaces = [
        ws
        for ws in workspaces
        if str(ws.get("name") or "").strip().lower() == "default workspace"
    ]
    other_workspaces = [
        ws for ws in workspaces if ws not in default_workspaces
    ]
    for ws in sorted(default_workspaces, key=sort_key, reverse=True) + sorted(
        other_workspaces, key=sort_key, reverse=True
    ):
        wid = str(ws.get("workspaceId") or "").strip()
        if wid and wid not in seen:
            seen.add(wid)
            candidates.append(wid)

    for wid in candidates:
        if workspace_is_editable(client, headers, account_id, container_id, wid):
            return wid

    raise RuntimeError(
        "No editable GTM workspace found. Open Google Tag Manager and ensure the container "
        "has an active Default Workspace, or reconnect GTM with the current workspace ID."
    )


def create_container_workspace(
    client: httpx.Client,
    headers: Dict[str, str],
    account_id: str,
    container_id: str,
    *,
    name: str,
    description: str = "Created by Auto Analytics GTM Auto Heal",
) -> str:
    workspaces = list_container_workspaces(client, headers, account_id, container_id)
    if len(workspaces) >= MAX_GTM_WORKSPACES:
        raise RuntimeError(
            "GTM workspace limit exceeded (maximum 3). "
            "Delete an unused workspace in Google Tag Manager and retry Auto Heal."
        )

    workspace_name = str(name or DEFAULT_AUTO_WORKSPACE_NAME).strip() or DEFAULT_AUTO_WORKSPACE_NAME
    existing_names = {
        str(item.get("name") or "").strip().lower() for item in workspaces
    }
    if workspace_name.lower() in existing_names:
        workspace_name = f"{workspace_name} {int(time.time())}"

    url = f"{container_api_base(account_id, container_id)}/workspaces"
    resp = client.post(
        url,
        headers=headers,
        json={
            "name": workspace_name,
            "description": description,
        },
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(
            f"GTM workspace creation failed: {resp.status_code} {resp.text}"
        )
    data = resp.json() if resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON) else {}
    workspace_id = str(data.get("workspaceId") or "").strip()
    if not workspace_id:
        raise RuntimeError("GTM workspace created but workspaceId missing in response")
    return workspace_id


def resolve_or_create_deploy_workspace(
    client: httpx.Client,
    headers: Dict[str, str],
    account_id: str,
    container_id: str,
    *,
    preferred_workspace_id: Optional[str] = None,
    preferred_workspace_ids: Optional[List[str]] = None,
    preferred_workspace_name: Optional[str] = None,
) -> Tuple[str, bool]:
    """
    Return an editable workspace for deploy/rollback.
    Reuses saved ID when valid; otherwise picks newest editable workspace or creates one.
    """
    preferred: List[str] = []
    seen: set = set()
    single = str(preferred_workspace_id or "").strip()
    if single:
        seen.add(single)
        preferred.append(single)
    for raw in preferred_workspace_ids or []:
        wid = str(raw or "").strip()
        if wid and wid not in seen:
            seen.add(wid)
            preferred.append(wid)

    try:
        workspace_id = resolve_editable_workspace_id(
            client,
            headers,
            account_id,
            container_id,
            preferred,
        )
        ws_resp = client.get(
            workspace_api_base(account_id, container_id, workspace_id),
            headers=headers,
        )
        if ws_resp.status_code == 200:
            return workspace_id, False
    except RuntimeError:
        pass

    workspace_id = create_container_workspace(
        client,
        headers,
        account_id,
        container_id,
        name=preferred_workspace_name or DEFAULT_AUTO_WORKSPACE_NAME,
    )
    ws_resp = client.get(
        workspace_api_base(account_id, container_id, workspace_id),
        headers=headers,
    )
    if ws_resp.status_code != 200:
        raise RuntimeError(
            f"GTM workspace created but verification failed: {ws_resp.status_code} {ws_resp.text}"
        )
    return workspace_id, True


def fetch_entities_by_name(
    client: httpx.Client,
    headers: Dict[str, str],
    base: str,
) -> Dict[str, Dict[str, Dict[str, str]]]:
    """Return {tags|triggers|variables: {name: {id, name}}}."""
    out: Dict[str, Dict[str, Dict[str, str]]] = {
        "tags": {},
        "triggers": {},
        "variables": {},
    }
    mapping = [
        ("tags", "tag", "tagId"),
        ("triggers", "trigger", "triggerId"),
        ("variables", "variable", "variableId"),
    ]
    for bucket, collection_key, id_key in mapping:
        resp = client.get(f"{base}/{bucket}", headers=headers)
        if resp.status_code != 200:
            continue
        data = resp.json() if resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON) else {}
        for item in data.get(collection_key, []) or []:
            name = str(item.get("name") or "").strip()
            entity_id = str(item.get(id_key) or "").strip()
            if name and entity_id:
                out[bucket][name] = {"id": entity_id, "name": name}
        time.sleep(2.1)
    return out


def resolve_entity_id_for_delete(
    entities_by_name: Dict[str, Dict[str, Dict[str, str]]],
    entity_type: str,
    manifest_item: Dict[str, Any],
) -> Optional[str]:
    name = str(manifest_item.get("name") or "").strip()
    if name and name in (entities_by_name.get(entity_type) or {}):
        return entities_by_name[entity_type][name]["id"]
    stale_id = str(manifest_item.get("id") or "").strip()
    return stale_id or None


def publish_workspace_version(
    client: httpx.Client,
    headers: Dict[str, str],
    base: str,
    account_id: str,
    container_id: str,
    *,
    version_label: str,
) -> Tuple[str, Optional[str]]:
    version_resp = client.post(
        f"{base}:create_version",
        headers=headers,
        json={"name": version_label},
    )
    if version_resp.status_code not in (200, 201):
        raise RuntimeError(
            f"Version creation failed: {version_resp.status_code} {version_resp.text}"
        )
    version_data = (
        version_resp.json()
        if version_resp.headers.get("content-type", "").startswith(MIME_APPLICATION_JSON)
        else {}
    )
    new_workspace_id = extract_post_publish_workspace_id(
        version_data if isinstance(version_data, dict) else {}
    )
    container_version = (
        version_data.get("containerVersion", {})
        if isinstance(version_data, dict)
        else {}
    )
    version_id = str(container_version.get("containerVersionId", "")).strip()
    if not version_id:
        version_path = str(container_version.get("path", "")).strip()
        if version_path:
            version_id = version_path.split("/")[-1]
    if not version_id:
        raise RuntimeError("Version created but version id not found in GTM response")

    publish_path = (
        str(container_version.get("path") or "")
        .replace("https://tagmanager.googleapis.com/tagmanager/v2/", "")
        .strip("/")
    )
    if not publish_path:
        publish_path = f"accounts/{account_id}/containers/{container_id}/versions/{version_id}"

    publish_resp = client.post(
        f"https://tagmanager.googleapis.com/tagmanager/v2/{publish_path}:publish",
        headers=headers,
        json={},
    )
    if publish_resp.status_code not in (200, 201):
        raise RuntimeError(
            f"Publish failed: {publish_resp.status_code} {publish_resp.text}"
        )
    return version_id, new_workspace_id


def persist_workspace_on_config(
    config: Any,
    workspace_id: str,
    *,
    deploy_manifest: Optional[Dict[str, Any]] = None,
) -> None:
    wid = str(workspace_id or "").strip()
    if not wid:
        return
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}
    apply_workspace_to_schema(schema, wid)
    config.auto_tag_schema_details = json.dumps(schema)
    if isinstance(deploy_manifest, dict):
        deploy_manifest["post_publish_workspace_id"] = wid
