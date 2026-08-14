"""Live AEP Tier-2 firing correction — identify misfiring rules and apply dedupe/throttle (Release 7B).

Reads the property rule inventory, selects a single unambiguous send-event rule, captures a
pre-snapshot, applies the smallest Reactor change, and returns ``prior_state`` for rollback.
"""

from __future__ import annotations

import copy
import logging
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING

import httpx
from fastapi import HTTPException

from core.platform.aep_websdk.rules import (
    MAX_FREQUENCY_CONDITION_DELEGATE,
    SEND_EVENT_DELEGATE,
    build_max_frequency_condition_payload,
    extract_rule_component_id,
)
from core.platform.launch.rule_components import components_for_deploy_manifest

if TYPE_CHECKING:
    from core.deploy.orchestrator import AutotagService

logger = logging.getLogger(__name__)


class Tier2CorrectionError(ValueError):
    """Safe, pre-write failure — caller should surface as manual-fix-required."""


# Writable Reactor fields when restoring a rule / rule_component from a GET snapshot.
_RULE_RESTORE_ATTRIBUTES = ("name", "enabled")
_RULE_COMPONENT_RESTORE_ATTRIBUTES = (
    "delegate_descriptor_id",
    "name",
    "settings",
    "order",
    "rule_order",
    "timeout",
    "delay_next",
    "negate",
)


def _relationship_resource_data(relationship: Any) -> Any:
    if not isinstance(relationship, dict):
        return None
    data = relationship.get("data")
    if isinstance(data, dict) and str(data.get("id") or "").strip():
        return {
            "id": str(data.get("id") or "").strip(),
            "type": str(data.get("type") or "").strip() or None,
        }
    if isinstance(data, list):
        rows = [
            {
                "id": str(item.get("id") or "").strip(),
                "type": str(item.get("type") or "").strip() or None,
            }
            for item in data
            if isinstance(item, dict) and str(item.get("id") or "").strip()
        ]
        return rows or None
    return None


def sanitize_rule_restore_attributes(attributes: Dict[str, Any]) -> Dict[str, Any]:
    """Keep only patchable rule attributes from a Reactor GET snapshot."""
    if not isinstance(attributes, dict):
        return {}
    return {
        key: attributes[key]
        for key in _RULE_RESTORE_ATTRIBUTES
        if key in attributes and attributes[key] is not None
    }


def sanitize_rule_component_create_payload(
    saved_component: Dict[str, Any],
    *,
    rule_id: str,
) -> Dict[str, Any]:
    """Build a POST payload Reactor accepts from a saved GET rule_component snapshot."""
    rule_id = str(rule_id or "").strip()
    attrs_in = saved_component.get("attributes") if isinstance(saved_component, dict) else {}
    if not isinstance(attrs_in, dict):
        attrs_in = {}
    attributes = {
        key: copy.deepcopy(attrs_in[key])
        for key in _RULE_COMPONENT_RESTORE_ATTRIBUTES
        if key in attrs_in and attrs_in[key] is not None
    }
    delegate = str(attributes.get("delegate_descriptor_id") or "").strip()
    if not delegate:
        raise Tier2CorrectionError(
            "Saved rule component is missing delegate_descriptor_id — cannot restore."
        )
    if not rule_id:
        raise Tier2CorrectionError("Rule id is required to restore rule components.")

    relationships_in = (
        saved_component.get("relationships")
        if isinstance(saved_component, dict)
        else {}
    )
    if not isinstance(relationships_in, dict):
        relationships_in = {}

    extension = _relationship_resource_data(relationships_in.get("extension"))
    if not isinstance(extension, dict):
        # Older snapshots sometimes only retained updated_with_extension.
        extension = _relationship_resource_data(
            relationships_in.get("updated_with_extension")
        )
    if not isinstance(extension, dict) or not extension.get("id"):
        raise Tier2CorrectionError(
            f"Saved rule component “{attributes.get('name') or delegate}” is missing "
            "extension relationship — cannot restore."
        )
    extension["type"] = extension.get("type") or "extensions"

    return {
        "data": {
            "type": "rule_components",
            "attributes": attributes,
            "relationships": {
                "extension": {"data": extension},
                "rules": {"data": [{"id": rule_id, "type": "rules"}]},
            },
        }
    }


def _delegate_id(component: Dict[str, Any]) -> str:
    attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
    return str(attrs.get("delegate_descriptor_id") or "").strip()


def _component_order(component: Dict[str, Any]) -> float:
    attrs = component.get("attributes") if isinstance(component.get("attributes"), dict) else {}
    try:
        return float(attrs.get("order") if attrs.get("order") is not None else 0)
    except (TypeError, ValueError):
        return 0.0


def _rule_name(rule: Dict[str, Any]) -> str:
    attrs = rule.get("attributes") if isinstance(rule.get("attributes"), dict) else {}
    return str(attrs.get("name") or "").strip()


