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


def normalize_catalog_dataset_id(value: Any) -> str:
    """Bare Catalog dataset id from any reference shape.

    Catalog create returns ``["@/dataSets/<id>"]`` (a reference path), while the
    datastream binding APIs need the bare ``<id>``; binding the raw reference "verifies"
    (the record store echoes it back) but leaves the Event Dataset broken in Adobe.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    parts = [p for p in text.strip("/").split("/") if p and p != "@"]
    for i, part in enumerate(parts[:-1]):
        if part.lower() == "datasets":
            return parts[i + 1]
    return text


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


def build_aep_event_dataset_entry(
    dataset_id: str,
    *,
    schema_id: str = "",
    primary: bool = True,
    use_xdm_schema_field: bool = False,
) -> Dict[str, Any]:
    """Single event-dataset row for the Data Collection UI / edge metadata API."""
    entry: Dict[str, Any] = {"datasetId": str(dataset_id or "")}
    if schema_id:
        schema_key = "xdmSchema" if use_xdm_schema_field else "schemaId"
        entry[schema_key] = schema_id
    if primary:
        entry["primary"] = True
    if use_xdm_schema_field:
        entry.pop("schemaId", None)
    else:
        entry.pop("xdmSchema", None)
    return entry


def merge_aep_service_event_binding(
    existing_aep: Any,
    dataset_id: str,
    *,
    schema_id: str = "",
    use_xdm_schema_field: bool = False,
) -> Dict[str, Any]:
    """Update the primary event dataset on a datastream without dropping other AEP flags."""
    aep = dict(existing_aep) if isinstance(existing_aep, dict) else {}
    aep["enabled"] = True
    entry = build_aep_event_dataset_entry(
        dataset_id,
        schema_id=schema_id,
        primary=True,
        use_xdm_schema_field=use_xdm_schema_field,
    )

    datasets = dict(aep.get("datasets") or {}) if isinstance(aep.get("datasets"), dict) else {}
    event = datasets.get("event")

    if isinstance(event, list):
        new_event: List[Any] = []
        primary_set = False
        for item in event:
            if not isinstance(item, dict):
                new_event.append(item)
                continue
            row = dict(item)
            if row.get("primary"):
                # The record carries fields we don't own (e.g. the UI-provisioned flowId);
                # they must survive an update — except a flowId tied to a replaced dataset.
                merged_row = dict(row)
                merged_row.update(entry)
                if str(row.get("datasetId") or "") != str(entry.get("datasetId") or ""):
                    merged_row.pop("flowId", None)
                if use_xdm_schema_field:
                    merged_row.pop("schemaId", None)
                else:
                    merged_row.pop("xdmSchema", None)
                row = merged_row
                primary_set = True
            else:
                row["primary"] = False
                if use_xdm_schema_field:
                    row.pop("schemaId", None)
                else:
                    row.pop("xdmSchema", None)
            new_event.append(row)
        if not primary_set:
            new_event.insert(0, entry)
        datasets["event"] = new_event
    else:
        # Legacy object shape or empty — always write the UI's array + primary format.
        datasets["event"] = [entry]

    aep["datasets"] = datasets
    return aep


def build_aep_service_settings(
    dataset_id: str,
    *,
    schema_id: str = "",
    use_event_array: bool = False,
    use_xdm_schema_field: bool = False,
) -> Dict[str, Any]:
    """Enable the AEP service on a datastream and bind the Web Event dataset.

    The Data Collection UI stores the primary event dataset either as a single object
    (legacy EdgeConfig) or as an array entry with ``primary: true`` (current UI).

    Edge metadata (``edge.adobe.io``) requires ``xdmSchema`` on event dataset entries;
    the legacy platform Edge Config API uses ``schemaId``.
    """
    if use_xdm_schema_field:
        return merge_aep_service_event_binding(
            {},
            dataset_id,
            schema_id=schema_id,
            use_xdm_schema_field=True,
        )

    event_entry = build_aep_event_dataset_entry(
        dataset_id,
        schema_id=schema_id,
        primary=use_event_array,
        use_xdm_schema_field=False,
    )
    if use_event_array:
        event_value: Any = [event_entry]
    else:
        event_value = event_entry
    return {
        "enabled": True,
        "datasets": {"event": event_value},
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


def extract_datastream_settings(body: Any) -> Dict[str, Any]:
    """Pull ``settings`` from a datastream config/record body (tolerant of shapes)."""
    if not isinstance(body, dict):
        return {}
    settings = body.get("settings")
    if isinstance(settings, dict):
        return settings
    data = body.get("data")
    if isinstance(data, dict) and isinstance(data.get("settings"), dict):
        return data["settings"]
    return {}


def extract_edge_record_data(body: Any) -> Dict[str, Any]:
    """Pull the inner ``data`` object from an edge metadata record response."""
    if not isinstance(body, dict):
        return {}
    data = body.get("data")
    return data if isinstance(data, dict) else body


def edge_datastream_record_url(datastream_id: str) -> str:
    """URL for a single datastream record — the same API the Data Collection UI uses."""
    ds_id = str(datastream_id or "").strip().strip("/")
    return f"{DATASTREAM_LIST_ENDPOINT}{ds_id}"


def _event_binding_from_raw(event: Any) -> Dict[str, str]:
    def _schema_from_event(item: Dict[str, Any]) -> str:
        return str(item.get("xdmSchema") or item.get("schemaId") or "").strip()

    if isinstance(event, dict):
        return {
            "dataset_id": str(event.get("datasetId") or "").strip(),
            "schema_id": _schema_from_event(event),
        }
    if isinstance(event, list):
        chosen: Dict[str, Any] = {}
        for item in event:
            if isinstance(item, dict) and item.get("primary"):
                chosen = item
                break
        if not chosen:
            for item in event:
                if isinstance(item, dict) and item.get("datasetId"):
                    chosen = item
                    break
        if isinstance(chosen, dict):
            return {
                "dataset_id": str(chosen.get("datasetId") or "").strip(),
                "schema_id": _schema_from_event(chosen),
            }
    return {"dataset_id": "", "schema_id": ""}


def datastream_uses_event_array_format(body: Any) -> bool:
    """True when the stored config uses the UI's array-shaped event dataset binding."""
    settings = extract_datastream_settings(body)
    aep = settings.get(AEP_SERVICE_KEY) if isinstance(settings, dict) else None
    if not isinstance(aep, dict):
        return False
    datasets = aep.get("datasets") if isinstance(aep.get("datasets"), dict) else {}
    return isinstance(datasets.get("event"), list)


