"""AEP cloud setup sequence, driven through the AEPClient interface (WBS 1.4).

Creates the Web SDK data model — datatypes -> field group -> schema -> dataset —
by calling the :class:`AEPClient` interface, so it runs end-to-end against
``MockAEPClient`` (simulated) today and ``RealAEPClient`` (live) at cutover with
no change here. Extracted from ``core.deploy.orchestrator.execute_implementation`` so it is
unit-testable without a database: progress is emitted through an optional
``on_step`` callback instead of writing step status directly.

Datatype property payloads are copied verbatim from the previous inline
implementation so the live behaviour is byte-for-byte unchanged.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, Optional

from core.platform.aep_websdk.datastream import normalize_catalog_dataset_id


KEY_META_XDM_TYPE = "meta:xdmType"
META_ALTID = "meta:altId"

OnStep = Callable[[str, str, Optional[Dict[str, Any]]], Awaitable[None]]

# Datatype title suffix per module (e.g. "Acme Form Details").
DATATYPE_TITLES: Dict[str, str] = {
    "form": "Form Details",
    "search": "Search Details",
    "webInteraction": "Web Interaction",
}

_MEASURE = "https://ns.adobe.com/xdm/data/measure"

# Property payloads per module — verbatim from the prior inline orchestrator code.
DATATYPE_PROPERTIES: Dict[str, Dict[str, Any]] = {
    "form": {
        "formType": {"title": "formType", "description": "", "type": "string", KEY_META_XDM_TYPE: "string"},
        "formLoad": {"title": "formLoad", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
        "formStart": {"title": "formStart", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
        "formComplete": {"title": "formComplete", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
        "formStepsComplete": {"title": "formStepsComplete", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
        "formAbandonment": {"title": "formAbandonment", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
        "formCompletionTime": {"title": "formCompletionTime", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
        "formValidation": {"title": "formValidation", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
        "adandonmentFieldName": {"title": "adandonmentFieldName", "description": "", "type": "string", KEY_META_XDM_TYPE: "string"},
        "errorMessage": {"title": "errorMessage", "description": "", "type": "string", KEY_META_XDM_TYPE: "string"},
    },
    "search": {
        "withResult": {"title": "withResult", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
        "withOutResult": {"title": "withOutResult", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
        "resultClick": {"title": "resultClick", "description": "", "type": "object", "$ref": _MEASURE, KEY_META_XDM_TYPE: "object"},
    },
    "webInteraction": {
        "slot": {"title": "slot", "description": "", "type": "string", KEY_META_XDM_TYPE: "string"},
        "title": {"title": "title", "description": "", "type": "string", KEY_META_XDM_TYPE: "string"},
    },
}

# Order in which modules are created (stable, matches prior code).
_MODULE_ORDER = ("form", "search", "webInteraction")


def extract_dataset_id(dataset: Any) -> str:
    """Pull the bare dataset id from a catalog create/list response.

    Catalog create returns ``["@/dataSets/<id>"]`` — a reference path, not an id;
    every return here is normalized so that shape never leaks into saved config
    or datastream bindings.
    """
    if isinstance(dataset, list):
        if not dataset:
            return ""
        first = dataset[0]
        if isinstance(first, str):
            return normalize_catalog_dataset_id(first)
        return extract_dataset_id(first)

    if not isinstance(dataset, dict):
        return ""

    direct = normalize_catalog_dataset_id(dataset.get("id") or dataset.get("@id") or "")
    if direct:
        return direct

    nested = dataset.get("data")
    if nested is not None:
        parsed = extract_dataset_id(nested)
        if parsed:
            return parsed

    # Catalog list/create often returns {"<datasetId>": {"name": "...", ...}}.
    reserved = {
        "data",
        "results",
        "_embedded",
        "_links",
        "type",
        "title",
        "status",
        "count",
        "timeRange",
        "filters",
    }
    keyed_candidates: List[str] = []
    for key, row in dataset.items():
        key_text = str(key or "").strip()
        if not key_text or key_text in reserved or key_text.startswith("_"):
            continue
        if isinstance(row, dict):
            row_id = str(row.get("id") or row.get("@id") or key_text).strip()
            if row_id:
                keyed_candidates.append(row_id)
        elif isinstance(row, str):
            keyed_candidates.append(key_text)
    if len(keyed_candidates) == 1:
        return keyed_candidates[0]
    return ""


def _dataset_schema_ref_id(row: Dict[str, Any]) -> str:
    schema_ref = row.get("schemaRef")
    if isinstance(schema_ref, dict):
        return str(schema_ref.get("id") or "").strip()
    if isinstance(schema_ref, str):
        return schema_ref.strip()
    return str(row.get("schemaId") or "").strip()


def find_dataset_id_in_catalog_body(
    body: Any,
    name: str,
    *,
    schema_id: str = "",
) -> str:
    """Find a catalog dataset id by exact name (preferring schemaRef match)."""
    target_name = str(name or "").strip()
    if not target_name:
        return ""

    rows: List[tuple[str, Dict[str, Any]]] = []
    if isinstance(body, list):
        for row in body:
            if isinstance(row, dict):
                rows.append((str(row.get("id") or row.get("@id") or "").strip(), row))
    elif isinstance(body, dict):
        if isinstance(body.get("data"), list):
            for row in body["data"]:
                if isinstance(row, dict):
                    rows.append((str(row.get("id") or row.get("@id") or "").strip(), row))
        else:
            reserved = {"data", "results", "_embedded", "_links", "type", "title", "status", "count"}
            for key, row in body.items():
                key_text = str(key or "").strip()
                if key_text in reserved or key_text.startswith("_"):
                    continue
                if isinstance(row, dict):
                    rows.append(
                        (key_text or str(row.get("id") or row.get("@id") or "").strip(), row)
                    )

    want_schema = str(schema_id or "").strip()
    name_matches: List[str] = []
    schema_matches: List[str] = []
    for ds_id, row in rows:
        row_name = str(row.get("name") or row.get("title") or "").strip()
        if row_name != target_name:
            continue
        rid = ds_id or str(row.get("id") or row.get("@id") or "").strip()
        if not rid:
            continue
        name_matches.append(rid)
        ref_id = _dataset_schema_ref_id(row)
        if want_schema and ref_id and ref_id == want_schema:
            schema_matches.append(rid)

    if schema_matches:
        return schema_matches[-1]
    if name_matches:
        return name_matches[-1]
    return ""


async def ensure_aep_web_event_schema_for_connect(
    *,
    aep_client: Any,
    autotag_service: Any,
    access_token: str,
    launch_credentials: Any,
    property_id: str,
    project_title: str,
    selected_modules: Dict[str, bool],
    existing_binding: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Ensure the Web Events XDM stack exists for connect/heal — reuse or create idempotently.

    Postman order: datatypes → field group → schema → dataset. Live Reactor data elements
    require ``schema {id, version}``; the property's datastream should ingest events bound to
    the dataset created here. Skips any step whose ids are already saved on config.
    """
    existing_binding = existing_binding or {}
    saved_schema_id = str(existing_binding.get("id") or "").strip()
    # Normalizing here also heals configs saved before the "@/dataSets/<id>" fix:
    # the route re-stamps the returned dataset_id back onto the stored config.
    saved_dataset_id = normalize_catalog_dataset_id(existing_binding.get("dataset_id"))
    schema_version = str(existing_binding.get("version") or "1.0").strip() or "1.0"
    schema_title = str(existing_binding.get("title") or "").strip()
    tenant_id = str(existing_binding.get("tenant") or "").strip()

    if saved_schema_id and saved_dataset_id:
        return {
            "schema_id": saved_schema_id,
            "schema_version": schema_version,
            "schema_title": schema_title,
            "tenant_id": tenant_id,
            "dataset_id": saved_dataset_id,
            "dataset_name": str(existing_binding.get("dataset_name") or "").strip(),
            "datatype_ids": {},
            "fieldgroup_id": "",
            "created": False,
            "source": "saved_config",
        }

    schema_id = saved_schema_id
    created_schema = False
    source = "saved_config" if schema_id else ""
    datatype_ids: Dict[str, str] = {}
    fieldgroup_id = ""

    if not schema_id and property_id:
        property_binding = await autotag_service.find_xdm_schema_binding_on_property(
            access_token, launch_credentials, property_id
        )
        if property_binding.get("id"):
            schema_id = str(property_binding["id"]).strip()
            schema_version = str(property_binding.get("version") or schema_version).strip() or schema_version
            source = "launch_property"

    if not schema_id:
        tenant_id = str(await aep_client.get_tenant_id() or "").strip()
        for module in _MODULE_ORDER:
            if selected_modules.get(module):
                title = f"{project_title} {DATATYPE_TITLES[module]}"
                res = await aep_client.create_datatype(title, DATATYPE_PROPERTIES[module])
                datatype_ids[module] = str(res.get("$id") or res.get(META_ALTID) or "").strip()

        fieldgroup = await aep_client.create_fieldgroup(
            tenant_id, datatype_ids, f"{project_title} Implementation Details"
        )
        fieldgroup_id = str(fieldgroup.get("$id") or fieldgroup.get(META_ALTID) or "").strip()
        schema_title = f"{project_title} Web Events Schema"
        schema = await aep_client.create_web_event_schema(schema_title, fieldgroup_id)
        schema_id = str(schema.get("$id") or schema.get(META_ALTID) or "").strip()
        if not schema_id:
            raise ValueError("AEP schema creation did not return a schema id")
        schema_version = str(schema.get("version") or schema_version).strip() or schema_version
        created_schema = True
        source = "created_on_save"

    if not tenant_id:
        tenant_id = str(await aep_client.get_tenant_id() or "").strip()

    dataset_name = f"{project_title} Web Event Dataset"
    dataset_id = saved_dataset_id
    created_dataset = False
    if not dataset_id:
        dataset = await aep_client.create_web_event_dataset(dataset_name, schema_id)
        dataset_id = extract_dataset_id(dataset)
        if not dataset_id:
            lookup_fn = getattr(aep_client, "find_web_event_dataset_id", None)
            if lookup_fn is not None:
                dataset_id = str(
                    await lookup_fn(dataset_name, schema_id=schema_id) or ""
                ).strip()
        created_dataset = bool(dataset_id)

    if not schema_id:
        raise ValueError("AEP schema id could not be resolved for connect/heal")
    if not dataset_id:
        raise ValueError(
            "AEP Web Event dataset id could not be resolved. "
            f"Expected dataset '{dataset_name}' for schema '{schema_id}'."
        )

    return {
        "schema_id": schema_id,
        "schema_version": schema_version,
        "schema_title": schema_title or f"{project_title} Web Events Schema",
        "tenant_id": tenant_id,
        "dataset_id": dataset_id,
        "dataset_name": dataset_name,
        "datatype_ids": datatype_ids,
        "fieldgroup_id": fieldgroup_id,
        "created": created_schema or created_dataset,
        "source": source or "created_on_save",
    }


