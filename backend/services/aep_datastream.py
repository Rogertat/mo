"""AEP datastream (Edge Config) creation + dataset binding — the "data link" (WBS 1.5).

Builds the missing piece of the Web SDK cloud setup: a **datastream** with the
**Adobe Experience Platform service enabled** and the **Web Event dataset bound** as
the event dataset (``POST /data/core/edge/configs``). The substantive part is the
binding + enablement, not just create; creation is idempotent (reuse by name).

The pure payload/parse helpers here are unit-tested; the HTTP call lives in
``AutotagService.create_aep_datastream`` (same pattern as the other ``create_aep_*``
funcs) and is exercised via a mocked transport. ``RealAEPClient.create_datastream``
delegates to it; ``MockAEPClient`` returns a placeholder.

NOTE: built to the documented Adobe Edge Config spec but **not yet validated against a
live sandbox** (AEP Platform = 403 today). Parsers tolerate several response shapes;
per the risk register, validate with one read-only live call before enabling live writes.
"""

from __future__ import annotations

from typing import Any, Dict, List
from urllib.parse import parse_qs, urlparse

DATASTREAM_ENDPOINT = "https://platform.adobe.io/data/core/edge/configs"
# Data Collection UI + alloy extension list datastreams here (not platform.adobe.io).
DATASTREAM_LIST_ENDPOINT = (
    "https://edge.adobe.io/metadata/namespaces/edge/datasets/datastreams/records/"
)
# edge.adobe.io metadata rejects the user's Adobe IO client id; Launch/alloy use this key.
EDGE_METADATA_API_KEY = "Activation-DTM"
AEP_SERVICE_KEY = "com_adobe_experience_platform"


def build_edge_metadata_list_headers(
    access_token: str,
    ims_org: str,
    sandbox_name: str,
) -> Dict[str, str]:
    """Headers for ``GET edge.adobe.io/.../datastreams/records/`` (alloy extension pattern)."""
    return {
        "Authorization": f"Bearer {access_token}",
        "x-api-key": EDGE_METADATA_API_KEY,
        "x-gw-ims-org-id": ims_org,
        "x-sandbox-name": sandbox_name,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def build_aep_service_settings(dataset_id: str, *, schema_id: str = "") -> Dict[str, Any]:
    """Enable the AEP service on a datastream and bind the Web Event dataset.

    This is the substance of the "data link": ``enabled`` + the event ``datasetId``.
    """
    event: Dict[str, Any] = {"datasetId": str(dataset_id or "")}
    if schema_id:
        event["schemaId"] = schema_id
    return {
        "enabled": True,
        "datasets": {"event": event},
    }


def build_datastream_payload(name: str, dataset_id: str, *, schema_id: str = "") -> Dict[str, Any]:
    """Create-body for ``POST /data/core/edge/configs`` (AEP enabled + dataset bound)."""
    return {
        "name": name,
        "title": name,
        "settings": {
            AEP_SERVICE_KEY: build_aep_service_settings(dataset_id, schema_id=schema_id),
        },
    }


def extract_datastream_id(body: Any) -> str:
    """Pull the datastream/edge-config id from a response (tolerant of shapes)."""
    candidates = ("id", "_id", "configId", "datastreamId")
    if not isinstance(body, dict):
        return ""
    for key in candidates:
        if body.get(key):
            return str(body[key])
    data = body.get("data")
    if isinstance(data, dict):
        for key in candidates:
            if data.get(key):
                return str(data[key])
    return ""


def _iter_config_rows(body: Any) -> List[Dict[str, Any]]:
    if not isinstance(body, dict):
        return []
    if isinstance(body.get("data"), list):
        return [r for r in body["data"] if isinstance(r, dict)]
    embedded = body.get("_embedded")
    if isinstance(embedded, dict) and isinstance(embedded.get("results"), list):
        return [r for r in embedded["results"] if isinstance(r, dict)]
    if isinstance(body.get("results"), list):
        return [r for r in body["results"] if isinstance(r, dict)]
    return []


def _iter_datastream_list_rows(body: Any) -> List[Dict[str, Any]]:
    """Rows from edge metadata list (``_embedded.records``) or legacy platform list shapes."""
    if not isinstance(body, dict):
        return []
    embedded = body.get("_embedded")
    if isinstance(embedded, dict) and isinstance(embedded.get("records"), list):
        return [r for r in embedded["records"] if isinstance(r, dict)]
    return _iter_config_rows(body)


def _datastream_row_id(row: Dict[str, Any]) -> str:
    data = row.get("data") if isinstance(row.get("data"), dict) else row
    ds_id = extract_datastream_id(data) or extract_datastream_id(row)
    if ds_id:
        return ds_id
    links = row.get("_links") if isinstance(row.get("_links"), dict) else {}
    self_link = links.get("self") if isinstance(links.get("self"), dict) else {}
    href = str(self_link.get("href") or "")
    if "/records/" in href:
        return href.rstrip("/").rsplit("/records/", 1)[-1].split("?", 1)[0]
    return ""


def _datastream_row_name(row: Dict[str, Any]) -> str:
    data = row.get("data") if isinstance(row.get("data"), dict) else row
    return str(
        data.get("title") or data.get("name") or row.get("title") or row.get("name") or ""
    ).strip()


def parse_platform_datastreams(body: Any) -> List[Dict[str, str]]:
    """Edge metadata or legacy platform list -> ``[{id, name}]`` for the connect-form dropdown."""
    rows_out: List[Dict[str, str]] = []
    seen: set[str] = set()
    for row in _iter_datastream_list_rows(body):
        ds_id = _datastream_row_id(row)
        if not ds_id or ds_id in seen:
            continue
        seen.add(ds_id)
        name = _datastream_row_name(row)
        rows_out.append({"id": ds_id, "name": name or ds_id})
    return rows_out


def next_datastreams_page_start(body: Any) -> str:
    """Pagination token from a datastream list response, or ``""``."""
    if not isinstance(body, dict):
        return ""
    page = body.get("_page")
    if isinstance(page, dict):
        nxt = page.get("next")
        if nxt is not None and str(nxt).strip():
            return str(nxt).strip()
    links = body.get("_links")
    if isinstance(links, dict):
        nxt_link = links.get("next")
        if isinstance(nxt_link, dict):
            href = str(nxt_link.get("href") or "").strip()
            if href:
                starts = parse_qs(urlparse(href).query).get("start", [])
                if starts:
                    return str(starts[0]).strip()
    return ""


def find_datastream_id_by_name(body: Any, name: str) -> str:
    """Find an existing datastream id by exact name/title (idempotent reuse)."""
    target = str(name or "").strip()
    if not target:
        return ""
    for row in _iter_config_rows(body):
        row_name = str(row.get("name") or row.get("title") or "").strip()
        if row_name == target:
            rid = extract_datastream_id(row)
            if rid:
                return rid
    return ""


def datastream_result(datastream_id: str, name: str, dataset_id: str, *, reused: bool = False) -> Dict[str, Any]:
    """Normalised return shape for a created/reused datastream."""
    result = {
        "id": datastream_id,
        "datastream_id": datastream_id,
        "name": name,
        "datasetId": dataset_id,
        "aep_service_enabled": True,
    }
    if reused:
        result["reused"] = True
    return result