def parse_datastream_aep_event_binding(body: Any) -> Dict[str, Any]:
    """Read the AEP service event dataset/schema binding from a datastream config body."""
    settings = extract_datastream_settings(body)
    aep = settings.get(AEP_SERVICE_KEY) if isinstance(settings, dict) else None
    if not isinstance(aep, dict):
        return {"enabled": False, "dataset_id": "", "schema_id": ""}
    datasets = aep.get("datasets") if isinstance(aep.get("datasets"), dict) else {}
    event_binding = _event_binding_from_raw(datasets.get("event"))
    return {
        "enabled": bool(aep.get("enabled")),
        "dataset_id": event_binding["dataset_id"],
        "schema_id": event_binding["schema_id"],
    }


def aep_binding_already_matches(body: Any, dataset_id: str, schema_id: str = "") -> bool:
    """True when the datastream already enables AEP with the requested event binding."""
    current = parse_datastream_aep_event_binding(body)
    want_dataset = str(dataset_id or "").strip()
    want_schema = str(schema_id or "").strip()
    if not want_dataset or current.get("dataset_id") != want_dataset:
        return False
    if not current.get("enabled"):
        return False
    if want_schema and current.get("schema_id") != want_schema:
        return False
    return True


def build_datastream_aep_binding_patch_payload(
    dataset_id: str,
    *,
    schema_id: str = "",
    use_event_array: bool = False,
) -> Dict[str, Any]:
    """PATCH body fragment: enable AEP on an existing datastream + bind event dataset/schema."""
    return {
        "settings": {
            AEP_SERVICE_KEY: build_aep_service_settings(
                dataset_id,
                schema_id=schema_id,
                use_event_array=use_event_array,
            ),
        }
    }


def merge_datastream_settings_for_put(
    body: Any,
    dataset_id: str,
    *,
    schema_id: str = "",
    use_event_array: bool = False,
) -> Dict[str, Any]:
    """Full PUT body preserving existing datastream fields while updating the AEP binding."""
    if not isinstance(body, dict):
        body = {}
    data = body.get("data") if isinstance(body.get("data"), dict) else body
    merged: Dict[str, Any] = {}
    for key in ("id", "name", "title", "description"):
        if data.get(key):
            merged[key] = data[key]
    settings = dict(extract_datastream_settings(body))
    settings[AEP_SERVICE_KEY] = build_aep_service_settings(
        dataset_id,
        schema_id=schema_id,
        use_event_array=use_event_array,
    )
    merged["settings"] = settings
    return merged


def merge_edge_record_for_put(
    body: Any,
    dataset_id: str,
    *,
    schema_id: str = "",
    use_event_array: bool = False,
) -> Dict[str, Any]:
    """Full edge metadata record body with the AEP event dataset binding updated."""
    del use_event_array  # Edge metadata always uses array + primary (Data Collection UI).
    record_data = dict(extract_edge_record_data(body))
    settings = dict(extract_datastream_settings(body))
    existing_aep = settings.get(AEP_SERVICE_KEY) if isinstance(settings.get(AEP_SERVICE_KEY), dict) else {}
    settings[AEP_SERVICE_KEY] = merge_aep_service_event_binding(
        existing_aep,
        dataset_id,
        schema_id=schema_id,
        use_xdm_schema_field=True,
    )
    record_data["settings"] = settings
    return {"data": record_data}


def datastream_bind_result(
    datastream_id: str,
    dataset_id: str,
    *,
    schema_id: str = "",
    bound: bool = True,
    reused: bool = False,
    mock: bool = False,
    via: str = "",
) -> Dict[str, Any]:
    """Normalised return shape for binding an existing property datastream."""
    result: Dict[str, Any] = {
        "datastream_id": datastream_id,
        "datasetId": dataset_id,
        "schemaId": schema_id,
        "aep_service_enabled": True,
        "bound": bound,
    }
    if reused:
        result["reused"] = True
    if mock:
        result["mock"] = True
    if via:
        result["via"] = via
    return result