async def ensure_property_datastream_aep_binding(
    *,
    aep_client: Any,
    datastream_id: str,
    dataset_id: str,
    schema_id: str = "",
    strict_live: bool = False,
) -> Dict[str, Any]:
    """Ensure the property's Edge datastream ingests events into our saved dataset/schema.

    Launch heal rules stamp schema on XDM data elements; the datastream must route those
    events to the dataset created during Save Configuration. Skips placeholder/missing ids.
    """
    from core.platform.aep_websdk.config import is_placeholder_datastream_id

    ds_id = str(datastream_id or "").strip()
    dset_id = normalize_catalog_dataset_id(dataset_id)
    schema = str(schema_id or "").strip()
    if is_placeholder_datastream_id(ds_id) or not dset_id:
        return {
            "skipped": True,
            "reason": "placeholder_datastream" if is_placeholder_datastream_id(ds_id) else "missing_dataset",
        }
    bind_fn = getattr(aep_client, "bind_datastream_dataset", None)
    if bind_fn is None:
        return {"skipped": True, "reason": "client_does_not_bind"}
    result = await bind_fn(ds_id, dset_id, schema)
    if strict_live and bool(getattr(aep_client, "is_mock", False)):
        result = dict(result or {})
        result.setdefault("mock", True)
        if not is_placeholder_datastream_id(ds_id):
            raise ValueError(
                "AEP datastream binding ran in mock mode and did not update Adobe. "
                "Save Configuration created simulated schema/dataset ids only. "
                "Enable live AEP Platform API access (check preflight / AEP_MODE) and save again."
            )
    return result


