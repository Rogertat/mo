"""In-memory tracking blueprint model built from DB rows."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class TrackingBlueprint:
    interaction_filter_key: str
    platform: str
    label: str
    coarse_interaction: str
    datalayer_event_name: str
    datalayer_root: str
    event_trigger_type: str
    beacon_type: Optional[str] = None
    required_fields: List[str] = field(default_factory=list)
    optional_fields: List[str] = field(default_factory=list)
    field_bindings: Dict[str, str] = field(default_factory=dict)
    dimension_mappings: List[Dict[str, Any]] = field(default_factory=list)
    scenario_id: Optional[str] = None
    issue_types: List[str] = field(default_factory=list)
    is_active: bool = True
    sort_order: int = 0

    def to_api_dict(self) -> Dict[str, Any]:
        return {
            "interaction_filter_key": self.interaction_filter_key,
            "platform": self.platform,
            "label": self.label,
            "coarse_interaction": self.coarse_interaction,
            "contract": {
                "datalayer_event_name": self.datalayer_event_name,
                "datalayer_root": self.datalayer_root,
                "event_trigger_type": self.event_trigger_type,
                "beacon_type": self.beacon_type,
                "required_fields": list(self.required_fields),
                "optional_fields": list(self.optional_fields),
                "field_bindings": dict(self.field_bindings),
                "dimension_mappings": list(self.dimension_mappings),
            },
            "heal": {
                "scenario_id": self.scenario_id,
                "issue_types": list(self.issue_types),
            },
            "is_active": self.is_active,
            "sort_order": self.sort_order,
        }

    @classmethod
    def from_row(cls, row: Any) -> "TrackingBlueprint":
        return cls(
            interaction_filter_key=str(row.interaction_filter_key),
            platform=str(row.platform),
            label=str(row.label),
            coarse_interaction=str(row.coarse_interaction),
            datalayer_event_name=str(row.datalayer_event_name),
            datalayer_root=str(row.datalayer_root),
            event_trigger_type=str(row.event_trigger_type),
            beacon_type=row.beacon_type,
            required_fields=list(row.required_fields or []),
            optional_fields=list(row.optional_fields or []),
            field_bindings=dict(row.field_bindings or {}),
            dimension_mappings=list(row.dimension_mappings or []),
            scenario_id=row.scenario_id,
            issue_types=list(row.issue_types or []),
            is_active=bool(row.is_active),
            sort_order=int(row.sort_order or 0),
        )

    @classmethod
    def from_api_dict(cls, item: Dict[str, Any]) -> "TrackingBlueprint":
        contract = item.get("contract") or {}
        heal = item.get("heal") or {}
        return cls(
            interaction_filter_key=str(item.get("interaction_filter_key") or "").strip(),
            platform=str(item.get("platform") or "").strip(),
            label=str(item.get("label") or "").strip(),
            coarse_interaction=str(item.get("coarse_interaction") or contract.get("coarse_interaction") or "").strip(),
            datalayer_event_name=str(contract.get("datalayer_event_name") or "").strip(),
            datalayer_root=str(contract.get("datalayer_root") or "").strip(),
            event_trigger_type=str(contract.get("event_trigger_type") or "").strip(),
            beacon_type=contract.get("beacon_type"),
            required_fields=[
                str(value).strip()
                for value in (contract.get("required_fields") or [])
                if str(value).strip()
            ],
            optional_fields=[
                str(value).strip()
                for value in (contract.get("optional_fields") or [])
                if str(value).strip()
            ],
            field_bindings={
                str(key): str(value)
                for key, value in (contract.get("field_bindings") or {}).items()
                if str(key).strip()
            },
            dimension_mappings=list(contract.get("dimension_mappings") or []),
            scenario_id=str(heal.get("scenario_id") or item.get("scenario_id") or "").strip() or None,
            issue_types=[
                str(value).strip()
                for value in (heal.get("issue_types") or item.get("issue_types") or [])
                if str(value).strip()
            ],
            is_active=bool(item.get("is_active", True)),
            sort_order=int(item.get("sort_order") or 0),
        )

    def to_db_fields(self) -> Dict[str, Any]:
        return {
            "interaction_filter_key": self.interaction_filter_key,
            "platform": self.platform,
            "label": self.label,
            "coarse_interaction": self.coarse_interaction,
            "datalayer_event_name": self.datalayer_event_name,
            "datalayer_root": self.datalayer_root,
            "event_trigger_type": self.event_trigger_type,
            "beacon_type": self.beacon_type,
            "required_fields": list(self.required_fields),
            "optional_fields": list(self.optional_fields),
            "field_bindings": dict(self.field_bindings),
            "dimension_mappings": list(self.dimension_mappings),
            "scenario_id": self.scenario_id,
            "issue_types": list(self.issue_types),
            "is_active": self.is_active,
            "sort_order": self.sort_order,
        }


@dataclass
class TrackingBlueprintRegistry:
    blueprints: List[TrackingBlueprint] = field(default_factory=list)

    def to_api_dict(self) -> Dict[str, Any]:
        return {
            "blueprints": [
                item.to_api_dict()
                for item in sorted(
                    self.blueprints,
                    key=lambda row: (row.platform, row.sort_order, row.interaction_filter_key),
                )
            ]
        }

    def get_blueprint(
        self,
        interaction_filter_key: str,
        platform: str,
    ) -> Optional[TrackingBlueprint]:
        key = str(interaction_filter_key or "").strip()
        plat = str(platform or "").strip()
        for item in self.blueprints:
            if (
                item.is_active
                and item.interaction_filter_key == key
                and item.platform == plat
            ):
                return item
        return None

    def list_blueprints(
        self,
        *,
        platform: Optional[str] = None,
        interaction_filter_key: Optional[str] = None,
    ) -> List[TrackingBlueprint]:
        results: List[TrackingBlueprint] = []
        for item in sorted(
            self.blueprints,
            key=lambda row: (row.platform, row.sort_order, row.interaction_filter_key),
        ):
            if not item.is_active:
                continue
            if platform and item.platform != platform:
                continue
            if interaction_filter_key and item.interaction_filter_key != interaction_filter_key:
                continue
            results.append(item)
        return results

    @classmethod
    def from_rows(cls, rows: List[Any]) -> "TrackingBlueprintRegistry":
        return cls(
            blueprints=[TrackingBlueprint.from_row(row) for row in rows],
        )

    @classmethod
    def from_api_dict(cls, payload: Dict[str, Any]) -> "TrackingBlueprintRegistry":
        items = payload.get("blueprints") or []
        blueprints: List[TrackingBlueprint] = []
        for item in items:
            blueprint = TrackingBlueprint.from_api_dict(item)
            if blueprint.interaction_filter_key and blueprint.platform:
                blueprints.append(blueprint)
        return cls(blueprints=blueprints)


# Architecture §5 / Step 2.8 — preferred name (was TrackingBlueprintService / Registry).
BlueprintRegistry = TrackingBlueprintRegistry