def _rule_id(rule: Dict[str, Any]) -> str:
    return str(rule.get("id") or "").strip()


def _analyze_rule_components(components: List[Dict[str, Any]]) -> Dict[str, Any]:
    send_events = [c for c in components if _delegate_id(c) == SEND_EVENT_DELEGATE]
    max_freq = [c for c in components if _delegate_id(c) == MAX_FREQUENCY_CONDITION_DELEGATE]
    return {
        "send_event_components": send_events,
        "send_event_count": len(send_events),
        "has_max_frequency": bool(max_freq),
        "max_frequency_components": max_freq,
    }


def _build_prior_state(rule: Dict[str, Any], components: List[Dict[str, Any]], *, correction: str) -> Dict[str, Any]:
    return {
        "attributes": copy.deepcopy(rule.get("attributes") or {}),
        "components": copy.deepcopy(components),
        "component_manifest": components_for_deploy_manifest(components),
        "correction": str(correction or "").strip(),
    }


async def _list_property_rules(
    service: AutotagService,
    client: httpx.AsyncClient,
    headers: Dict[str, str],
    property_id: str,
) -> List[Dict[str, Any]]:
    rules: List[Dict[str, Any]] = []
    page_number = 1
    while True:
        response = await service._reactor_request(
            client,
            "GET",
            f"{service.base_url}/properties/{property_id}/rules",
            headers=headers,
            params={"page[number]": page_number, "page[size]": 100},
        )
        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Failed to list Launch rules for property {property_id}",
            )
        payload = response.json()
        batch = payload.get("data") or []
        rules.extend(item for item in batch if isinstance(item, dict))
        pagination = (payload.get("meta") or {}).get("pagination") or {}
        next_page = pagination.get("next_page")
        if next_page in (None, ""):
            break
        if isinstance(next_page, int):
            page_number = next_page
        elif isinstance(next_page, str) and next_page.isdigit():
            page_number = int(next_page)
        else:
            break
    return rules


def _dedupe_candidates(
    rules: List[Dict[str, Any]],
    components_by_rule: Dict[str, List[Dict[str, Any]]],
) -> List[Tuple[Dict[str, Any], List[Dict[str, Any]]]]:
    out: List[Tuple[Dict[str, Any], List[Dict[str, Any]]]] = []
    for rule in rules:
        rid = _rule_id(rule)
        components = components_by_rule.get(rid) or []
        analysis = _analyze_rule_components(components)
        if analysis["send_event_count"] > 1:
            out.append((rule, components))
    return out


def _throttle_candidates(
    rules: List[Dict[str, Any]],
    components_by_rule: Dict[str, List[Dict[str, Any]]],
) -> List[Tuple[Dict[str, Any], List[Dict[str, Any]]]]:
    out: List[Tuple[Dict[str, Any], List[Dict[str, Any]]]] = []
    for rule in rules:
        rid = _rule_id(rule)
        components = components_by_rule.get(rid) or []
        analysis = _analyze_rule_components(components)
        if analysis["send_event_count"] >= 1 and not analysis["has_max_frequency"]:
            out.append((rule, components))
    return out


def _select_target_rule(
    *,
    correction: str,
    rule_name_hint: str,
    rules: List[Dict[str, Any]],
    components_by_rule: Dict[str, List[Dict[str, Any]]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    hint = str(rule_name_hint or "").strip()
    if hint:
        for rule in rules:
            if _rule_name(rule) == hint:
                rid = _rule_id(rule)
                components = components_by_rule.get(rid) or []
                analysis = _analyze_rule_components(components)
                if correction == "dedupe" and analysis["send_event_count"] > 1:
                    return rule, components
                if correction == "throttle" and analysis["send_event_count"] >= 1:
                    if analysis["has_max_frequency"]:
                        raise Tier2CorrectionError(
                            f"Rule “{hint}” already has a max-frequency condition — no change needed."
                        )
                    return rule, components

    if correction == "dedupe":
        candidates = _dedupe_candidates(rules, components_by_rule)
        kind = "duplicate send-event actions"
    elif correction == "throttle":
        candidates = _throttle_candidates(rules, components_by_rule)
        kind = "send-event rules without max-frequency throttling"
    else:
        raise Tier2CorrectionError(f"Unsupported Tier-2 correction “{correction}”.")

    if not candidates:
        raise Tier2CorrectionError(
            f"No Launch rule with {kind} was found on this property — adjust firing manually in Adobe Tags."
        )
    if len(candidates) > 1:
        names = ", ".join(f"“{_rule_name(r)}”" for r, _ in candidates[:5])
        suffix = "…" if len(candidates) > 5 else ""
        raise Tier2CorrectionError(
            f"Multiple rules match ({names}{suffix}) — cannot choose one automatically. "
            "Adjust the misfiring rule manually in Adobe Tags."
        )
    return candidates[0]


async def _delete_rule_component(
    service: AutotagService,
    client: httpx.AsyncClient,
    headers: Dict[str, str],
    component_id: str,
) -> None:
    component_id = str(component_id or "").strip()
    if not component_id:
        return
    response = await service._reactor_request(
        client,
        "DELETE",
        f"{service.base_url}/rule_components/{component_id}",
        headers=headers,
    )
    if response.status_code not in (200, 204):
        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to delete rule component {component_id}: {response.text}",
        )


async def _create_rule_component(
    service: AutotagService,
    client: httpx.AsyncClient,
    headers: Dict[str, str],
    property_id: str,
    payload: Dict[str, Any],
) -> str:
    write_headers = dict(headers)
    write_headers["Content-Type"] = "application/vnd.api+json"
    response = await service._reactor_request(
        client,
        "POST",
        f"{service.base_url}/properties/{property_id}/rule_components",
        headers=write_headers,
        json=payload,
    )
    if response.status_code not in (200, 201):
        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to create rule component: {response.text}",
        )
    return extract_rule_component_id(response.json() if response.text else {})


