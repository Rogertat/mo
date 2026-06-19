"""In-memory heal interaction mapping model built from DB rows."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Set

from services.heal_interaction_defaults import (
    MAPPING_KIND_FORM_PHASE_TRIGGER,
    MAPPING_KIND_INFRASTRUCTURE_SCENARIO,
    MAPPING_KIND_INTERACTION_REQUIRES_DATA_LAYER,
    MAPPING_KIND_INTERACTION_REQUIRES_RULES,
    MAPPING_KIND_INTERACTION_TRIGGER,
    MAPPING_KIND_ISSUE_TYPE_TO_INTERACTION,
    MAPPING_KIND_PATH_ROOT_TO_INTERACTION,
    MAPPING_KIND_SCENARIO_ISSUE_TYPE,
)


@dataclass
class HealInteractionMappings:
    interaction_trigger_types: Dict[str, Set[str]] = field(default_factory=dict)
    issue_type_to_interaction: Dict[str, str] = field(default_factory=dict)
    form_phase_trigger_types: Dict[str, Set[str]] = field(default_factory=dict)
    path_roots_by_interaction: Dict[str, Set[str]] = field(default_factory=dict)
    scenario_issue_types: Dict[str, List[str]] = field(default_factory=dict)
    launch_infrastructure_scenario_ids: Set[str] = field(default_factory=set)
    interaction_types_requiring_rules: Set[str] = field(default_factory=set)
    interaction_types_requiring_data_layer: Set[str] = field(default_factory=set)

    def to_api_dict(self) -> Dict[str, Any]:
        return {
            "interaction_trigger_types": {
                key: sorted(values)
                for key, values in sorted(self.interaction_trigger_types.items())
            },
            "issue_type_to_interaction": dict(sorted(self.issue_type_to_interaction.items())),
            "form_phase_trigger_types": {
                key: sorted(values)
                for key, values in sorted(self.form_phase_trigger_types.items())
            },
            "path_roots_by_interaction": {
                key: sorted(values)
                for key, values in sorted(self.path_roots_by_interaction.items())
            },
            "scenario_issue_types": {
                key: list(values)
                for key, values in sorted(self.scenario_issue_types.items())
            },
            "launch_infrastructure_scenario_ids": sorted(self.launch_infrastructure_scenario_ids),
            "interaction_types_requiring_rules": sorted(self.interaction_types_requiring_rules),
            "interaction_types_requiring_data_layer": sorted(
                self.interaction_types_requiring_data_layer
            ),
        }

    @classmethod
    def from_rows(cls, rows: List[Any]) -> "HealInteractionMappings":
        mappings = cls()
        for row in rows:
            if not getattr(row, "is_active", True):
                continue
            kind = str(getattr(row, "mapping_kind", "") or "").strip()
            source = str(getattr(row, "source_key", "") or "").strip()
            target = str(getattr(row, "target_key", "") or "").strip()
            trigger = str(getattr(row, "canonical_trigger", "") or "").strip()
            if not kind or not source:
                continue

            if kind == MAPPING_KIND_INTERACTION_TRIGGER and trigger:
                mappings.interaction_trigger_types.setdefault(source, set()).add(trigger)
            elif kind == MAPPING_KIND_ISSUE_TYPE_TO_INTERACTION and target:
                mappings.issue_type_to_interaction[source] = target
            elif kind == MAPPING_KIND_FORM_PHASE_TRIGGER and trigger:
                mappings.form_phase_trigger_types.setdefault(source, set()).add(trigger)
            elif kind == MAPPING_KIND_PATH_ROOT_TO_INTERACTION and target:
                mappings.path_roots_by_interaction.setdefault(target, set()).add(source)
            elif kind == MAPPING_KIND_SCENARIO_ISSUE_TYPE and target:
                mappings.scenario_issue_types.setdefault(source, []).append(target)
            elif kind == MAPPING_KIND_INFRASTRUCTURE_SCENARIO:
                mappings.launch_infrastructure_scenario_ids.add(source.lower())
            elif kind == MAPPING_KIND_INTERACTION_REQUIRES_RULES:
                mappings.interaction_types_requiring_rules.add(source)
            elif kind == MAPPING_KIND_INTERACTION_REQUIRES_DATA_LAYER:
                mappings.interaction_types_requiring_data_layer.add(source)

        return mappings

    @classmethod
    def from_api_dict(cls, payload: Dict[str, Any]) -> "HealInteractionMappings":
        mappings = cls()

        for interaction, triggers in (payload.get("interaction_trigger_types") or {}).items():
            interaction_key = str(interaction or "").strip()
            if not interaction_key:
                continue
            values = {
                str(item or "").strip()
                for item in (triggers or [])
                if str(item or "").strip()
            }
            if values:
                mappings.interaction_trigger_types[interaction_key] = values

        for issue_type, interaction in (payload.get("issue_type_to_interaction") or {}).items():
            issue_key = str(issue_type or "").strip()
            interaction_key = str(interaction or "").strip()
            if issue_key and interaction_key:
                mappings.issue_type_to_interaction[issue_key] = interaction_key

        for phase_key, triggers in (payload.get("form_phase_trigger_types") or {}).items():
            phase = str(phase_key or "").strip()
            if not phase:
                continue
            values = {
                str(item or "").strip()
                for item in (triggers or [])
                if str(item or "").strip()
            }
            if values:
                mappings.form_phase_trigger_types[phase] = values

        for interaction, roots in (payload.get("path_roots_by_interaction") or {}).items():
            interaction_key = str(interaction or "").strip()
            if not interaction_key:
                continue
            values = {
                str(item or "").strip().lower()
                for item in (roots or [])
                if str(item or "").strip()
            }
            if values:
                mappings.path_roots_by_interaction[interaction_key] = values

        for scenario_id, issue_types in (payload.get("scenario_issue_types") or {}).items():
            sid = str(scenario_id or "").strip().lower()
            if not sid:
                continue
            values = [
                str(item or "").strip()
                for item in (issue_types or [])
                if str(item or "").strip()
            ]
            if values:
                mappings.scenario_issue_types[sid] = values

        for scenario_id in payload.get("launch_infrastructure_scenario_ids") or []:
            sid = str(scenario_id or "").strip().lower()
            if sid:
                mappings.launch_infrastructure_scenario_ids.add(sid)

        for interaction in payload.get("interaction_types_requiring_rules") or []:
            key = str(interaction or "").strip()
            if key:
                mappings.interaction_types_requiring_rules.add(key)

        for interaction in payload.get("interaction_types_requiring_data_layer") or []:
            key = str(interaction or "").strip()
            if key:
                mappings.interaction_types_requiring_data_layer.add(key)

        return mappings

    def to_seed_rows(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []

        def add(kind: str, source: str, *, target: str | None = None, trigger: str | None = None) -> None:
            rows.append(
                {
                    "mapping_kind": kind,
                    "source_key": source,
                    "target_key": target,
                    "canonical_trigger": trigger,
                    "is_active": True,
                }
            )

        for interaction, triggers in self.interaction_trigger_types.items():
            for trigger in sorted(triggers):
                add(MAPPING_KIND_INTERACTION_TRIGGER, interaction, trigger=trigger)

        for issue_type, interaction in self.issue_type_to_interaction.items():
            add(MAPPING_KIND_ISSUE_TYPE_TO_INTERACTION, issue_type, target=interaction)

        for phase_key, triggers in self.form_phase_trigger_types.items():
            for trigger in sorted(triggers):
                add(MAPPING_KIND_FORM_PHASE_TRIGGER, phase_key, trigger=trigger)

        for interaction, roots in self.path_roots_by_interaction.items():
            for root in sorted(roots):
                add(MAPPING_KIND_PATH_ROOT_TO_INTERACTION, root, target=interaction)

        for scenario_id, issue_types in self.scenario_issue_types.items():
            for issue_type in issue_types:
                add(MAPPING_KIND_SCENARIO_ISSUE_TYPE, scenario_id, target=issue_type)

        for scenario_id in sorted(self.launch_infrastructure_scenario_ids):
            add(MAPPING_KIND_INFRASTRUCTURE_SCENARIO, scenario_id)

        for interaction in sorted(self.interaction_types_requiring_rules):
            add(MAPPING_KIND_INTERACTION_REQUIRES_RULES, interaction)

        for interaction in sorted(self.interaction_types_requiring_data_layer):
            add(MAPPING_KIND_INTERACTION_REQUIRES_DATA_LAYER, interaction)

        return rows
