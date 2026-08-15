"""Generate resolved tracking contracts from blueprints and element context."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.contract.blueprint.models import TrackingBlueprint
from core.contract.blueprint.registry import get_tracking_blueprint


@dataclass
class TrackingContract:
    interaction_filter_key: str
    platform: str
    expected_datalayer_push: Dict[str, Any]
    datalayer_event_name: str
    datalayer_root: str
    event_trigger_type: str
    beacon_type: Optional[str] = None
    dimension_mappings: List[Dict[str, Any]] = field(default_factory=list)
    required_field_paths: List[str] = field(default_factory=list)
    scenario_id: Optional[str] = None
    coarse_interaction: Optional[str] = None
    issue_types: List[str] = field(default_factory=list)
    discovery_id: Optional[str] = None
    provenance: Dict[str, Any] = field(default_factory=dict)

    def to_api_dict(self) -> Dict[str, Any]:
        return {
            "discovery_id": self.discovery_id,
            "interaction_filter_key": self.interaction_filter_key,
            "platform": self.platform,
            "expected_datalayer_push": dict(self.expected_datalayer_push),
            "datalayer_event_name": self.datalayer_event_name,
            "datalayer_root": self.datalayer_root,
            "event_trigger_type": self.event_trigger_type,
            "beacon_type": self.beacon_type,
            "dimension_mappings": list(self.dimension_mappings),
            "required_field_paths": list(self.required_field_paths),
            "scenario_id": self.scenario_id,
            "coarse_interaction": self.coarse_interaction,
            "issue_types": list(self.issue_types),
            "provenance": dict(self.provenance),
        }


def _element_text(element: Dict[str, Any]) -> str:
    for key in ("text", "control_label", "aria_label", "innerText"):
        value = str(element.get(key) or "").strip()
        if value:
            return value
    return ""


def resolve_binding(expression: str, element: Dict[str, Any]) -> Any:
    """Resolve a blueprint field binding against element context."""
    raw = str(expression or "").strip()
    if not raw:
        return ""

    if raw.startswith("literal:"):
        return raw[len("literal:") :]

    if raw == "element.text":
        return _element_text(element) or "<Interaction Label>"
    if raw == "element.href":
        return str(element.get("href") or "").strip() or "<Click URL>"
    if raw == "element.nearest_heading":
        return str(element.get("nearest_heading") or "").strip() or "<Heading>"
    if raw == "element.placement_id":
        return str(element.get("placement_id") or "").strip() or "<Placement>"
    if raw == "element.aria_label":
        return str(element.get("aria_label") or "").strip() or _element_text(element)

    return raw


def resolve_field_bindings(
    blueprint: TrackingBlueprint,
    element: Dict[str, Any],
) -> Dict[str, Any]:
    resolved: Dict[str, Any] = {}
    for field_name, binding in (blueprint.field_bindings or {}).items():
        resolved[field_name] = resolve_binding(binding, element)
    return resolved


def build_datalayer_push(
    blueprint: TrackingBlueprint,
    resolved_fields: Dict[str, Any],
) -> Dict[str, Any]:
    root_key = str(blueprint.datalayer_root or "").strip()
    payload: Dict[str, Any] = {
        "event": blueprint.datalayer_event_name,
    }
    if root_key:
        payload[root_key] = dict(resolved_fields)
    else:
        payload.update(resolved_fields)
    return payload


def _required_field_paths(blueprint: TrackingBlueprint) -> List[str]:
    root = str(blueprint.datalayer_root or "").strip()
    paths: List[str] = []
    for field_name in blueprint.required_fields or []:
        name = str(field_name or "").strip()
        if not name:
            continue
        paths.append(f"{root}.{name}" if root else name)
    return paths


def generate_contract_from_blueprint(
    blueprint: TrackingBlueprint,
    element: Dict[str, Any],
    *,
    discovery_id: Optional[str] = None,
) -> TrackingContract:
    resolved_fields = resolve_field_bindings(blueprint, element)
    return TrackingContract(
        discovery_id=discovery_id,
        interaction_filter_key=blueprint.interaction_filter_key,
        platform=blueprint.platform,
        expected_datalayer_push=build_datalayer_push(blueprint, resolved_fields),
        datalayer_event_name=blueprint.datalayer_event_name,
        datalayer_root=blueprint.datalayer_root,
        event_trigger_type=blueprint.event_trigger_type,
        beacon_type=blueprint.beacon_type,
        dimension_mappings=list(blueprint.dimension_mappings or []),
        required_field_paths=_required_field_paths(blueprint),
        scenario_id=blueprint.scenario_id,
        coarse_interaction=blueprint.coarse_interaction,
        issue_types=list(blueprint.issue_types or []),
    )


def generate_contract(
    interaction_filter_key: str,
    platform: str,
    element: Dict[str, Any],
    *,
    discovery_id: Optional[str] = None,
    session=None,
) -> Optional[TrackingContract]:
    """Load blueprint and generate a tracking contract for one element."""
    key = str(interaction_filter_key or "").strip()
    if not key:
        return None

    blueprint = get_tracking_blueprint(key, platform, session)
    if blueprint is None:
        return None

    return generate_contract_from_blueprint(
        blueprint,
        element,
        discovery_id=discovery_id,
    )


def contract_to_adobe_snippet(contract: TrackingContract) -> str:
    import json

    from core.contract.blueprint.defaults import PLATFORM_ADOBE_LAUNCH
    from core.contract.data_layer_globals import snippet_push_statement

    push_body = json.dumps(contract.expected_datalayer_push, indent=2)
    return snippet_push_statement(
        push_body,
        observed=(contract.provenance or {}).get("data_layer_namespace")
        if isinstance(contract.provenance, dict)
        else None,
        platform=contract.platform or PLATFORM_ADOBE_LAUNCH,
    )


def contract_to_gtm_snippet(contract: TrackingContract) -> str:
    import json

    from core.contract.blueprint.defaults import PLATFORM_GTM
    from core.contract.data_layer_globals import snippet_push_statement

    push_body = json.dumps(contract.expected_datalayer_push, indent=2)
    return snippet_push_statement(
        push_body,
        observed=(contract.provenance or {}).get("data_layer_namespace")
        if isinstance(contract.provenance, dict)
        else None,
        platform=contract.platform or PLATFORM_GTM,
    )


def _set_nested_xdm_field(target: Dict[str, Any], path_parts: List[str], value: Any) -> None:
    current = target
    for part in path_parts[:-1]:
        if part not in current or not isinstance(current[part], dict):
            current[part] = {}
        current = current[part]
    current[path_parts[-1]] = value


def contract_push_to_aep_xdm(contract: TrackingContract) -> Dict[str, Any]:
    """Convert blueprint push payload to AEP Web SDK XDM shape."""
    push = dict(contract.expected_datalayer_push or {})
    event_type = str(contract.datalayer_event_name or push.get("event") or "").strip()
    root = str(contract.datalayer_root or "").strip()
    xdm: Dict[str, Any] = {}
    if event_type:
        xdm["eventType"] = event_type
    if root:
        root_value = push.get(root)
        if root_value is not None:
            if "." in root:
                _set_nested_xdm_field(xdm, root.split("."), root_value)
            else:
                xdm[root] = root_value
    for key, value in push.items():
        if key in ("event", root):
            continue
        if not root:
            xdm[key] = value
    return xdm


def contract_to_aep_snippet(contract: TrackingContract) -> str:
    import json

    body = json.dumps({"xdm": contract_push_to_aep_xdm(contract)}, indent=2)
    return f'alloy("sendEvent", {body});'
