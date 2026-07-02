"""Apply targeted AEP Web SDK heal fixes via the TagsClient (mock now, live later).

Mirrors ``services.websdk_tags_setup.run_websdk_tags_setup`` but, instead of a from-scratch
setup, it attaches ONE fix per detected scenario to the **existing** property + alloy extension
and records every created resource on the deploy manifest — giving rollback parity with the
Adobe/Launch heal. Runs end-to-end against ``MockTagsClient`` (``TAGS_MODE=mock``) today and
flips to real Reactor writes under ``TAGS_MODE=live`` with no change here.

NOTE (B1): ``create_websdk_rule`` builds the alloy send-event ACTION; the click/page-load
TRIGGER component is a follow-up so the rule actually fires on the live site. The mock path
returns deterministic ids regardless, so the apply/manifest/rollback pipeline is testable now.
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, List, Optional

from services.adobe_deploy_manifest import (
    filter_manifest_for_rollback,
    manifest_rollback_resource_ids,
    record_created,
    record_updated,
)

OnStep = Callable[[str, str, Optional[Dict[str, Any]]], Awaitable[None]]


async def run_aep_heal_fix(
    tags_client: Any,
    *,
    heal_plan: Dict[str, Any],
    manifest: Dict[str, Any],
    property_id: str,
    datastream_id: str = "",
    environment: str = "staging",
    correlation_id: str = "",
    tenant: str = "",
    on_step: Optional[OnStep] = None,
) -> Dict[str, Any]:
    """Apply each fix in ``heal_plan`` to ``property_id`` via ``tags_client``; return the result.

    For each fix: create the XDM data element, then the send-event rule referencing it, recording
    both on ``manifest`` (with their ``scenario_id``). Builds/publishes only when something changed.
    """
    is_mock = bool(getattr(tags_client, "is_mock", False))
    fixes: List[Dict[str, Any]] = list((heal_plan or {}).get("fixes") or [])

    async def report(step_id: str, status: str, result: Optional[Dict[str, Any]] = None) -> None:
        if on_step is not None:
            await on_step(step_id, status, result)

    # Attach to the EXISTING alloy extension on the connected property (reuse; do not install).
    await report("extension", "running")
    extension = await tags_client.find_websdk_extension(property_id)
    extension_id = str((extension or {}).get("extension_id") or "")
    await report("extension", "completed", {"extension_id": extension_id, "mock": is_mock})

    applied: List[Dict[str, Any]] = []
    for fix in fixes:
        sid = fix.get("scenario_id")

        if fix.get("fix_type") == "correct_firing":
            # Tier-2: correct an EXISTING rule's firing (de-dupe / throttle) — no new rule created.
            correction = await tags_client.correct_firing_rule(
                property_id, fix["rule_name"], fix.get("correction", "dedupe")
            )
            corrected_rule_id = str((correction or {}).get("rule_id") or "")
            record_updated(manifest, "rules", corrected_rule_id, fix["rule_name"], scenario_id=sid)
            applied.append({
                "scenario_id": sid,
                "fix_type": "correct_firing",
                "rule_id": corrected_rule_id,
                "correction": fix.get("correction"),
            })
            continue

        # Tier-1: add a new XDM data element + send-event rule.
        de = await tags_client.create_xdm_data_element(
            property_id, fix["data_element_name"], fix["xdm_path"], fix.get("event_type", ""),
            correlation_id=correlation_id, tenant=tenant,
            web_interaction_type=fix.get("web_interaction_type", ""),
            web_interaction_name=fix.get("web_interaction_name", ""),
        )
        de_id = str((de or {}).get("data_element_id") or "")
        record_created(manifest, "data_elements", de_id, fix["data_element_name"], scenario_id=sid)

        rule = await tags_client.create_websdk_rule(
            property_id, fix["rule_name"], [de_id] if de_id else [], trigger=fix.get("trigger", "click")
        )
        rule_id = str((rule or {}).get("rule_id") or "")
        record_created(manifest, "rules", rule_id, fix["rule_name"], scenario_id=sid)

        applied.append({
            "scenario_id": sid,
            "fix_type": "add_rule",
            "data_element_id": de_id,
            "rule_id": rule_id,
            "event_component_id": (rule or {}).get("event_component_id"),
            "xdm_path": fix.get("xdm_path"),
            "event_type": fix.get("event_type"),
            "trigger": fix.get("trigger"),
        })

    publish: Dict[str, Any] = {}
    if applied:
        await report("library_build", "running")
        publish = await tags_client.build_and_publish(property_id, environment) or {}
        await report("library_build", "completed", dict(publish))

    return {
        "flow": "aep_websdk_heal",
        "mock": is_mock,
        "property_id": property_id,
        "extension_id": extension_id,
        "datastream_id": datastream_id,
        "applied": applied,
        "skipped_scenarios": list((heal_plan or {}).get("skipped_scenarios") or []),
        "library_id": publish.get("library_id"),
        "build_id": publish.get("build_id"),
        "publish_status": publish.get("status"),
        "environment": environment,
        "manifest": manifest,
    }


async def run_aep_heal_rollback(
    tags_client: Any,
    *,
    manifest: Dict[str, Any],
    property_id: str,
    environment: str = "staging",
    scenario_ids: Optional[List[str]] = None,
    on_step: Optional[OnStep] = None,
) -> Dict[str, Any]:
    """Undo an AEP Web SDK heal — delete the created rule(s) + data element(s), then republish.

    Mirrors ``services.adobe_rollback_service`` for the Web SDK path, but deletes through the
    TagsClient (mock now, live under ``TAGS_MODE=live``). Uses the same manifest helpers as the
    Adobe rollback (``filter_manifest_for_rollback`` / ``manifest_rollback_resource_ids``);
    deleting a rule cascade-removes its trigger + send-event components. Sets ``rolled_back``.
    """
    is_mock = bool(getattr(tags_client, "is_mock", False))

    async def report(step_id: str, status: str, result: Optional[Dict[str, Any]] = None) -> None:
        if on_step is not None:
            await on_step(step_id, status, result)

    filtered = filter_manifest_for_rollback(manifest, scenario_ids=scenario_ids)
    resource_ids = manifest_rollback_resource_ids(filtered.get("created", {}))
    created_total = len(resource_ids.get("rules") or []) + len(resource_ids.get("data_elements") or [])

    await report("delete", "running")
    delete_result = await tags_client.delete_resources(property_id, resource_ids)
    await report("delete", "completed", dict(delete_result))

    # Tier-2: restore any corrected (updated) rules to their prior firing config.
    restored: List[str] = []
    for item in (manifest.get("updated", {}) or {}).get("rules", []) or []:
        rid = str(item.get("id") or "").strip()
        if not rid:
            continue
        await tags_client.restore_firing_rule(property_id, rid)
        restored.append(rid)

    total = created_total + len(restored)
    publish: Dict[str, Any] = {}
    if total:
        await report("library_build", "running")
        publish = await tags_client.build_and_publish(property_id, environment) or {}
        await report("library_build", "completed", dict(publish))

    manifest["rolled_back"] = True

    return {
        "flow": "aep_websdk_heal_rollback",
        "mock": is_mock,
        "property_id": property_id,
        "deleted": delete_result.get("deleted"),
        "restored": restored,
        "errors": delete_result.get("errors") or [],
        "publish_status": publish.get("status"),
        "environment": environment,
        "rolled_back": True,
        "manifest": manifest,
    }
