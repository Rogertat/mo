"""Web SDK Tags sub-flow, driven through the TagsClient interface (WBS 2.0).

The unified Web SDK deploy runs this Tags sub-flow after the AEP cloud setup:
property -> Web SDK (alloy) extension -> XDM data elements -> Web SDK rules ->
build/publish. It calls the :class:`TagsClient` interface, so it runs end-to-end
against ``MockTagsClient`` (simulated) today and ``RealTagsClient`` (live, on a
designated test property) later — with no change here. Extracted as a DB-free
helper so it is unit-testable; progress is emitted via an optional ``on_step``.

The per-module data-element/rule content here is intentionally minimal scaffolding;
WBS 2.2 enriches it with the real goal -> XDM mapping.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, Optional

OnStep = Callable[[str, str, Optional[Dict[str, Any]]], Awaitable[None]]

_MODULE_ORDER = ("form", "search", "webInteraction")


async def run_websdk_tags_setup(
    tags_client: Any,
    *,
    project_title: str = "Project",
    domain: str = "example.com",
    datastream_id: str = "",
    property_id: str = "",
    selected_modules: Optional[Dict[str, bool]] = None,
    environment: str = "staging",
    on_step: Optional[OnStep] = None,
) -> Dict[str, Any]:
    """Run the Web SDK Tags sub-flow; return the tags manifest.

    Steps (each reported via ``on_step(step_id, status, result)``): ``property`` ->
    ``websdk_extension`` -> ``xdm_data_elements`` -> ``websdk_rules`` ->
    ``library_build``. Results carry a ``mock`` flag for the deploy UI badge/banner.
    """
    selected_modules = selected_modules or {}
    is_mock = bool(getattr(tags_client, "is_mock", False))

    def tagged(result: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(result)
        out.setdefault("mock", is_mock)
        return out

    async def report(step_id: str, status: str, result: Optional[Dict[str, Any]] = None) -> None:
        if on_step is not None:
            await on_step(step_id, status, result)

    # Step: property — reuse a connected Launch property when provided (connect + heal flows).
    await report("property", "running")
    property_name = f"{project_title} Web SDK"
    existing_property_id = str(property_id or "").strip()
    if existing_property_id:
        resolved_property_id = existing_property_id
        await report(
            "property",
            "completed",
            tagged({
                "property_id": resolved_property_id,
                "property_name": property_name,
                "reused_existing_property": True,
            }),
        )
    else:
        prop = await tags_client.ensure_property(property_name, domain)
        resolved_property_id = str(prop.get("property_id") or "")
        await report(
            "property",
            "completed",
            tagged({"property_id": resolved_property_id, "property_name": property_name}),
        )
    property_id = resolved_property_id

    # Step: Web SDK (alloy) extension — bound to the datastream from cloud setup (1.5)
    await report("websdk_extension", "running")
    extension = await tags_client.install_websdk_extension(property_id, datastream_id)
    extension_id = str(extension.get("extension_id") or "")
    await report(
        "websdk_extension",
        "completed",
        tagged({"extension_id": extension_id, "datastream_id": datastream_id}),
    )

    # Step: XDM data elements (one per selected module — enriched in 2.2)
    await report("xdm_data_elements", "running")
    data_element_ids: Dict[str, str] = {}
    for module in _MODULE_ORDER:
        if selected_modules.get(module):
            de = await tags_client.create_xdm_data_element(
                property_id, f"{project_title} {module} XDM", f"xdm.{module}"
            )
            data_element_ids[module] = str(de.get("data_element_id") or "")
    await report("xdm_data_elements", "completed", tagged({"data_element_ids": data_element_ids}))

    # Step: Web SDK rules (one send-event rule per selected module — enriched in 2.2)
    await report("websdk_rules", "running")
    rule_ids: Dict[str, str] = {}
    for module in _MODULE_ORDER:
        if selected_modules.get(module):
            # Reference the data element by NAME — Launch's %…% token resolves names, not ids.
            refs = [f"{project_title} {module} XDM"] if data_element_ids.get(module) else []
            rule = await tags_client.create_websdk_rule(
                property_id, f"{project_title} {module} Send Event", refs
            )
            rule_ids[module] = str(rule.get("rule_id") or "")
    await report("websdk_rules", "completed", tagged({"rule_ids": rule_ids}))

    # Step: build + publish — attach the created resources so the build actually ships them.
    # The publish is minutes of sequential Reactor work; its internal phases surface as
    # separate progress steps (prepare -> revisions -> attach -> build) instead of one row.
    from core.platform.aep_websdk.publish import make_library_publish_progress

    advance_publish_substep, on_publish_phase = make_library_publish_progress(report)
    await advance_publish_substep("library_prepare")
    publish = await tags_client.build_and_publish(
        property_id, environment,
        resource_ids={
            "rules": [rid for rid in rule_ids.values() if rid],
            "data_elements": [did for did in data_element_ids.values() if did],
        },
        on_phase=on_publish_phase,
    )
    # A client that emitted no phases still ends with every sub-step completed.
    await advance_publish_substep("library_build")
    await report(
        "library_build",
        "completed",
        tagged({
            "library_id": publish.get("library_id"),
            "build_id": publish.get("build_id"),
            "status": publish.get("status"),
            "environment": environment,
        }),
    )

    return {
        "flow": "websdk_tags",
        "mock": is_mock,
        "property_id": property_id,
        "property_name": property_name,
        "extension_id": extension_id,
        "datastream_id": datastream_id,
        "data_element_ids": data_element_ids,
        "rule_ids": rule_ids,
        "library_id": publish.get("library_id"),
        "build_id": publish.get("build_id"),
        "publish_status": publish.get("status"),
        "environment": environment,
    }