async def _apply_dedupe(
    service: AutotagService,
    client: httpx.AsyncClient,
    headers: Dict[str, str],
    *,
    rule: Dict[str, Any],
    components: List[Dict[str, Any]],
) -> Dict[str, Any]:
    analysis = _analyze_rule_components(components)
    send_events = sorted(analysis["send_event_components"], key=_component_order)
    keep = send_events[0]
    removed_ids: List[str] = []
    for extra in send_events[1:]:
        cid = str(extra.get("id") or "").strip()
        if not cid:
            continue
        await _delete_rule_component(service, client, headers, cid)
        removed_ids.append(cid)
    return {
        "kept_component_id": str(keep.get("id") or ""),
        "removed_component_ids": removed_ids,
    }


async def _apply_throttle(
    service: AutotagService,
    client: httpx.AsyncClient,
    headers: Dict[str, str],
    *,
    property_id: str,
    rule: Dict[str, Any],
    components: List[Dict[str, Any]],
    core_extension_id: str,
) -> Dict[str, Any]:
    analysis = _analyze_rule_components(components)
    if analysis["has_max_frequency"]:
        raise Tier2CorrectionError(
            f"Rule “{_rule_name(rule)}” already has max-frequency throttling."
        )
    if analysis["send_event_count"] < 1:
        raise Tier2CorrectionError(
            f"Rule “{_rule_name(rule)}” has no send-event action to throttle."
        )
    rule_id = _rule_id(rule)
    payload = build_max_frequency_condition_payload(
        rule_id,
        core_extension_id,
        f"{_rule_name(rule) or rule_id} - AEP Heal max frequency",
        count=1,
        unit="second",
    )
    component_id = await _create_rule_component(service, client, headers, property_id, payload)
    return {"added_component_id": component_id}


async def _patch_rule_attributes(
    service: AutotagService,
    client: httpx.AsyncClient,
    headers: Dict[str, str],
    rule_id: str,
    attributes: Dict[str, Any],
) -> None:
    rule_id = str(rule_id or "").strip()
    patch_attributes = sanitize_rule_restore_attributes(attributes)
    if not rule_id or not patch_attributes:
        return
    write_headers = dict(headers)
    write_headers["Content-Type"] = "application/vnd.api+json"
    payload = {
        "data": {
            "type": "rules",
            "id": rule_id,
            "attributes": patch_attributes,
        }
    }
    response = await service._reactor_request(
        client,
        "PATCH",
        f"{service.base_url}/rules/{rule_id}",
        headers=write_headers,
        json=payload,
    )
    if response.status_code not in (200, 201):
        raise HTTPException(
            status_code=response.status_code,
            detail=f"Failed to restore rule attributes for {rule_id}: {response.text}",
        )


