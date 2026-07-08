"""AEP cloud setup sequence, driven through the AEPClient interface (WBS 1.4).

Creates the Web SDK data model — datatypes -> field group -> schema -> dataset —
by calling the :class:`AEPClient` interface, so it runs end-to-end against
``MockAEPClient`` (simulated) today and ``RealAEPClient`` (live) at cutover with
no change here. Extracted from ``autotag_main.execute_implementation`` so it is
unit-testable without a database: progress is emitted through an optional
``on_step`` callback instead of writing step status directly.

Datatype property payloads are copied verbatim from the previous inline
implementation so the live behaviour is byte-for-byte unchanged.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, Optional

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
        "formType": {"title": "formType", "description": "", "type": "string", "meta:xdmType": "string"},
        "formLoad": {"title": "formLoad", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
        "formStart": {"title": "formStart", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
        "formComplete": {"title": "formComplete", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
        "formStepsComplete": {"title": "formStepsComplete", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
        "formAbandonment": {"title": "formAbandonment", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
        "formCompletionTime": {"title": "formCompletionTime", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
        "formValidation": {"title": "formValidation", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
        "adandonmentFieldName": {"title": "adandonmentFieldName", "description": "", "type": "string", "meta:xdmType": "string"},
        "errorMessage": {"title": "errorMessage", "description": "", "type": "string", "meta:xdmType": "string"},
    },
    "search": {
        "withResult": {"title": "withResult", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
        "withOutResult": {"title": "withOutResult", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
        "resultClick": {"title": "resultClick", "description": "", "type": "object", "$ref": _MEASURE, "meta:xdmType": "object"},
    },
    "webInteraction": {
        "slot": {"title": "slot", "description": "", "type": "string", "meta:xdmType": "string"},
        "title": {"title": "title", "description": "", "type": "string", "meta:xdmType": "string"},
    },
}

# Order in which modules are created (stable, matches prior code).
_MODULE_ORDER = ("form", "search", "webInteraction")


def extract_dataset_id(dataset: Any) -> str:
    """Pull the dataset id from a catalog response (id / @id / data[0])."""
    if isinstance(dataset, dict):
        dataset_id = str(dataset.get("id") or dataset.get("@id") or "").strip()
        if not dataset_id and isinstance(dataset.get("data"), list) and dataset["data"]:
            first = dataset["data"][0]
            if isinstance(first, dict):
                dataset_id = str(first.get("id") or first.get("@id") or "").strip()
        return dataset_id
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
    """Ensure an XDM schema exists for connect/heal — reuse saved/property schema or create one.

    Live Reactor data elements require ``schema {id, version}``. The connect form should not
    ask the user to pick a schema; Save Configuration runs this helper and persists the result
    on ``auto_tag_schema_details``.
    """
    existing_binding = existing_binding or {}
    if existing_binding.get("id"):
        return {
            "schema_id": existing_binding["id"],
            "schema_version": existing_binding.get("version") or "1.0",
            "schema_title": existing_binding.get("title") or "",
            "tenant_id": existing_binding.get("tenant") or "",
            "created": False,
            "source": "saved_config",
        }

    if property_id:
        property_binding = await autotag_service.find_xdm_schema_binding_on_property(
            access_token, launch_credentials, property_id
        )
        if property_binding.get("id"):
            tenant_id = str(await aep_client.get_tenant_id() or "").strip()
            return {
                "schema_id": property_binding["id"],
                "schema_version": property_binding.get("version") or "1.0",
                "schema_title": "",
                "tenant_id": tenant_id,
                "created": False,
                "source": "launch_property",
            }

    tenant_id = str(await aep_client.get_tenant_id() or "").strip()
    datatype_ids: Dict[str, str] = {}
    for module in _MODULE_ORDER:
        if selected_modules.get(module):
            title = f"{project_title} {DATATYPE_TITLES[module]}"
            res = await aep_client.create_datatype(title, DATATYPE_PROPERTIES[module])
            datatype_ids[module] = str(res.get("$id") or res.get("meta:altId") or "").strip()

    fieldgroup = await aep_client.create_fieldgroup(
        tenant_id, datatype_ids, f"{project_title} Implementation Details"
    )
    fieldgroup_id = str(fieldgroup.get("$id") or fieldgroup.get("meta:altId") or "").strip()
    schema_title = f"{project_title} Web Events Schema"
    schema = await aep_client.create_web_event_schema(schema_title, fieldgroup_id)
    schema_id = str(schema.get("$id") or schema.get("meta:altId") or "").strip()
    if not schema_id:
        raise ValueError("AEP schema creation did not return a schema id")

    return {
        "schema_id": schema_id,
        "schema_version": str(schema.get("version") or "1.0"),
        "schema_title": schema_title,
        "tenant_id": tenant_id,
        "created": True,
        "source": "created_on_save",
    }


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
            datatype_ids[module] = res.get("$id") or res.get("meta:altId")
    await report("datatypes", "completed", tagged({"selected_modules": selected_modules, "datatype_ids": datatype_ids}))

    # Step: field group
    await report("fieldgroup", "running")
    fieldgroup = await aep_client.create_fieldgroup(
        tenant_id, datatype_ids, f"{project_title} Implementation Details"
    )
    fieldgroup_id = fieldgroup.get("$id") or fieldgroup.get("meta:altId")
    await report("fieldgroup", "completed", tagged({"fieldgroup_id": fieldgroup_id}))

    # Step: web event schema
    await report("schema", "running")
    schema_title = f"{project_title} Web Events Schema"
    schema = await aep_client.create_web_event_schema(schema_title, fieldgroup_id)
    schema_id = schema.get("$id") or schema.get("meta:altId")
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