async def run_aep_cloud_setup(
    aep_client: Any,
    *,
    project_title: str = "Project",
    selected_modules: Dict[str, bool],
    sandbox_name: str = "",
    on_step: Optional[OnStep] = None,
) -> Dict[str, Any]:
    """Create the Web SDK data model via the AEP client; return the resource manifest.

    Steps (each reported via ``on_step(step_id, status, result)``): ``tenant_id`` ->
    ``datatypes`` -> ``fieldgroup`` -> ``schema`` -> ``dataset``. ``status`` is
    ``"running"`` then ``"completed"``. Results carry a ``mock`` flag so the deploy
    UI can show a "simulated" badge (WBS 1.2).
    """
    is_mock = bool(getattr(aep_client, "is_mock", False))

    def tagged(result: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(result)
        out.setdefault("mock", is_mock)
        return out

    async def report(step_id: str, status: str, result: Optional[Dict[str, Any]] = None) -> None:
        if on_step is not None:
            await on_step(step_id, status, result)

    # Step: tenant id
    await report("tenant_id", "running")
    tenant_id = await aep_client.get_tenant_id()
    await report("tenant_id", "completed", tagged({"tenant_id": tenant_id, "sandbox_name": sandbox_name}))

    # Step: datatypes (per selected Define-Goals module)
    await report("datatypes", "running")
    datatype_ids: Dict[str, str] = {}
    for module in _MODULE_ORDER:
        if selected_modules.get(module):
            title = f"{project_title} {DATATYPE_TITLES[module]}"
            res = await aep_client.create_datatype(title, DATATYPE_PROPERTIES[module])
            datatype_ids[module] = res.get("$id") or res.get(META_ALTID)
    await report("datatypes", "completed", tagged({"selected_modules": selected_modules, "datatype_ids": datatype_ids}))

    # Step: field group
    await report("fieldgroup", "running")
    fieldgroup = await aep_client.create_fieldgroup(
        tenant_id, datatype_ids, f"{project_title} Implementation Details"
    )
    fieldgroup_id = fieldgroup.get("$id") or fieldgroup.get(META_ALTID)
    await report("fieldgroup", "completed", tagged({"fieldgroup_id": fieldgroup_id}))

    # Step: web event schema
    await report("schema", "running")
    schema_title = f"{project_title} Web Events Schema"
    schema = await aep_client.create_web_event_schema(schema_title, fieldgroup_id)
    schema_id = schema.get("$id") or schema.get(META_ALTID)
    await report("schema", "completed", tagged({"schema_id": schema_id, "schema_title": schema_title}))

    # Step: web event dataset
    await report("dataset", "running")
    dataset_name = f"{project_title} Web Event Dataset"
    dataset = await aep_client.create_web_event_dataset(dataset_name, schema_id)
    dataset_id = extract_dataset_id(dataset)
    await report("dataset", "completed", tagged({"dataset_id": dataset_id, "dataset_name": dataset_name}))

    # Step: datastream ("data link") — create + enable AEP service + bind the dataset
    await report("datastream", "running")
    datastream_name = f"{project_title} Datastream"
    datastream = await aep_client.create_datastream(datastream_name, dataset_id, schema_id)
    datastream_id = str(datastream.get("id") or datastream.get("datastream_id") or "")
    await report(
        "datastream",
        "completed",
        tagged({
            "datastream_id": datastream_id,
            "datastream_name": datastream_name,
            "dataset_id": dataset_id,
        }),
    )

    return {
        "flow": "aep_websdk",
        "mock": is_mock,
        "tenant_id": tenant_id,
        "sandbox_name": sandbox_name,
        "selected_modules": selected_modules,
        "datatype_ids": datatype_ids,
        "fieldgroup_id": fieldgroup_id,
        "schema_id": schema_id,
        "schema_title": schema_title,
        "dataset_id": dataset_id,
        "dataset_name": dataset_name,
        "datastream_id": datastream_id,
        "datastream_name": datastream_name,
    }