def restored_components_match_prior_state(
    current: List[Dict[str, Any]],
    prior_state: Dict[str, Any],
) -> bool:
    """True when live components match the saved pre-snapshot manifest (ignoring ids/names)."""
    def _normalize(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        normalized: List[Dict[str, Any]] = []
        for row in rows:
            item = {
                "delegate_descriptor_id": row.get("delegate_descriptor_id"),
                "order": row.get("order"),
            }
            if row.get("settings") is not None:
                item["settings"] = row.get("settings")
            normalized.append(item)
        return sorted(normalized, key=lambda r: (str(r.get("delegate_descriptor_id")), r.get("order", 0)))

    expected = _normalize(components_for_deploy_manifest(list(prior_state.get("components") or [])))
    actual = _normalize(components_for_deploy_manifest(list(current or [])))
    return expected == actual


async def restore_aep_firing_rule_from_prior_state(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    rule_id: str,
    prior_state: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Restore a Tier-2 corrected rule to its captured pre-snapshot."""
    rule_id = str(rule_id or "").strip()
    if not rule_id:
        raise Tier2CorrectionError("Rule id is required for Tier-2 restore.")
    if not isinstance(prior_state, dict) or not prior_state.get("components"):
        raise Tier2CorrectionError(
            f"Rule {rule_id}: missing prior_state — cannot restore Tier-2 correction."
        )

    headers = service._reactor_request_headers(access_token, credentials)
    write_headers = service._reactor_request_headers(
        access_token, credentials, include_content_type=True
    )
    saved_components: List[Dict[str, Any]] = list(prior_state.get("components") or [])
    saved_attributes = prior_state.get("attributes")
    recreated: List[str] = []

    async with httpx.AsyncClient(timeout=60.0) as client:
        if isinstance(saved_attributes, dict) and saved_attributes:
            await _patch_rule_attributes(
                service, client, write_headers, rule_id, saved_attributes
            )

        current = await service.list_launch_rule_components(access_token, credentials, rule_id)
        for component in current:
            cid = str(component.get("id") or "").strip()
            if cid:
                await _delete_rule_component(service, client, headers, cid)

        for saved in saved_components:
            if not isinstance(saved, dict):
                continue
            attrs = saved.get("attributes") if isinstance(saved.get("attributes"), dict) else {}
            if not str(attrs.get("delegate_descriptor_id") or "").strip():
                continue
            payload = sanitize_rule_component_create_payload(saved, rule_id=rule_id)
            new_id = await _create_rule_component(
                service, client, write_headers, property_id, payload
            )
            if new_id:
                recreated.append(new_id)

        restored_components = await service.list_launch_rule_components(
            access_token, credentials, rule_id
        )

    return {
        "rule_id": rule_id,
        "restored": True,
        "recreated_component_ids": recreated,
        "verified": restored_components_match_prior_state(restored_components, prior_state),
    }


async def correct_aep_firing_rule(
    service: AutotagService,
    access_token: str,
    credentials: Any,
    property_id: str,
    rule_name: str,
    correction: str,
) -> Dict[str, Any]:
    """Identify and correct a misfiring Web SDK send-event rule on a live property."""
    property_id = str(property_id or "").strip()
    correction = str(correction or "dedupe").strip().lower()
    if not property_id:
        raise Tier2CorrectionError("Property id is required for Tier-2 correction.")

    headers = service._reactor_request_headers(access_token, credentials)
    write_headers = service._reactor_request_headers(
        access_token, credentials, include_content_type=True
    )

    async with httpx.AsyncClient(timeout=60.0) as client:
        rules = await _list_property_rules(service, client, headers, property_id)
        components_by_rule: Dict[str, List[Dict[str, Any]]] = {}
        for rule in rules:
            rid = _rule_id(rule)
            if not rid:
                continue
            components_by_rule[rid] = await service.list_launch_rule_components(
                access_token, credentials, rid
            )

        target_rule, target_components = _select_target_rule(
            correction=correction,
            rule_name_hint=rule_name,
            rules=rules,
            components_by_rule=components_by_rule,
        )
        rule_id = _rule_id(target_rule)
        prior_state = _build_prior_state(target_rule, target_components, correction=correction)

        if correction == "dedupe":
            change = await _apply_dedupe(
                service, client, headers, rule=target_rule, components=target_components
            )
        elif correction == "throttle":
            core_extension = await service.get_core_extension(
                access_token, credentials, property_id
            )
            core_extension_id = str((core_extension or {}).get("id") or "").strip()
            if not core_extension_id:
                raise Tier2CorrectionError(
                    "Core extension is required to add max-frequency throttling."
                )
            change = await _apply_throttle(
                service,
                client,
                write_headers,
                property_id=property_id,
                rule=target_rule,
                components=target_components,
                core_extension_id=core_extension_id,
            )
        else:
            raise Tier2CorrectionError(f"Unsupported Tier-2 correction “{correction}”.")

    resolved_name = _rule_name(target_rule) or str(rule_name or "").strip()
    logger.info(
        "AEP Tier-2 correction applied on rule %s (%s): correction=%s change=%s",
        rule_id,
        resolved_name,
        correction,
        change,
    )
    return {
        "rule_id": rule_id,
        "rule_name": resolved_name,
        "correction": correction,
        "applied": True,
        "prior_state": prior_state,
        "change": change,
        "mock": False,
    }


__all__ = [
    "Tier2CorrectionError",
    "correct_aep_firing_rule",
    "restore_aep_firing_rule_from_prior_state",
    "restored_components_match_prior_state",
    "_select_target_rule",
    "_analyze_rule_components",
]
